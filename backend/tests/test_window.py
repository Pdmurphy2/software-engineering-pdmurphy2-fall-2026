import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.providers import open_meteo
from app.providers.open_meteo import Forecast
from app.weather import window

FIXTURES = Path(__file__).parent / "fixtures"
_BASE = datetime(2026, 9, 20, 0, 0, tzinfo=UTC)
_NOW = datetime.now(UTC)  # a real "now" snapshot, used only for fetched_at defaults
_NOW_FLOOR = _NOW.replace(minute=(_NOW.minute // 15) * 15, second=0, microsecond=0)  # nearest 15-min mark at/before now


def _forecast_at(slot_time: datetime) -> Forecast:
    """A forecast covering exactly [slot_time-15min, slot_time, slot_time+15min],
    all calm/clear -- for tests that need a real forecast near a specific
    now-relative time rather than the fixed _BASE."""
    times = [slot_time - timedelta(minutes=15), slot_time, slot_time + timedelta(minutes=15)]
    n = len(times)
    return Forecast(
        lat=39.5,
        lon=-106.0,
        elevation_m=2000.0,
        times=times,
        series={
            "weather_code": [0] * n,
            "temperature_2m": [15.0] * n,
            "precipitation": [0.0] * n,
            "wind_gusts_10m": [10.0] * n,
            "visibility": [20000.0] * n,
        },
        fetched_at=_NOW,
    )


def _forecast(overrides: dict[datetime, dict] | None = None, fetched_at: datetime | None = None) -> Forecast:
    """A forecast covering _BASE-2h to _BASE+22h at 15-min resolution,
    every slot defaulting to calm/clear, with specific slots overridden.
    Indices near the start (i=-8..7, i.e. list index 0-15) are near
    _BASE; a few tests hardcode those indices directly.

    fetched_at defaults to "now" -- fine for every existing test here,
    none of which check data_quality/forecast_fetched_at. Tests that do
    (data_quality is NATIVE_15/INTERPOLATED based on *real* wall-clock
    proximity to the slot, design.md §4.4) build their own times relative
    to datetime.now(UTC) instead of the fixed _BASE, deliberately, so they
    don't go wall-clock-fragile the way a fixed reference time would."""
    times = [_BASE + timedelta(minutes=15 * i) for i in range(-8, 88)]
    series = {
        "weather_code": [0] * len(times),
        "temperature_2m": [15.0] * len(times),
        "precipitation": [0.0] * len(times),
        "wind_gusts_10m": [10.0] * len(times),
        "visibility": [20000.0] * len(times),
    }
    for t, values in (overrides or {}).items():
        i = times.index(t)
        for key, value in values.items():
            series[key][i] = value
    return Forecast(
        lat=39.5, lon=-106.0, elevation_m=2000.0, times=times, series=series, fetched_at=fetched_at or _NOW
    )


def test_adr006_window_is_15_min_before_and_after_the_rounded_eta():
    # 2:52 rounds to 2:45 (7 min away), not 3:00 (8 min away) -- corrects
    # an earlier wrong explanation of this (see NOTES.md). The window
    # should be 2:30/2:45/3:00, not 2:45/3:00/3:15.
    eta = _BASE.replace(hour=14, minute=52)
    slot_230 = _BASE.replace(hour=14, minute=30)
    forecast = _forecast({slot_230: {"weather_code": 95}})  # thunderstorm, only in the correct window

    result = window.evaluate(eta, forecast, mode="driving")

    # if the window were wrongly [2:45, 3:00, 3:15], this slot would be
    # invisible and the result would stay Clear
    assert result.worst_slot_at == slot_230
    assert result.severity == 4


def test_a_naive_eta_is_treated_as_utc_not_silently_unmatched():
    # found via external audit, reproduced directly: datetime equality
    # never raises for naive-vs-aware, it just always returns False --
    # forecast.times is always UTC-aware, so a naive eta used to make
    # _slot_at's `forecast.times.index(target)` miss every slot and the
    # whole result silently come back Unknown, with no error anywhere.
    aware_eta = _BASE.replace(hour=14, minute=0)
    naive_eta = aware_eta.replace(tzinfo=None)
    forecast = _forecast({aware_eta: {"weather_code": 95}})  # thunderstorm, severity 4

    result = window.evaluate(naive_eta, forecast, mode="driving")

    assert result.severity == 4  # not None/Unknown


def test_no_forecast_is_unavailable_not_a_crash():
    # NFR-4: forecast_service returns None for a coordinate the provider
    # couldn't be reached for at all -- window.evaluate has to handle that
    # the same as "no usable slots", not raise
    result = window.evaluate(_BASE, None, mode="driving")

    assert result.severity is None
    assert result.data_quality == "UNAVAILABLE"
    assert result.forecast_fetched_at is None


def test_fr25_data_quality_is_native_within_the_horizon_interpolated_beyond_it():
    # deliberately built relative to a real "now" snapshot, not the fixed
    # _BASE -- data_quality depends on real wall-clock proximity to the
    # slot (design.md §4.4), so a fixed reference time here would make
    # this test wall-clock-fragile the same way a naive FR-4 check would
    near_eta = _NOW_FLOOR + timedelta(hours=1)
    far_eta = _NOW_FLOOR + timedelta(hours=72)  # beyond the 48h native horizon

    near_result = window.evaluate(near_eta, _forecast_at(near_eta), mode="driving")
    far_result = window.evaluate(far_eta, _forecast_at(far_eta), mode="driving")

    assert near_result.data_quality == "NATIVE_15"
    assert far_result.data_quality == "INTERPOLATED"


def test_data_quality_is_anchored_to_when_the_data_was_fetched_not_to_evaluation_time():
    # found via a third external-audit pass: data_quality compared the
    # slot's time against datetime.now(UTC) -- the moment of *evaluation*,
    # not forecast.fetched_at, when the data was actually retrieved. That
    # meant the exact same cached forecast, re-evaluated later with no new
    # fetch, could silently flip from INTERPOLATED to NATIVE_15 purely
    # because real wall-clock time passed -- waiting doesn't improve the
    # resolution of data that's already sitting in the cache unchanged.
    # Reproduced directly: a forecast fetched 1 hour ago, for a slot just
    # past the 48h native horizon *measured from that fetch*, is still
    # within 48h of right now -- the buggy anchor would call this NATIVE_15.
    fetched_at = _NOW_FLOOR - timedelta(hours=1)
    slot_time = fetched_at + timedelta(hours=48, minutes=30)  # 30 min past the horizon from fetch time

    # _forecast_at always defaults fetched_at to _NOW -- overwritten directly
    # here since this test specifically needs an OLDER fetch time
    forecast = _forecast_at(slot_time)
    forecast.fetched_at = fetched_at

    result = window.evaluate(slot_time, forecast, mode="driving")

    assert result.data_quality == "INTERPOLATED"


def test_fr28_forecast_fetched_at_is_reported():
    fetched_at = _NOW - timedelta(minutes=20)
    forecast = _forecast(fetched_at=fetched_at)

    result = window.evaluate(_BASE, forecast, mode="driving")

    assert result.forecast_fetched_at == fetched_at


def test_fr21_worst_of_the_three_slots_wins_regardless_of_position():
    eta = _BASE  # slot0 = _BASE exactly
    forecast = _forecast({_BASE + timedelta(minutes=15): {"weather_code": 65}})  # heavy rain, after

    result = window.evaluate(eta, forecast, mode="driving")

    assert result.severity == 3
    assert result.worst_slot_at == _BASE + timedelta(minutes=15)


def test_fr56_missing_weather_code_is_unknown_not_clear():
    forecast = _forecast()
    forecast.series["weather_code"][8] = None  # the slot at _BASE (index 8: range(-8, 8))

    result = window.evaluate(_BASE, forecast, mode="driving")

    # the other two slots are clear (0); Unknown must not silently lose to
    # a "Clear" default -- it has to be visibly absent from `known`
    assert result.severity == 0  # the other two known slots are clear
    assert result.partial_data is True  # but one slot really was unknown


def test_all_three_slots_unknown_returns_an_unknown_result():
    forecast = _forecast()  # covers -8..+7 slots around _BASE
    eta = _BASE + timedelta(days=3)  # nowhere near the forecast's covered range

    result = window.evaluate(eta, forecast, mode="driving")

    assert result.severity is None
    assert result.worst_slot_at is None
    assert result.partial_data is False


def test_tiebreak_by_precip_rate_when_severity_is_equal():
    # both slots are "light rain" (severity 1) -- same severity, so the
    # tiebreak (precip rate) has to be what decides the winner
    light_rain_low_precip = _BASE
    light_rain_high_precip = _BASE + timedelta(minutes=15)
    forecast = _forecast(
        {
            light_rain_low_precip: {"weather_code": 61, "precipitation": 0.1},
            light_rain_high_precip: {"weather_code": 61, "precipitation": 1.0},
        }
    )

    result = window.evaluate(_BASE, forecast, mode="driving")

    assert result.worst_slot_at == light_rain_high_precip


def test_no_partial_data_flag_when_worst_is_already_severe():
    forecast = _forecast({_BASE: {"weather_code": 95}})  # thunderstorm at the center slot
    forecast.series["weather_code"][7] = None  # slot before it (_BASE - 15min) is unknown

    result = window.evaluate(_BASE, forecast, mode="driving")

    assert result.severity == 4
    assert result.partial_data is False  # already severe -- the missing slot doesn't add information


def test_precipitation_15min_sum_is_converted_to_an_hourly_rate():
    # data-sources.md: 15-min precipitation is a SUM over that slot, x4
    # gives the hourly-equivalent rate the severity thresholds expect
    forecast = _forecast({_BASE: {"precipitation": 2.0}})

    result = window.evaluate(_BASE, forecast, mode="driving")

    assert result.precip_rate_mm_h == 8.0


def test_real_forecast_end_to_end_from_the_actual_open_meteo_response():
    # chunk 2 route -> chunk 3 travel time -> chunk 4 checkpoint -> chunk 5
    # forecast -> chunk 6 severity, all real data, no synthetic pieces
    fixture = json.loads((FIXTURES / "open_meteo_single.json").read_text())
    forecast = open_meteo._parse_forecast((38.48, -107.88), fixture)
    eta = datetime(2026, 9, 19, 12, 0, tzinfo=UTC)  # within the fixture's real 2-day range

    result = window.evaluate(eta, forecast, mode="hiking")

    assert result.severity is not None  # real data in range -> a real answer, not Unknown
