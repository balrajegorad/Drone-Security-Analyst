"""Offline replay of Streamlit observation CSV; no DB or Ollama required."""
import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from app.schemas.event import FrameEvent, ObjectObservation, TelemetrySample
from app.services.alert_service import SecurityEngine


def replay(path):
    engine = SecurityEngine()
    start = datetime(2026, 1, 1, 6, 30, tzinfo=timezone.utc)
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = sorted(csv.DictReader(f), key=lambda r: float(r['timestamp_seconds']))
    for row in rows:
        if row['observation_type'] != 'frame_analysis':
            continue
        raw = row['attributes.objects'].strip()
        objects = json.loads(raw if raw.startswith('[') else '[' + raw + ']')
        ts = start + timedelta(seconds=float(row['timestamp_seconds']))
        engine.process_frame(FrameEvent(int(row['sample_number']), ts,
            TelemetrySample(ts, 0, 0, 35, 'Unverified location'),
            row['attributes.description'], [ObjectObservation(o['object_type'], o['attributes']) for o in objects],
            flags={'simulated_telemetry': True}))
    for e in engine.tracker.entities.values():
        print(e.label, 'visits:', e.visit_count, 'presence episodes:', e.presence_episodes)
    print('Alerts:', len(engine.alerts))
    return engine

if __name__ == '__main__':
    replay(sys.argv[1])
