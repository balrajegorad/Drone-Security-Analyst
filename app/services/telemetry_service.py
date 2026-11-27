"""Telemetry for REAL video uploads (the drone log is simulated).

For scripted scenarios, telemetry is part of each frame (see scenario_simulator).
For an uploaded video there is no flight log, so we derive a plausible one from the
elapsed time: the drone patrols Main Gate -> Parking Area -> Warehouse.
"""


def get_telemetry_at(timestamp, elapsed_seconds):

    if elapsed_seconds < 30:
        location, latitude, longitude = "Main Gate", 18.5204, 73.8567

    elif elapsed_seconds < 60:
        location, latitude, longitude = "Parking Area", 18.5210, 73.8570

    else:
        location, latitude, longitude = "Warehouse", 18.5220, 73.8580

    return {
        "recorded_at": timestamp,
        "latitude": latitude,
        "longitude": longitude,
        "altitude": 20.0,
        "location_name": location,
        # Battery drains ~1% per 30 s of flight, floor at 5%.
        "battery_percent": max(5.0, 95.0 - elapsed_seconds / 30.0),
    }
