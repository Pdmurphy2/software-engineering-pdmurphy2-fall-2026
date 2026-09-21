import json
import math
from pathlib import Path

import pytest

from app.planning.geo import haversine_km
from app.planning.travel_time import tobler

FIXTURES = Path(__file__).parent / "fixtures"

# 1/111 degrees latitude is ~1 km — a real haversine distance, not a guess
_LAT_1KM = 0.009009


def _flat_geometry(elevation: float = 100.0) -> list[tuple[float, float, float]]:
    return [(-107.0, 38.0, elevation), (-107.0, 38.0 + _LAT_1KM, elevation)]


def _sloped_geometry(elevation_delta_m: float) -> list[tuple[float, float, float]]:
    return [(-107.0, 38.0, 100.0), (-107.0, 38.0 + _LAT_1KM, 100.0 + elevation_delta_m)]


def test_fr11_flat_ground_is_about_5_kmh():
    times = tobler.cumulative_times(_flat_geometry(), pace="average")

    # design.md §4.2: flat ground gives ~5.0 km/h -> ~1 km takes ~720s
    assert times[-1] == pytest.approx(720, rel=0.05)


def test_fr11_gentle_downhill_is_faster_than_flat():
    # Tobler's function peaks at a slight downhill (the +0.05 offset), not
    # on flat ground — this is the whole point of that offset existing
    flat_time = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    downhill_time = tobler.cumulative_times(_sloped_geometry(-50.0), pace="average")[-1]  # ~-5% grade

    assert downhill_time < flat_time


def test_fr11_steep_terrain_hits_the_speed_floor():
    # near-vertical shouldn't blow up to zero speed / infinite time
    times = tobler.cumulative_times(_sloped_geometry(900.0), pace="average")  # ~90% grade

    assert 0 < times[-1] < 3600 * 5  # positive, and not "forever"


def test_fr12_pace_factor_scales_time():
    fast = tobler.cumulative_times(_flat_geometry(), pace="fast")[-1]
    average = tobler.cumulative_times(_flat_geometry(), pace="average")[-1]
    slow = tobler.cumulative_times(_flat_geometry(), pace="slow")[-1]

    assert fast < average < slow


def test_missing_elevation_is_treated_as_flat_not_a_crash():
    # US-11: absent elevation data shouldn't crash the calculation
    geometry = [(-107.0, 38.0, None), (-107.0, 38.0 + _LAT_1KM, None)]

    times = tobler.cumulative_times(geometry, pace="average")

    assert times[-1] == pytest.approx(720, rel=0.05)  # same as flat ground


def test_cumulative_times_starts_at_zero_and_never_decreases():
    times = tobler.cumulative_times(_sloped_geometry(20.0), pace="average")

    assert times[0] == 0.0
    assert all(b >= a for a, b in zip(times, times[1:]))


def _dense_climbing_geometry(
    n_segments: int, total_distance_km: float, total_climb_m: float
) -> list[tuple[float, float, float]]:
    """n_segments evenly-spaced points climbing total_climb_m over
    total_distance_km -- lets the same physical climb be sampled at
    different point densities."""
    geometry = []
    for i in range(n_segments + 1):
        fraction = i / n_segments
        lat = 38.0 + _LAT_1KM * total_distance_km * fraction
        elevation = 100.0 + total_climb_m * fraction
        geometry.append((-107.0, lat, elevation))
    return geometry


def test_dense_short_segments_do_not_ignore_real_elevation_gain():
    # found via external audit, then reproduced directly: a run of
    # sub-5m segments used to inherit a stale/zero slope and silently
    # ignore the real elevation change happening across them (e.g. dense
    # OSM vertices on a switchback). The same physical climb, just sampled
    # more finely, must not come out dramatically faster purely because of
    # how densely the route happens to be sampled.
    coarse = tobler.cumulative_times(_dense_climbing_geometry(50, 0.4, 80.0), pace="average")[-1]  # 8m segments
    dense = tobler.cumulative_times(_dense_climbing_geometry(100, 0.4, 80.0), pace="average")[-1]  # 4m segments

    assert dense == pytest.approx(coarse, rel=0.15)


