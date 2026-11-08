"""Evaluate three forecast slots around a rounded checkpoint arrival time (ADR-006)."""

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
        partial_data: True when some slots are unknown and the highest
            known severity is below 2. False when all slots are unknown.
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
        precipitation rate then wind gust (ADR-006). With no usable slots,
        severity and weather measurements are None, partial_data is False,
        and data_quality is "UNAVAILABLE". forecast_fetched_at still holds
        the retrieval time if a forecast was supplied.
    """
    # A failed fetch has neither weather measurements nor a retrieval timestamp.
    if forecast is None:
        return _unavailable_result(forecast_fetched_at=None)

    if eta.tzinfo is None:
        # Match the provider's aware UTC timestamps even when called outside the API.
        # Background: CODE_NOTES.md#why-a-naive-eta-is-normalized-instead-of-rejected.
        eta = eta.replace(tzinfo=UTC)
    # Round the ETA, then evaluate the preceding, center, and following slots.
    rounded_eta = _round_to_nearest_15(eta)
    window_times = [
        rounded_eta - _WINDOW_HALF_WIDTH,
        rounded_eta,
        rounded_eta + _WINDOW_HALF_WIDTH,
    ]

    # Keep only scored slots; missing slots still count toward the partial-data check below.
    known_slots = []
    for slot_time in window_times:
        slot = _evaluate_slot(slot_time, forecast, mode)
        if slot.severity is not None:
            known_slots.append(slot)

    # No usable weather still retains the supplied forecast's retrieval timestamp.
    if not known_slots:
        return _unavailable_result(forecast_fetched_at=forecast.fetched_at)

    # ADR-006: compare tuple values left to right: severity, precipitation rate, then wind gust.
    # Missing tie-break measurements compare as zero; complete ties keep the first known slot.
    worst_slot = max(
        known_slots,
        key=lambda slot: (
            slot.severity,
            slot.weather_values["precip_rate_mm_h"] or 0,
            slot.weather_values["wind_gust_kmh"] or 0,
        ),
    )

    # Policy flags missing slots only when the highest known severity is below 2.
    has_missing_slots = len(known_slots) < len(window_times)
    partial_data = has_missing_slots and worst_slot.severity < 2

    # Classify resolution using the fetch-relative 48-hour heuristic (ADR-009).
    # Background: CODE_NOTES.md#why-data_quality-is-anchored-to-fetch-time-not-evaluation-time.
    native_horizon_end = forecast.fetched_at + _NATIVE_HORIZON
    if worst_slot.slot_time <= native_horizon_end:
        data_quality = "NATIVE_15"
    else:
        data_quality = "INTERPOLATED"

    return WindowResult(
        severity=worst_slot.severity,
        worst_slot_at=worst_slot.slot_time,
        weather_code=worst_slot.weather_values["weather_code"],
        temperature_c=worst_slot.weather_values["temperature_c"],
        precip_rate_mm_h=worst_slot.weather_values["precip_rate_mm_h"],
        wind_gust_kmh=worst_slot.weather_values["wind_gust_kmh"],
        partial_data=partial_data,
        data_quality=data_quality,
        forecast_fetched_at=forecast.fetched_at,
    )


def _unavailable_result(forecast_fetched_at: datetime | None) -> WindowResult:
    """Build an Unknown result, preserving the supplied forecast retrieval time."""
    return WindowResult(
        severity=None,
        worst_slot_at=None,
        weather_code=None,
        temperature_c=None,
        precip_rate_mm_h=None,
        wind_gust_kmh=None,
        partial_data=False,
        data_quality="UNAVAILABLE",
        forecast_fetched_at=forecast_fetched_at,
    )


@dataclass
class _Slot:
    """One forecast time with its severity and metric weather measurements.

    Unknown slots keep their time but have no severity or weather values.
    """

    slot_time: datetime
    severity: int | None
    weather_values: dict | None


def _evaluate_slot(slot_time: datetime, forecast: Forecast, mode: str) -> _Slot:
    """Score one window slot, or mark it Unknown if its data is missing."""
    weather_values = _slot_at(forecast, slot_time)
    if weather_values is None or weather_values["weather_code"] is None:
        # FR-56: missing data is Unknown, never Clear.
        return _Slot(slot_time=slot_time, severity=None, weather_values=None)
    return _Slot(
        slot_time=slot_time, severity=severity.score(weather_values, mode), weather_values=weather_values
    )


def _slot_at(forecast: Forecast, target: datetime) -> dict | None:
    """Build severity.score()'s input dict for one exact forecast time.

    Args:
        forecast: The cell's forecast.
        target: The exact timestamp to look up.

    Returns:
        Metric values for severity.score, or None if target isn't in the
        forecast's series at all (e.g. past its horizon).
    """
    try:
        slot_index = forecast.times.index(target)
    except ValueError:
        return None

    series = forecast.series

    # Convert the 15-minute precipitation sum in mm to an hourly-equivalent rate (mm/h).
    precipitation_mm = series["precipitation"][slot_index]
    precip_rate_mm_h = None
    if precipitation_mm is not None:
        precip_rate_mm_h = precipitation_mm * 4

    return {
        "weather_code": series["weather_code"][slot_index],
        "temperature_c": series["temperature_2m"][slot_index],
        "precip_rate_mm_h": precip_rate_mm_h,
        "wind_gust_kmh": series["wind_gusts_10m"][slot_index],
        "visibility_m": series["visibility"][slot_index],
    }


def _round_to_nearest_15(timestamp: datetime) -> datetime:
    """Round to the nearest quarter hour, rounding exact halfway cases forward."""
    elapsed_since_quarter = timedelta(
        minutes=timestamp.minute % 15, seconds=timestamp.second, microseconds=timestamp.microsecond
    )
    quarter_start = timestamp - elapsed_since_quarter
    if elapsed_since_quarter >= timedelta(minutes=7, seconds=30):
        return quarter_start + timedelta(minutes=15)
    return quarter_start
