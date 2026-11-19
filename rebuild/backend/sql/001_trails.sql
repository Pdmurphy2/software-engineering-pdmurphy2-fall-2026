-- Create the catalog and seed five trails recorded in the reference app
-- Background: reference/CODE_NOTES.md#trail-seed-provenance
-- These measurements are recorded one-way values, not guaranteed future routing results
CREATE TABLE IF NOT EXISTS trails (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    trailhead_lat DOUBLE PRECISION NOT NULL CHECK (trailhead_lat BETWEEN -90 AND 90),
    trailhead_lon DOUBLE PRECISION NOT NULL CHECK (trailhead_lon BETWEEN -180 AND 180),
    destination_lat DOUBLE PRECISION NOT NULL CHECK (destination_lat BETWEEN -90 AND 90),
    destination_lon DOUBLE PRECISION NOT NULL CHECK (destination_lon BETWEEN -180 AND 180),
    distance_m DOUBLE PRECISION NOT NULL CHECK (distance_m >= 0),
    elevation_gain_m DOUBLE PRECISION NOT NULL CHECK (elevation_gain_m >= 0)
);

-- Stable IDs let this file run again without duplicating trails or replacing local edits
INSERT INTO trails (
    id, name, region, trailhead_lat, trailhead_lon,
    destination_lat, destination_lon, distance_m, elevation_gain_m
)
VALUES
    ('a08af623-b266-4c1d-9e23-61aed6fd5713', 'Blue Lakes Trail #201', 'Mt. Sneffels Wilderness',
     38.0339793, -107.8076779, 38.002891, -107.815990, 5004.15, 467),
    ('4f80deed-aa51-425e-b93b-e001087b480e', 'Montrose Riverway Trail', 'Montrose',
     38.4884127, -107.8953666, 38.463711, -107.87796, 3986.02, 28),
    ('24e31edc-0699-4652-a08e-d06a73421c24', 'Hanging Lake Trail', 'Glenwood Canyon',
     39.5883038, -107.1923573, 39.6015744, -107.1915223, 2612.79, 322),
    ('dc52338b-42b5-4be4-8954-af32cb935c89', 'Maroon Lake to West Maroon Trail', 'Maroon Bells, Aspen',
     39.0985332, -106.9406985, 39.0882820, -106.9660832, 3064.58, 172),
    ('556e381c-d914-4472-ae0f-4fb4901b17fb', 'Royal Arch Trail', 'Chautauqua, Boulder',
     39.9987932, -105.2829937, 39.9819558, -105.2914851, 2658.19, 384)
ON CONFLICT (id) DO NOTHING;
