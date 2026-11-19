"""Describe the trip inputs and check their values before a handler uses them"""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator


class Point(BaseModel):
    """A named latitude and longitude in degrees, rather than an ordered pair"""

    # Latitude runs south to north; longitude runs west to east
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)    # South Pole through North Pole
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)  # Valid longitude range in degrees


class Trail(BaseModel):
    """A catalog entry with named endpoints and recorded one-way measurements

    The ID identifies the database row, not a route from the provider
    Trailhead and destination use latitude/longitude in degrees
    Distance and elevation gain are recorded catalog meters; the planner calculates
    its own route and estimated duration when the user submits these endpoints
    """

    id: UUID
    name: str
    region: str
    trailhead: Point
    destination: Point
    distance_m: float = Field(ge=0, allow_inf_nan=False)
    elevation_gain_m: float = Field(ge=0, allow_inf_nan=False)


class TripRequest(BaseModel):
    """Required trip inputs with driving or hiking and a departure within seven days"""

    origin: Point
    destination: Point
    mode: Literal["driving", "hiking"]

    # Require a timezone so the server does not have to guess the selected moment
    departure_at: AwareDatetime

    @field_validator("departure_at")
    @classmethod
    def validate_departure(cls, departure: datetime) -> datetime:
        """Check the forecast window and express the departure in UTC

        Args:
            departure: Parsed departure with a timezone, supplied by Pydantic

        Returns:
            The same moment in UTC, from now through seven days from now

        Raises:
            ValueError: If departure is before the server's current time or more
                than seven days ahead
        """
        # Pydantic calls this after parsing departure_at as a timezone-aware datetime
        # Compare timezone-aware values against the server's current time
        departure_utc = departure.astimezone(timezone.utc)
        now = datetime.now(timezone.utc)
        latest_departure = now + timedelta(days=7)

        if departure_utc < now:
            raise ValueError("Departure must be now or in the future")

        if departure_utc > latest_departure:
            raise ValueError("Departure must be within the next seven days")

        return departure_utc
