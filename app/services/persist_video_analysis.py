
from app.database.connection import SessionLocal
from app.database.models import VideoObservation, SecurityAlert
from app.services.run_video_analysis import analyze_video


def persist_results(session_id, results):

    db = SessionLocal()

    try:
        for result in results:

            sample_number = result["sample_number"]
            timestamp = result["timestamp"]

            # Store detected marker observations
            for marker in result["markers"]:

                observation_type = f"marker_{marker['color']}"

                existing = db.query(VideoObservation).filter_by(
                    session_id=session_id,
                    sample_number=sample_number,
                    observation_type=observation_type
                ).first()

                if not existing:
                    observation = VideoObservation(
                        session_id=session_id,
                        sample_number=sample_number,
                        timestamp_seconds=timestamp,
                        observation_type=observation_type,
                        attributes=marker
                    )

                    db.add(observation)

            # Store anomaly analysis result
            anomaly = result["anomaly"]

            existing_observation = db.query(VideoObservation).filter_by(
                session_id=session_id,
                sample_number=sample_number,
                observation_type="anomaly_check"
            ).first()

            if not existing_observation:

                observation = VideoObservation(
                    session_id=session_id,
                    sample_number=sample_number,
                    timestamp_seconds=timestamp,
                    observation_type="anomaly_check",
                    attributes=anomaly
                )

                db.add(observation)
                db.flush()

            else:
                observation = existing_observation

            # Generate alert only when an anomaly is detected
            if anomaly["detected"]:

                existing_alert = db.query(SecurityAlert).filter_by(
                    session_id=session_id,
                    alert_type="visual_anomaly",
                    timestamp_seconds=timestamp
                ).first()

                if not existing_alert:

                    alert = SecurityAlert(
                        session_id=session_id,
                        observation_id=observation.id,
                        timestamp_seconds=timestamp,
                        alert_type="visual_anomaly",
                        severity="high",
                        message=(
                            f"Red circular anomaly detected "
                            f"at {timestamp} seconds."
                        )
                    )

                    db.add(alert)

        db.commit()

        print("Video observations saved successfully!")

        alert_count = db.query(SecurityAlert).filter_by(
            session_id=session_id,
            alert_type="visual_anomaly"
        ).count()

        observation_count = db.query(VideoObservation).filter_by(
            session_id=session_id
        ).count()

        print(f"Total observations: {observation_count}")
        print(f"Total visual anomaly alerts: {alert_count}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(
        description="Run the OpenCV marker/anomaly detector and store observations."
    )
    parser.add_argument("--session-id", type=int, required=True)
    parser.add_argument("--video", default="data/videos/sample2.mp4")
    parser.add_argument("--interval", type=int, default=2)
    args = parser.parse_args()

    persist_results(
        session_id=args.session_id,
        results=analyze_video(args.video, interval=args.interval),
    )
