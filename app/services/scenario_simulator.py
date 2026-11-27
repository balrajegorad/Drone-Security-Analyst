"""Scripted 'day in the life of a property' for the docked drone.

The assignment allows simulating video with text descriptions. This module builds a
timestamped sequence of FrameEvents (simulated clock + telemetry + frame description
+ detected objects) that exercises every rule, including the brief's own examples:

  * "Blue Ford F150 spotted at Garage, 12:00."   (second visit -> repeat_visit alert)
  * "Person loitering at Main Gate, 00:01."       (night loitering)

Each patrol is a short mission; between missions the drone is docked, so timestamps
jump across the day. Include negative controls (a person merely walking by, a truck
that stays parked) so tests can prove the rules do NOT over-fire.

CLI:
    python -m app.services.scenario_simulator            # print the scenario
    python -m app.services.scenario_simulator --export   # write data/scenarios/property_day.json
"""

from __future__ import annotations

import json
import sys
from app.services.property_time import PROPERTY_TZ
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from app.schemas.event import FrameEvent, ObjectObservation, TelemetrySample

# Property layout: name -> (latitude, longitude)
LOCATIONS = {
    "Main Gate": (18.5204, 73.8567),
    "Garage": (18.5207, 73.8569),
    "Parking Area": (18.5210, 73.8570),
    "Warehouse": (18.5220, 73.8580),
}

SCENARIO_DIR = Path("data/scenarios")


def _obj(object_type, color="", make="", model="", activity="", other=""):
    return ObjectObservation(
        object_type=object_type,
        attributes={
            "color": color, "make": make, "model": model,
            "activity": activity, "other_details": other,
        },
    )


def _script():
    """(hh:mm:ss, location, altitude_m, battery_%, description, [objects])"""
    hoodie = lambda act: _obj("person", "dark", activity=act, other="hoodie")
    truck = lambda act: _obj("pickup truck", "blue", "Ford", "F150", activity=act)

    return [
        # --- Mission 1: night loitering at the main gate -------------------------
        ("00:00:00", "Main Gate", 20, 90, "Person in a dark hoodie standing near the main gate, facing the entrance.", [hoodie("standing")]),
        ("00:00:30", "Main Gate", 20, 89, "Same person still standing by the gate, looking at the lock.", [hoodie("standing")]),
        ("00:01:00", "Main Gate", 20, 89, "Person in a dark hoodie remains at the main gate, has not moved.", [hoodie("standing")]),
        ("00:01:30", "Main Gate", 20, 88, "Person still at the main gate, now glancing around.", [hoodie("standing")]),
        ("00:02:00", "Main Gate", 20, 88, "Person walks away from the gate toward the road.", [hoodie("walking away")]),

        # --- Mission 2: night intrusion at the warehouse -------------------------
        ("02:10:00", "Warehouse", 20, 87, "Person with a flashlight at the warehouse side door.", [_obj("person", "black", activity="standing", other="flashlight")]),
        ("02:10:30", "Warehouse", 20, 86, "Person attempting to open the warehouse side door.", [_obj("person", "black", activity="standing", other="flashlight")]),

        # --- Mission 3: truck enters, parks (visit 1) -----------------------------
        ("08:15:00", "Main Gate", 20, 85, "Blue Ford F150 pickup truck driving in through the main gate.", [truck("driving in")]),
        ("08:15:30", "Garage", 20, 84, "Blue Ford F150 parked in front of the garage.", [truck("parked")]),

        # --- Mission 4: daytime controls + altitude excursion ----------------------
        ("09:30:00", "Parking Area", 128, 83, "White Toyota Camry parked in the visitor parking area.", [_obj("sedan", "white", "Toyota", "Camry", activity="parked")]),
        ("09:30:30", "Parking Area", 22, 83, "White Toyota Camry still parked; nothing else of note.", [_obj("sedan", "white", "Toyota", "Camry", activity="parked")]),
        ("09:40:00", "Main Gate", 20, 82, "Blue Ford F150 driving out through the main gate, leaving the property.", [truck("driving out, leaving")]),

        # --- Mission 5: truck is back at the garage (visit 2) ----------------------
        ("12:00:00", "Garage", 20, 80, "Blue Ford F150 parked at the garage.", [truck("parked")]),
        ("12:00:30", "Garage", 20, 79, "Blue Ford F150 parked at the garage, no activity.", [truck("parked")]),

        # --- Mission 6: daytime person walking by (negative control) ---------------
        ("14:00:00", "Main Gate", 20, 78, "Person in a grey jacket walking past the main gate.", [_obj("person", "grey", activity="walking", other="jacket")]),
        ("14:00:30", "Main Gate", 20, 78, "Person in a grey jacket walking along the road beyond the gate.", [_obj("person", "grey", activity="walking", other="jacket")]),

        # --- Mission 7: truck still parked (no new visit) + low battery -------------
        ("15:40:00", "Garage", 20, 19, "Blue Ford F150 still parked at the garage.", [truck("parked")]),
        ("15:40:30", "Garage", 20, 18, "Blue Ford F150 still parked at the garage; drone returning to dock.", [truck("parked")]),

        # --- Mission 8: unknown vehicle idling at the gate at night -----------------
        ("23:10:00", "Main Gate", 20, 92, "White van idling outside the main gate with headlights on.", [_obj("van", "white", activity="idling")]),
        ("23:10:30", "Main Gate", 20, 91, "White van still idling at the gate, driver not visible.", [_obj("van", "white", activity="idling")]),
    ]


