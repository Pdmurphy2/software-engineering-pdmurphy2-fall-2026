"""Weather window evaluation: given an ETA and a forecast, find the worst
conditions from 15 minutes before to 15 minutes after (docs/design.md §4.5,
ADR-006). This is the actual point of the whole project.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.providers.open_meteo import Forecast
from app.weather import severity

_WINDOW_HALF_WIDTH = timedelta(minutes=15)
_NATIVE_HORIZON = timedelta(hours=48)  # design.md §4.4: native 15-min horizon, default setting


@dataclass
class WindowResult:
    severity: int | None  # None = Unknown (FR-56: never Clear)
    worst_slot_at: datetime | None
    weather_code: int | None
    temperature_c: float | None
    precip_rate_mm_h: float | None
    wind_gust_kmh: float | None
    partial_data: bool  # some slots were Unknown, but the worst known slot isn't severe (design.md §4.5)
    data_quality: str  # FR-25: NATIVE_15 | INTERPOLATED | UNAVAILABLE (design.md §4.4)
    forecast_fetched_at: datetime | None  # FR-28


def evaluate(eta: datetime, forecast: Forecast | None, mode: str) -> WindowResult:
    """eta is the checkpoint's estimated arrival time (UTC, matching
    forecast.times). mode is "driving" or "hiking". forecast is None when
    the provider couldn't be reached for this checkpoint's cell at all
    (NFR-4) -- treated the same as "no usable slots", not a crash."""
    if forecast is None:
        return WindowResult(
            severity=None,
            worst_slot_at=None,
            weather_code=None,
            temperature_c=None,
            precip_rate_mm_h=None,
            wind_gust_kmh=None,
            partial_data=False,
            data_quality="UNAVAILABLE",
            forecast_fetched_at=None,
        )

    if eta.tzinfo is None:
        # belt-and-suspenders alongside app/api/schemas.py's own
        # normalization: forecast.times is always UTC-aware, and a naive
        # eta would otherwise silently match nothing (see that file's
        # comment for why) rather than raise -- this function shouldn't
        # depend on every caller having remembered to normalize first
        eta = eta.replace(tzinfo=UTC)
    slot0 = _round_to_nearest_15(eta)
    window_times = [slot0 - _WINDOW_HALF_WIDTH, slot0, slot0 + _WINDOW_HALF_WIDTH]

    slots = [_evaluate_slot(t, forecast, mode) for t in window_times]
    known = [s for s in slots if s.severity is not None]

    if not known:
        return WindowResult(
            severity=None,
            worst_slot_at=None,
            weather_code=None,
            temperature_c=None,
            precip_rate_mm_h=None,
            wind_gust_kmh=None,
            partial_data=False,
            data_quality="UNAVAILABLE",
            forecast_fetched_at=forecast.fetched_at,
        )

    # ADR-006: highest severity wins; ties broken by precip rate, then wind gust
    worst = max(known, key=lambda s: (s.severity, s.raw["precip_rate_mm_h"] or 0, s.raw["wind_gust_kmh"] or 0))

    # some slots were Unknown, but the worst known slot isn't already
    # severe enough that it wouldn't matter anyway (design.md §4.5)
    partial_data = len(known) < len(slots) and worst.severity < 2

    # NATIVE_15 vs INTERPOLATED: the native horizon is a documented
    # constant, not detectable from the response data itself (ADR-009's
    # spike already established that) -- measured from when this forecast
    # was actually FETCHED, not from the moment of evaluation. Found via a
    # third external-audit pass: this used to anchor on datetime.now(UTC)
    # (evaluation time), which meant the exact same cached forecast,
    # re-evaluated later with no new fetch, could silently flip from
    # INTERPOLATED to NATIVE_15 purely because real time passed -- waiting
    # doesn't improve the resolution of data that's already sitting in the
    # cache unchanged. The data's real resolution is fixed at fetch time.
    data_quality = "NATIVE_15" if worst.at <= forecast.fetched_at + _NATIVE_HORIZON else "INTERPOLATED"

    return WindowResult(
        severity=worst.severity,
        worst_slot_at=worst.at,
        weather_code=worst.raw["weather_code"],
        temperature_c=worst.raw["temperature_c"],
        precip_rate_mm_h=worst.raw["precip_rate_mm_h"],
        wind_gust_kmh=worst.raw["wind_gust_kmh"],
        partial_data=partial_data,
        data_quality=data_quality,
        forecast_fetched_at=forecast.fetched_at,
    )


@dataclass
class _Slot:
    at: datetime
    severity: int | None
    raw: dict | None


def _evaluate_slot(at: datetime, forecast: Forecast, mode: str) -> _Slot:
    raw = _slot_at(forecast, at)
    if raw is None or raw["weather_code"] is None:
        return _Slot(at=at, severity=None, raw=None)  # FR-56: missing data is Unknown, never Clear
    return _Slot(at=at, severity=severity.score(raw, mode), raw=raw)


def _slot_at(forecast: Forecast, target: datetime) -> dict | None:
    """severity.score()'s slot dict at exactly `target`, or None if that
    time isn't in the forecast's series at all (e.g. past its horizon)."""
    try:
        i = forecast.times.index(target)
    except ValueError:
        return None

    series = forecast.series
    precip_per_slot = series["precipitation"][i]
    return {
        "weather_code": series["weather_code"][i],
        "temperature_c": series["temperature_2m"][i],
        # 15-minute precipitation is a SUM over that slot, not a rate —
        # x4 gives an hourly-equivalent rate before applying thresholds
        # (data-sources.md §2)
        "precip_rate_mm_h": precip_per_slot * 4 if precip_per_slot is not None else None,
        "wind_gust_kmh": series["wind_gusts_10m"][i],
        "visibility_m": series["visibility"][i],
    }


def _round_to_nearest_15(dt: datetime) -> datetime:
    """Round to the nearest 15-minute mark (ADR-006)."""
    discard = timedelta(minutes=dt.minute % 15, seconds=dt.second, microseconds=dt.microsecond)
    floored = dt - discard
    if discard >= timedelta(minutes=7, seconds=30):
        return floored + timedelta(minutes=15)
    return floored
