"""Read the curated trail catalog from PostgreSQL without calling a routing provider"""

import os

from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row


def find_trails(query: str = "") -> list[dict]:
    """Load trails alphabetically, optionally matching part of their name

    Args:
        query: Case-insensitive name text; empty or whitespace text returns all trails
            SQL wildcard characters are treated as ordinary text

    Returns:
        Catalog rows with ID, name, region, named trailhead/destination points in
        degrees, recorded distance_m, and elevation_gain_m, or an empty list
        Measurements describe a one-way hike rather than a round trip

    Raises:
        HTTPException: 503 if DATABASE_URL is missing or PostgreSQL cannot read the catalog
    """
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise HTTPException(status_code=503, detail="The trail catalog is not configured")

    # The context manager closes the connection even if the query fails
    try:
        with psycopg.connect(database_url, connect_timeout=5, row_factory=dict_row) as connection:
            # Parameters keep user text separate from SQL commands; empty text matches every name
            rows = connection.execute(
                """
                SELECT id, name, region, trailhead_lat, trailhead_lon,
                       destination_lat, destination_lon, distance_m, elevation_gain_m
                FROM trails
                WHERE strpos(lower(name), lower(%s)) > 0
                ORDER BY name
                """,
                (query.strip(),),
            ).fetchall()
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="The trail catalog is temporarily unavailable") from error

    # Give the frontend named points instead of exposing database column names
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "region": row["region"],
            "trailhead": {"lat": row["trailhead_lat"], "lon": row["trailhead_lon"]},
            "destination": {"lat": row["destination_lat"], "lon": row["destination_lon"]},
            "distance_m": row["distance_m"],
            "elevation_gain_m": row["elevation_gain_m"],
        }
        for row in rows
    ]
