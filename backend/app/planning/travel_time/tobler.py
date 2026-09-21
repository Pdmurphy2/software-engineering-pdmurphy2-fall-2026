"""Tobler's hiking function: hiking speed from slope (docs/design.md §4.2).

Ignores ORS's own hiking duration entirely (ADR-004) — this is the whole
reason hiking is trustworthy here when the instructor didn't trust an
API's hiking-time estimate. Only inputs are geometry and elevation, both
of which we already have from the ORS adapter (chunk 2).
"""

import math

from app.planning.geo import haversine_km

_PACE_FACTORS = {"slow": 0.8, "average": 1.0, "fast": 1.2}

_MIN_SPEED_KMH = 0.5  # floor, so extreme terrain gives a slow answer, not an infinite one
_SLOPE_CLAMP = 1.0  # ±45°; steeper than this is measurement noise, not real trail
_MIN_SEGMENT_M = 5.0  # shorter than this and slope is dominated by GPS/DEM noise
_SMOOTHING_WINDOW = 5  # points, centered, before computing any slopes


def cumulative_times(
    geometry: list[tuple[float, float, float | None]], pace: str = "average"
) -> list[float]:
    """Seconds elapsed at each point in `geometry`; result[0] is always 0.0.

    geometry: (lon, lat, elevation_m) triples in travel order, e.g. from
    app.providers.ors.Route.geometry. One output value per input point —
    the checkpoint generator (next chunk) needs that alignment to
    interpolate a location between two consecutive vertices.
    """
    if len(geometry) < 2:
        return [0.0] * len(geometry)

    pace_factor = _PACE_FACTORS[pace]
    elevations = _smooth_elevations([point[2] for point in geometry])

    cumulative_seconds = [0.0]
    i = 1
    while i < len(geometry):
        # extend the window forward until it's wide enough for its own
        # slope to mean anything, rather than borrowing a stale slope from
        # wherever the last "long enough" segment happened to be. Real bug
        # found via external audit: a whole run of sub-5m segments (dense
        # OSM vertices, e.g. on a switchback) used to inherit whatever
        # slope preceded the run -- 0.0 if the run started at the very
        # first point -- silently ignoring the real elevation change
        # happening across it. This measures that change directly instead.
        #
        # Second bug, found by a later audit pass: "wide enough" and the
        # slope itself must both be measured along the actual PATH walked
        # through the window, not the straight-line (haversine) distance
        # between the window's start and end points. Those two distances
        # only coincide on a straight segment -- on a bend or hairpin, the
        # endpoints sit much closer together than the path connecting them,
        # so the same real elevation change over that shorter apparent
        # distance reads as an artificially steep slope. Fixed by
        # accumulating each sub-segment's own length as the window
        # extends, and reusing those exact lengths below instead of
        # recomputing them.
        j = i
        lon_prev, lat_prev, _ = geometry[i - 1]
        path_km = 0.0
        segment_lengths_km: list[float] = []
        while True:
            lon_cur, lat_cur, _ = geometry[j]
            step_km = haversine_km(lon_prev, lat_prev, lon_cur, lat_cur)
            path_km += step_km
            segment_lengths_km.append(step_km)
            if path_km * 1000 >= _MIN_SEGMENT_M or j == len(geometry) - 1:
                break
            lon_prev, lat_prev = lon_cur, lat_cur
            j += 1

        elev1, elev2 = elevations[i - 1], elevations[j]
        if elev1 is None or elev2 is None or path_km == 0:
            slope = 0.0  # missing elevation, or a zero-length window: treat as flat (US-11)
        else:
            slope = (elev2 - elev1) / (path_km * 1000)
            slope = max(-_SLOPE_CLAMP, min(_SLOPE_CLAMP, slope))

        # Tobler's hiking function. Peak speed is at slope = -0.05 (a
        # gentle downhill), not slope = 0 (flat) — that's what the +0.05
        # is for, and it matches how people actually hike.
        speed_kmh = 6 * math.exp(-3.5 * abs(slope + 0.05)) * pace_factor
        speed_kmh = max(speed_kmh, _MIN_SPEED_KMH)

        # this run's slope applies to every sub-segment inside it, each at
        # its own real path length (already measured above, while the
        # window was extending) -- one output value per input point is
        # still required (the checkpoint generator interpolates between
        # consecutive geometry points), just no longer computed from a
        # borrowed slope or a straight-line shortcut across a bend
        for step_km in segment_lengths_km:
            segment_hours = step_km / speed_kmh
            cumulative_seconds.append(cumulative_seconds[-1] + segment_hours * 3600)

        i = j + 1

    return cumulative_seconds


def _smooth_elevations(elevations: list[float | None]) -> list[float | None]:
    """Centered moving average, window of 5, to reduce DEM noise before
    computing any slope. None values are excluded from the average, not
    treated as 0.

    Skipped entirely on routes shorter than the window: the "neighborhood"
    would cover the whole route, averaging distinct points together and
    erasing real elevation change instead of just filtering noise."""
    if len(elevations) < _SMOOTHING_WINDOW:
        return list(elevations)

    half = _SMOOTHING_WINDOW // 2
    smoothed = []
    for i in range(len(elevations)):
        window = [e for e in elevations[max(0, i - half) : i + half + 1] if e is not None]
        smoothed.append(sum(window) / len(window) if window else None)
    return smoothed
