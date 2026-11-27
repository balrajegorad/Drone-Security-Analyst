from app.database.connection import SessionLocal
from app.database.models import VideoFrame, DetectedObject


def test_frames_indexed():

    db = SessionLocal()

    try:
        frames = db.query(VideoFrame).count()

        assert frames >= 5

    finally:
        db.close()


def test_vehicle_objects_indexed():

    db = SessionLocal()

    try:
        vehicles = (
            db.query(DetectedObject)
            .filter(DetectedObject.object_type == "vehicle")
            .count()
        )

        assert vehicles >= 1

    finally:
        db.close()