def build_scenario(base_date: Optional[date] = None) -> list[FrameEvent]:
    base_date = base_date or date.today()
    frames = []
    for number, (clock, location, altitude, battery, description, objects) in enumerate(
        _script(), start=1
    ):
        hh, mm, ss = (int(x) for x in clock.split(":"))
        ts = datetime(base_date.year, base_date.month, base_date.day, hh, mm, ss,
                      tzinfo=PROPERTY_TZ)
        lat, lon = LOCATIONS[location]
        frames.append(FrameEvent(
            frame_number=number,
            timestamp=ts,
            telemetry=TelemetrySample(
                timestamp=ts, latitude=lat, longitude=lon, altitude=float(altitude),
                location_name=location, battery_percent=float(battery),
            ),
            flags={"source": "scripted_simulation"},
            description=description,
            objects=objects,
        ))
    return frames


# ---------------------------------------------------------------- JSON import/export

def frames_to_json(frames: list[FrameEvent]) -> list[dict]:
    return [
        {
            "frame_number": f.frame_number,
            "timestamp": f.timestamp.isoformat(),
            "location": f.location,
            "latitude": f.telemetry.latitude,
            "longitude": f.telemetry.longitude,
            "altitude": f.telemetry.altitude,
            "battery_percent": f.telemetry.battery_percent,
            "description": f.description,
            "objects": [
                {"object_type": o.object_type, "attributes": o.attributes}
                for o in f.objects
            ],
        }
        for f in frames
    ]


def load_scenario_json(path) -> list[FrameEvent]:
    """Load a custom scenario so reviewers can try their own events."""
    rows = json.loads(Path(path).read_text())
    frames = []
    for row in rows:
        ts = datetime.fromisoformat(row["timestamp"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=PROPERTY_TZ)
        frames.append(FrameEvent(
            frame_number=row["frame_number"],
            timestamp=ts,
            telemetry=TelemetrySample(
                timestamp=ts,
                latitude=row["latitude"], longitude=row["longitude"],
                altitude=row.get("altitude", 20.0),
                location_name=row["location"],
                battery_percent=row.get("battery_percent"),
            ),
            flags={"source": "scripted_simulation"},
            description=row["description"],
            objects=[
                ObjectObservation(o["object_type"], o.get("attributes", {}))
                for o in row.get("objects", [])
            ],
        ))
    return frames


def get_scenario(name: str = "property_day", base_date: Optional[date] = None):
    if name == "property_day":
        return build_scenario(base_date)
    path = SCENARIO_DIR / f"{name}.json"
    if not path.exists():
        raise ValueError(f"Unknown scenario '{name}'")
    return load_scenario_json(path)


if __name__ == "__main__":
    frames = build_scenario()
    if "--export" in sys.argv:
        SCENARIO_DIR.mkdir(parents=True, exist_ok=True)
        out = SCENARIO_DIR / "property_day.json"
        out.write_text(json.dumps(frames_to_json(frames), indent=2))
        print(f"Wrote {len(frames)} frames to {out}")
    else:
        for f in frames:
            print(f"#{f.frame_number:02d} {f.timestamp:%H:%M:%S} [{f.location}] {f.description}")
