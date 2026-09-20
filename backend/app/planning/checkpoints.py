"""Checkpoint generation: turn a route + its cumulative travel times into
checkpoints every 15 minutes, plus the destination (docs/design.md §4.3).

Works the same for driving and hiking — it only cares about geometry and
a cumulative_times array, and both travel-time models produce that same
shape (chunk 3/3b).
"""

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.planning.geo import cumulative_distances_m

_DEFAULT_INTERVAL_S = 15 * 60
_NEAR_DUPLICATE_S = 2 * 60  # design.md §4.3: merge a checkpoint this close to the destination
_SAFETY_MAX_TARGETS = 500  # not the real FR-7/FR-19 business limit — just a guard against a
# runaway loop if bad input ever slips through (e.g. a corrupted cumulative_times array)


@dataclass
class Checkpoint:
    seq: int
    lon: float
    lat: float
    elevation_m: float | None
    cumulative_distance_m: float
    offset_s: float  # seconds since departure
    eta: datetime


def generate(
    geometry: list[tuple[float, float, float | None]],
    cumulative_times: list[float],
    departure_at: datetime,
    interval_s: int = _DEFAULT_INTERVAL_S,
) -> list[Checkpoint]:
    """One checkpoint every `interval_s`, plus the destination.

    geometry/cumulative_times: aligned, one-to-one, from a Route and
    either travel-time model. cumulative_times must be non-decreasing —
    both models guarantee this (see their own tests) — that's what makes
    the binary search below valid.
    """
    distances = cumulative_distances_m(geometry)
    targets = _target_times(cumulative_times[-1], interval_s)

    checkpoints = []
    for seq, t in enumerate(targets):
        lon, lat, elevation_m, distance_m = _interpolate_at(t, geometry, cumulative_times, distances)
        checkpoints.append(
            Checkpoint(
                seq=seq,
                lon=lon,
                lat=lat,
                elevation_m=elevation_m,
                cumulative_distance_m=distance_m,
                offset_s=t,
                eta=departure_at + timedelta(seconds=t),
            )
        )
    return checkpoints


def _target_times(total_time_s: float, interval_s: int) -> list[float]:
    targets = []
    t = 0.0
    while t < total_time_s and len(targets) < _SAFETY_MAX_TARGETS:
        targets.append(t)
        t += interval_s
    targets.append(total_time_s)  # always end at the destination

    # a checkpoint within 2 minutes of the destination is redundant with
    # it — drop that one in favor of the destination alone
    if len(targets) >= 2 and (targets[-1] - targets[-2]) < _NEAR_DUPLICATE_S:
        del targets[-2]

    return targets


def _interpolate_at(
    t: float,
    geometry: list[tuple[float, float, float | None]],
    cumulative_times: list[float],
    distances: list[float],
) -> tuple[float, float, float | None, float]:
    # cumulative_times is sorted (non-decreasing) by construction, so a
    # binary search finds the bracketing vertex in O(log n) instead of
    # scanning from the start for every checkpoint
    k = bisect.bisect_right(cumulative_times, t) - 1
    k = max(0, min(k, len(geometry) - 2))  # keep k+1 in bounds at both ends

    span = cumulative_times[k + 1] - cumulative_times[k]
    fraction = (t - cumulative_times[k]) / span if span > 0 else 0.0

    lon = _lerp(geometry[k][0], geometry[k + 1][0], fraction)
    lat = _lerp(geometry[k][1], geometry[k + 1][1], fraction)
    elevation_m = _lerp_optional(geometry[k][2], geometry[k + 1][2], fraction)
    distance_m = _lerp(distances[k], distances[k + 1], fraction)

    return lon, lat, elevation_m, distance_m


def _lerp(a: float, b: float, fraction: float) -> float:
    # straight-line interpolation, not spherical — fine at route-vertex
    # spacing (meters to low hundreds of meters), where the difference is
    # negligible
    return a + (b - a) * fraction


def _lerp_optional(a: float | None, b: float | None, fraction: float) -> float | None:
    if a is None or b is None:
        return None
    return _lerp(a, b, fraction)
