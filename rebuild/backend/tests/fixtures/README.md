# Recorded route responses

These responses are copied unchanged from `reference/backend/tests/fixtures/` so the rebuild's
tests run independently of the reference app and never need a real API key or internet access

- `ors_driving_route.json`: Montrose to Ridgway, recorded from openrouteservice on 2026-09-19
- `ors_hiking_route.json`: Montrose Riverway Trail segment with elevation, recorded on 2026-09-19
- `open_meteo_single.json`: one Montrose-area 15-minute forecast, recorded during reference chunk 5a
- `open_meteo_batch.json`: two forecast locations that echo identical grid coordinates, from chunk 5a

Distances are meters, durations are seconds, and coordinates are longitude first
Hiking coordinates include elevation in meters as their third value
Weather temperatures are Celsius, gusts are km/h, and precipitation is millimeters per 15-minute slot
