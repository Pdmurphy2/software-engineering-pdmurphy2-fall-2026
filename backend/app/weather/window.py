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
    """The worst evaluated conditions in a checkpoint's +-15-minute window.

    Attributes:
        severity: 0 (clear) to 4 (dangerous), or None for Unknown (FR-56 --
            never defaults to Clear).
        worst_slot_at: The forecast slot that produced this severity, or
            None when severity is None.
        weather_code: Raw WMO code from the worst slot, or None.
        temperature_c: Raw temperature from the worst slot, or None.
        precip_rate_mm_h: Raw hourly-equivalent precipitation rate from
            the worst slot, or None.
        wind_gust_kmh: Raw wind gust from the worst slot, or None.
        partial_data: True when some slots in the window were Unknown but
            the worst known slot isn't already severe enough for that to
            matter (design §4.5).
        data_quality: "NATIVE_15", "INTERPOLATED", or "UNAVAILABLE" (FR-25,
            design §4.4).
        forecast_fetched_at: When the underlying forecast was retrieved
            (FR-28), or None when no forecast was available at all.
    """

    severity: int | None
    worst_slot_at: datetime | None
    weather_code: int | None
    temperature_c: float | None
    precip_rate_mm_h: float | None
    wind_gust_kmh: float | None
    partial_data: bool
    data_quality: str
    forecast_fetched_at: datetime | None


def evaluate(eta: datetime, forecast: Forecast | None, mode: str) -> WindowResult:
    """Find the worst conditions in the 15 minutes before and after an ETA.

    Args:
        eta: The checkpoint's estimated arrival time. Assumed UTC if naive.
        forecast: The cell's forecast, or None if the provider couldn't be
            reached for this checkpoint at all (NFR-4) -- treated the same
            as "no usable slots," not a crash.
        mode: "driving" or "hiking" -- passed through to severity scoring.

    Returns:
        The worst of three sampled slots (the ETA rounded to the nearest
        15 minutes, plus and minus 15 minutes), tie-broken by
        precipitation rate then wind gust (ADR-006). severity and every
        other field but data_quality are None when no slot in the window
        had usable data.
    """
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
        # Belt-and-suspenders alongside app/api/schemas.py's own
        # normalization: forecast.times is always UTC-aware, and a naive
        # eta would otherwise silently match nothing rather than raise --
        # this function shouldn't depend on every caller having remembered
        # to normalize first. Background:
        # CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected.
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

    # ADR-006: highest severity wins; ties broken by precip rate, then wind gust.
    worst = max(known, key=lambda s: (s.severity, s.raw["precip_rate_mm_h"] or 0, s.raw["wind_gust_kmh"] or 0))

    # Some slots were Unknown, but the worst known slot isn't already
    # severe enough that it wouldn't matter anyway (design §4.5).
    partial_data = len(known) < len(slots) and worst.severity < 2

    # NATIVE_15 vs INTERPOLATED is measured from when this forecast was
    # actually fetched, not from the moment of evaluation -- the native
    # horizon isn't detectable from the response data itself (ADR-009).
    # Background: CODE_NOTES.md#why-data_quality-is-anchored-to-fetch-time-not-evaluation-time.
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
    """One evaluated forecast slot: its time, severity, and raw values."""

    at: datetime
    severity: int | None
    raw: dict | None


def _evaluate_slot(at: datetime, forecast: Forecast, mode: str) -> _Slot:
    """Score one window slot, or mark it Unknown if its data is missing."""
    raw = _slot_at(forecast, at)
    if raw is None or raw["weather_code"] is None:
        return _Slot(at=at, severity=None, raw=None)  # FR-56: missing data is Unknown, never Clear.
    return _Slot(at=at, severity=severity.score(raw, mode), raw=raw)


def _slot_at(forecast: Forecast, target: datetime) -> dict | None:
    """Build severity.score()'s input dict for one exact forecast time.

    Args:
        forecast: The cell's forecast.
        target: The exact timestamp to look up.

    Returns:
        A dict of the slot's raw values, or None if target isn't in the
        forecast's series at all (e.g. past its horizon).
    """
    try:
        i = forecast.times.index(target)
    except ValueError:
        return None

    series = forecast.series
    precip_per_slot = series["precipitation"][i]
    return {
        "weather_code": series["weather_code"][i],
        "temperature_c": series["temperature_2m"][i],
        # 15-minute precipitation is a SUM over that slot, not a rate --
        # x4 gives an hourly-equivalent rate before applying thresholds
        # (data-sources.md §2).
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
