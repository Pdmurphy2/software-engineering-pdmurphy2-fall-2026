"""Weather window evaluation: given an ETA and a forecast, find the worst
conditions from 15 minutes before to 15 minutes after (docs/design.md §4.5,
ADR-006). This is the actual point of the whole project.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.providers.open_meteo import Forecast
from app.weather import severity

_WINDOW_HALF_WIDTH = timedelta(minutes=15)


@dataclass
class WindowResult:
    severity: int | None  # None = Unknown (FR-56: never Clear)
    worst_slot_at: datetime | None
    weather_code: int | None
    temperature_c: float | None
    precip_rate_mm_h: float | None
    wind_gust_kmh: float | None
    partial_data: bool  # some slots were Unknown, but the worst known slot isn't severe (design.md §4.5)


def evaluate(eta: datetime, forecast: Forecast, mode: str) -> WindowResult:
    """eta is the checkpoint's estimated arrival time (UTC, matching
    forecast.times). mode is "driving" or "hiking"."""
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
        )

    # ADR-006: highest severity wins; ties broken by precip rate, then wind gust
    worst = max(known, key=lambda s: (s.severity, s.raw["precip_rate_mm_h"] or 0, s.raw["wind_gust_kmh"] or 0))

    # some slots were Unknown, but the worst known slot isn't already
    # severe enough that it wouldn't matter anyway (design.md §4.5)
    partial_data = len(known) < len(slots) and worst.severity < 2

    return WindowResult(
        severity=worst.severity,
        worst_slot_at=worst.at,
        weather_code=worst.raw["weather_code"],
        temperature_c=worst.raw["temperature_c"],
        precip_rate_mm_h=worst.raw["precip_rate_mm_h"],
        wind_gust_kmh=worst.raw["wind_gust_kmh"],
        partial_data=partial_data,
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
