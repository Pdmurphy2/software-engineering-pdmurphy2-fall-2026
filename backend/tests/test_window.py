import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.providers import open_meteo
from app.providers.open_meteo import Forecast
from app.weather import window

FIXTURES = Path(__file__).parent / "fixtures"
_BASE = datetime(2026, 9, 20, 0, 0, tzinfo=UTC)
_NOW = datetime.now(UTC)  # Shared fetch-time snapshot for relative-horizon tests.
_NOW_FLOOR = _NOW.replace(minute=(_NOW.minute // 15) * 15, second=0, microsecond=0)  # nearest 15-min mark at/before now


def _forecast_at(slot_time: datetime) -> Forecast:
    """Build three calm slots centered on slot_time, with _NOW as the fetch timestamp."""
    slot_times = [slot_time - timedelta(minutes=15), slot_time, slot_time + timedelta(minutes=15)]
    slot_count = len(slot_times)
    return Forecast(
        lat=39.5,
        lon=-106.0,
        elevation_m=2000.0,
        times=slot_times,
        series={
            "weather_code": [0] * slot_count,
            "temperature_2m": [15.0] * slot_count,
            "precipitation": [0.0] * slot_count,
            "wind_gusts_10m": [10.0] * slot_count,
            "visibility": [20000.0] * slot_count,
        },
        fetched_at=_NOW,
    )


def _forecast(overrides: dict[datetime, dict] | None = None, fetched_at: datetime | None = None) -> Forecast:
    """Build a day of quarter-hour weather with optional per-slot replacements.

    Args:
        overrides: Timestamp to provider-variable/value replacements.
        fetched_at: Retrieval time; defaults to the module's _NOW snapshot.

    Returns:
        Calm weather from _BASE minus two hours through _BASE plus 21h45m.
        List index 8 is _BASE; quality depends on the slot's offset from fetched_at.
    """
    slot_times = [_BASE + timedelta(minutes=15 * slot_offset) for slot_offset in range(-8, 88)]
    series = {
        "weather_code": [0] * len(slot_times),
        "temperature_2m": [15.0] * len(slot_times),
        "precipitation": [0.0] * len(slot_times),
        "wind_gusts_10m": [10.0] * len(slot_times),
        "visibility": [20000.0] * len(slot_times),
    }
    for slot_time, values in (overrides or {}).items():
        slot_index = slot_times.index(slot_time)
        for variable, value in values.items():
            series[variable][slot_index] = value
    return Forecast(
        lat=39.5, lon=-106.0, elevation_m=2000.0, times=slot_times, series=series, fetched_at=fetched_at or _NOW
    )


def test_adr006_window_is_15_min_before_and_after_the_rounded_eta():
    # 14:52 rounds to 14:45; only the correct 14:30/14:45/15:00 window includes the storm.
    eta = _BASE.replace(hour=14, minute=52)
    storm_at = _BASE.replace(hour=14, minute=30)
    forecast = _forecast({storm_at: {"weather_code": 95}})  # thunderstorm, only in the correct window

    result = window.evaluate(eta, forecast, mode="driving")

    # Rounding forward to 15:00 would incorrectly miss the storm.
    assert result.worst_slot_at == storm_at
    assert result.severity == 4


def test_a_naive_eta_is_treated_as_utc_not_silently_unmatched():
    # Naive-vs-aware datetime equality never raises, it just always
    # returns False -- a naive eta used to miss every slot silently.
    # Background: CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected.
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
    # Both forecasts share _NOW as fetched_at; compare slots inside and beyond its 48-hour horizon.
    near_eta = _NOW_FLOOR + timedelta(hours=1)
    far_eta = _NOW_FLOOR + timedelta(hours=72)  # beyond the 48h native horizon

    near_result = window.evaluate(near_eta, _forecast_at(near_eta), mode="driving")
    far_result = window.evaluate(far_eta, _forecast_at(far_eta), mode="driving")

    assert near_result.data_quality == "NATIVE_15"
    assert far_result.data_quality == "INTERPOLATED"


def test_data_quality_is_anchored_to_when_the_data_was_fetched_not_to_evaluation_time():
    # A forecast fetched 1 hour ago, for a slot just past the 48h native
    # horizon *measured from that fetch*, is still within 48h of right
    # now -- an anchor on evaluation time instead of fetch time would
    # wrongly call this NATIVE_15. Background:
    # CODE_NOTES.md#why-data_quality-is-anchored-to-fetch-time-not-evaluation-time.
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
    forecast.series["weather_code"][8] = None  # _BASE is index 8 because the series starts two hours earlier.

    result = window.evaluate(_BASE, forecast, mode="driving")

    # the other two slots are clear (0); Unknown must not silently lose to
    # a "Clear" default -- it has to be visibly absent from `known`
    assert result.severity == 0  # the other two known slots are clear
    assert result.partial_data is True  # but one slot really was unknown


def test_all_three_slots_unknown_returns_an_unknown_result():
    forecast = _forecast()  # Covers one day, starting two hours before _BASE.
    eta = _BASE + timedelta(days=3)  # nowhere near the forecast's covered range

    result = window.evaluate(eta, forecast, mode="driving")

    assert result.severity is None
    assert result.worst_slot_at is None
    assert result.partial_data is False
    assert result.data_quality == "UNAVAILABLE"
    assert result.forecast_fetched_at == forecast.fetched_at  # A fetched forecast retains its retrieval time.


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
    assert result.partial_data is False  # Policy suppresses the partial-data flag at severity 2 and above.


def test_precipitation_15min_sum_is_converted_to_an_hourly_rate():
    # data-sources.md: 15-min precipitation is a SUM over that slot, x4
    # gives the hourly-equivalent rate the severity thresholds expect
    forecast = _forecast({_BASE: {"precipitation": 2.0}})

    result = window.evaluate(_BASE, forecast, mode="driving")

    assert result.precip_rate_mm_h == 8.0


def test_real_forecast_end_to_end_from_the_actual_open_meteo_response():
    # Parse a recorded provider response and evaluate an ETA within its coverage.
    fixture = json.loads((FIXTURES / "open_meteo_single.json").read_text())
    forecast = open_meteo._parse_forecast((38.48, -107.88), fixture)
    eta = datetime(2026, 9, 19, 12, 0, tzinfo=UTC)  # within the fixture's real 2-day range

    result = window.evaluate(eta, forecast, mode="hiking")

    assert result.severity is not None  # real data in range -> a real answer, not Unknown
