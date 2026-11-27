"""Seed the database with the simulated property day.

    python -m app.services.seed_demo
    python -m app.services.seed_demo --scenario my_custom   # data/scenarios/my_custom.json
"""

import argparse

from app.database.connection import SessionLocal
from app.services.pipeline_service import run_scenario
from app.services.scenario_simulator import get_scenario


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="property_day")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        summary = run_scenario(db, get_scenario(args.scenario))
    finally:
        db.close()

    print(f"Session {summary['session_id']}: {summary['frames']} frames, "
          f"{summary['entities']} entities")
    print("\nLOGS")
    for line in summary["logs"]:
        print(f"  {line}")
    print("\nALERTS")
    for alert in summary["alerts"]:
        print(f"  [{alert['severity'].upper()}] {alert['message']}")


if __name__ == "__main__":
    main()