def test_real_montrose_route_takes_a_plausible_time():
    # sanity check against the actual recorded route from ADR-010 — the
    # real 3.05 km trail segment, not a synthetic example
    fixture = json.loads((FIXTURES / "ors_hiking_route.json").read_text())
    geometry = [tuple(point) for point in fixture["features"][0]["geometry"]["coordinates"]]

    times = tobler.cumulative_times(geometry, pace="average")

    # 3.05 km at the ~5 km/h flat-ground baseline is ~37 min; ADR-010 found
    # this trail is gentle terrain, so it should land in that neighborhood
    assert times[-1] / 60 == pytest.approx(37, rel=0.25)


def _bearing_offset(lon: float, lat: float, distance_km: float, bearing_deg: float) -> tuple[float, float]:
    """Move (lon, lat) by distance_km along a compass bearing (0 = north,
    180 = south) -- a flat-earth approximation, fine at meter scale. The
    test below verifies the resulting distances directly with the real
    haversine_km rather than trusting this math, so an approximation error
    here can't hide a real bug."""
    lat_rad = math.radians(lat)
    dlat = (distance_km / 111.32) * math.cos(math.radians(bearing_deg))
    dlon = (distance_km / (111.32 * math.cos(lat_rad))) * math.sin(math.radians(bearing_deg))
    return lon + dlon, lat + dlat


def test_hairpin_bend_does_not_appear_artificially_steep():
    # found via a second external-audit pass, after the merge-window fix
    # above landed: the fix still measured slope using the straight-line
    # (haversine) distance between the merged window's start and end
    # points, not the actual path walked between them. That's harmless on a
    # straight segment (the two distances coincide) but wrong on a bend --
    # a hairpin's endpoints sit much closer together than the path
    # connecting them, so the same real elevation change over a much
    # shorter apparent "distance" reads as an artificially steep slope,
    # and Tobler's function makes artificially steep terrain artificially
    # slow.
    lon0, lat0 = -107.0, 38.0
    climb_m = 2.42
    segment_km = 0.00303  # ~3.03 m per leg, each under _MIN_SEGMENT_M -- forces a merge

    # straight: two collinear segments heading due north
    lon1, lat1 = _bearing_offset(lon0, lat0, segment_km, bearing_deg=0)
    lon2, lat2 = _bearing_offset(lon1, lat1, segment_km, bearing_deg=0)
    straight = [(lon0, lat0, 100.0), (lon1, lat1, 100.0 + climb_m / 2), (lon2, lat2, 100.0 + climb_m)]

    # hairpin: same two leg lengths, second leg sharply reverses course --
    # a 150 deg turn from the first leg's heading, deliberately NOT a full
    # 180 deg U-turn. A full reversal lands back close enough to the start
    # point, at this coordinate scale, that floating-point rounding inside
    # haversine_km can make the endpoint distance compute as EXACTLY 0.0 --
    # which trips this function's *other* zero-distance guard (elev1 is
    # None or elev2 is None or path_km == 0: slope = 0.0, i.e. "flat") and
    # tests that branch instead of the steep-slope bug this is actually
    # checking for. Caught by advisor re-deriving the arithmetic after the
    # first version of this test gave a result backwards from Codex's own
    # reproduction -- confirmed directly below, not just reasoned about.
    lon1h, lat1h = _bearing_offset(lon0, lat0, segment_km, bearing_deg=0)
    lon2h, lat2h = _bearing_offset(lon1h, lat1h, segment_km, bearing_deg=150)
    hairpin = [(lon0, lat0, 100.0), (lon1h, lat1h, 100.0 + climb_m / 2), (lon2h, lat2h, 100.0 + climb_m)]

    # confirm this geometry is actually a hairpin before trusting the
    # comparison below -- endpoint-to-endpoint distance much shorter than
    # the real path length, but still meaningfully nonzero (not the
    # degenerate near-0m case described above) -- verified directly rather
    # than assumed
    path_km = haversine_km(lon0, lat0, lon1h, lat1h) + haversine_km(lon1h, lat1h, lon2h, lat2h)
    endpoint_km = haversine_km(lon0, lat0, lon2h, lat2h)
    assert 0.0005 < endpoint_km < path_km * 0.5

    straight_time = tobler.cumulative_times(straight, pace="average")[-1]
    hairpin_time = tobler.cumulative_times(hairpin, pace="average")[-1]

    # same real path distance, same real elevation change -> same real
    # slope -> should take about the same time, regardless of the bend
    assert hairpin_time == pytest.approx(straight_time, rel=0.1)
