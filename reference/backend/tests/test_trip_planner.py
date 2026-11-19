from datetime import UTC, datetime, timedelta

import pytest

from app.planning import trip_planner
from app.providers import ors
from app.providers.open_meteo import Forecast
from app.weather import forecast_service
from tests.factories import (
    DEPARTURE,
    clear_forecast,
    driving_route,
    forecast_times,
    long_hiking_route,
)


def _mock_clear_forecasts(monkeypatch):
    """Replace the provider call with clear forecasts for each requested cell."""
    monkeypatch.setattr(
        forecast_service.open_meteo, "get_forecasts", lambda cells: [clear_forecast(*cell) for cell in cells]
    )


def test_plans_a_hiking_trip_end_to_end(monkeypatch, db_session):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())
    _mock_clear_forecasts(monkeypatch)

    result = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.05),
        mode="hiking",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=False,
        db=db_session,
    )

    assert len(result.checkpoints) >= 3  # about an hour of hiking -> several 15-min checkpoints
    assert result.checkpoints[0].seq == 0
    assert result.checkpoints[-1].lat == pytest.approx(38.05)  # last checkpoint reaches the destination
    assert result.worst_severity == 0  # everything clear
    assert result.unknown_checkpoints == 0
    assert result.arrival_at == DEPARTURE + timedelta(seconds=result.duration_s)


def test_worst_checkpoint_is_identified_by_max_severity(monkeypatch, db_session):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())

    def one_severe_cell(cells):
        return [clear_forecast(lat, lon, weather_code=95 if lat > 38.03 else 0) for lat, lon in cells]

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", one_severe_cell)

    result = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.05),
        mode="hiking",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=False,
        db=db_session,
    )

    assert result.worst_severity == 4
    worst_checkpoint = next(
        checkpoint for checkpoint in result.checkpoints if checkpoint.seq == result.worst_checkpoint_seq
    )
    assert worst_checkpoint.weather.severity == 4
    assert any(checkpoint.weather.severity == 0 for checkpoint in result.checkpoints)  # Other cells remain clear.


def test_driving_uses_ors_duration_directly_not_tobler(monkeypatch, db_session):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: driving_route())
    _mock_clear_forecasts(monkeypatch)

    result = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.02),
        mode="driving",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=False,
        db=db_session,
    )

    assert result.duration_s == pytest.approx(200.0)  # the driving fixture's own total, not a guess


def test_route_not_found_propagates_unhandled(monkeypatch, db_session):
    def raise_not_found(**kwargs):
        raise ors.RouteNotFoundError("no route between these points")

    monkeypatch.setattr(trip_planner.ors, "get_route", raise_not_found)

    with pytest.raises(ors.RouteNotFoundError):
        trip_planner.plan(
            origin=(-107.0, 38.0),
            destination=(-107.0, 38.05),
            mode="hiking",
            departure_at=DEPARTURE,
            pace="average",
            out_and_back=False,
            db=db_session,
        )


def test_fr7_hiking_route_over_50km_is_rejected(monkeypatch, db_session):
    # One degree of latitude is about 111 km, comfortably over the 50 km limit.
    long_route = ors.Route(
        geometry=[(-107.0, 38.0, 100.0), (-107.0, 39.0, 100.0)], distance_m=0.0, duration_s=0.0, steps=[]
    )
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_route)

    with pytest.raises(trip_planner.RouteTooLongError):
        trip_planner.plan(
            origin=(-107.0, 38.0),
            destination=(-107.0, 39.0),
            mode="hiking",
            departure_at=DEPARTURE,
            pace="average",
            out_and_back=False,
            db=db_session,
        )


def test_fr7_driving_route_over_12_hours_is_rejected(monkeypatch, db_session):
    # Give one short step a 13-hour duration to exercise the time limit directly.
    # Bug history: CODE_NOTES.md#trip-planning-order.
    long_route = ors.Route(
        geometry=[(-107.0, 38.0, None), (-107.0, 38.01, None)],
        distance_m=1000.0,
        duration_s=13 * 3600,
        steps=[ors.Step(distance_m=1000.0, duration_s=13 * 3600, way_points=(0, 1))],
    )
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_route)

    with pytest.raises(trip_planner.RouteTooLongError):
        trip_planner.plan(
            origin=(-107.0, 38.0),
            destination=(-107.0, 38.01),
            mode="driving",
            departure_at=DEPARTURE,
            pace="average",
            out_and_back=False,
            db=db_session,
        )


def test_fr15_out_and_back_roughly_doubles_hiking_distance(monkeypatch, db_session):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())
    _mock_clear_forecasts(monkeypatch)

    one_way = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.05),
        mode="hiking",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=False,
        db=db_session,
    )
    round_trip = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.05),
        mode="hiking",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=True,
        db=db_session,
    )

    assert round_trip.distance_m == pytest.approx(2 * one_way.distance_m, rel=0.01)


def test_unknown_checkpoints_are_counted_when_forecast_lacks_coverage(monkeypatch, db_session):
    monkeypatch.setattr(trip_planner.ors, "get_route", lambda **kwargs: long_hiking_route())

    def short_forecast(cells):
        # Cover only 15 minutes before through 15 minutes after departure.
        # Later checkpoints should have unknown weather.
        slot_times = forecast_times(start_offset_min=-15, end_offset_min=30)
        slot_count = len(slot_times)
        return [
            Forecast(
                lat=lat,
                lon=lon,
                elevation_m=2000.0,
                times=slot_times,
                series={
                    "weather_code": [0] * slot_count,
                    "temperature_2m": [15.0] * slot_count,
                    "precipitation": [0.0] * slot_count,
                    "wind_gusts_10m": [10.0] * slot_count,
                    "visibility": [20000.0] * slot_count,
                },
                fetched_at=datetime.now(UTC),
            )
            for lat, lon in cells
        ]

    monkeypatch.setattr(forecast_service.open_meteo, "get_forecasts", short_forecast)

    result = trip_planner.plan(
        origin=(-107.0, 38.0),
        destination=(-107.0, 38.05),
        mode="hiking",
        departure_at=DEPARTURE,
        pace="average",
        out_and_back=False,
        db=db_session,
    )

    assert result.unknown_checkpoints > 0
