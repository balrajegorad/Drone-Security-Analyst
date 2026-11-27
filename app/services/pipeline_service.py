"""Glue between the pure engine and the database.

`SessionPipeline.ingest(frame_event)` is the single ingestion path used by BOTH the
simulated scenario and real-video analysis:

    FrameEvent -> SecurityEngine (entity memory + rules)
               -> telemetry row, indexed frame (+embedding), objects linked to entities,
                  entity upsert, event-log rows, alert rows
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.database.models import (
    DroneTelemetry,
    Entity,
    EventLog,
    SecurityAlert,
    VideoSession,
    VideoObservation,
)
from app.schemas.event import FrameEvent, FrameResult
from app.services.alert_service import RuleConfig, SecurityEngine
from app.services.indexing_service import index_frame
from app.services.summary_service import refresh_session_summary


class SessionPipeline:

    def __init__(
        self,
        db,
        session: VideoSession,
        engine: Optional[SecurityEngine] = None,
        config: Optional[RuleConfig] = None,
    ):
        self.db = db
        self.session = session
        self.engine = engine or SecurityEngine(config)
        self._entity_ids: dict[str, int] = {}   # tracker uid -> DB id
        self._t0: Optional[datetime] = None     # first frame time, for offsets

    # ------------------------------------------------------------------ public

    def ingest(self, frame: FrameEvent) -> FrameResult:

        if self._t0 is None:
            self._t0 = frame.timestamp

        # 1. Reason about the frame (pure, no DB).
        result = self.engine.process_frame(frame)

        # 2. Persist everything.
        t = frame.telemetry
        telemetry = DroneTelemetry(
            session_id=self.session.id,
            recorded_at=t.timestamp,
            latitude=t.latitude,
            longitude=t.longitude,
            altitude=t.altitude,
            location_name=t.location_name,
            battery_percent=t.battery_percent,
        )
        self.db.add(telemetry)
        self.db.flush()

        # Entities must exist before objects/alerts can reference them.
        entity_db_ids = [
            self._sync_entity(uid) if uid else None
            for uid in result.entity_uids
        ]

        frame_id = index_frame(
            db=self.db,
            session_id=self.session.id,
            telemetry_id=telemetry.id,
            frame_data={
                "frame_number": frame.frame_number,
                "description": frame.description,
                "objects": [
                    {"object_type": o.object_type,
                     "attributes": o.attributes,
                     "confidence": o.confidence}
                    for o in frame.objects
                ],
            },
            timestamp=frame.timestamp,
            image_path=frame.image_path,
            entity_ids=entity_db_ids,
        )

        offset = frame.flags.get("elapsed_seconds", (frame.timestamp - self._t0).total_seconds())
        self.db.add(VideoObservation(
            session_id=self.session.id, sample_number=frame.frame_number,
            timestamp_seconds=offset, observation_type="frame_analysis",
            attributes={"description": frame.description,
                        "activities": frame.flags.get("activities", []),
                        "security_observation": frame.flags.get("security_observation", ""),
                        "objects": [{"object_type": o.object_type, "attributes": o.attributes} for o in frame.objects],
                        "capture_timestamp": frame.flags.get("capture_timestamp", frame.timestamp.isoformat() if frame.flags.get("source") == "scripted_simulation" else None),
                        "timestamp_source": frame.flags.get("timestamp_source", "scripted_simulation" if frame.flags.get("source") == "scripted_simulation" else "unknown"),
                        "lighting": frame.flags.get("lighting", "uncertain"),
                        "detector_evidence": frame.flags.get("detector_evidence"),
                        "analysis_mode": frame.flags.get("analysis_mode"),
                        "inference_reason": frame.flags.get("inference_reason"),
                        "source": frame.flags.get("source", "uploaded_video" if frame.flags.get("simulated_telemetry") else "unspecified"),
                        "simulated_telemetry": bool(frame.flags.get("simulated_telemetry") or frame.flags.get("source") == "scripted_simulation")},
        ))
        if "visual_anomaly" in frame.flags:
            self.db.add(VideoObservation(session_id=self.session.id,
                sample_number=frame.frame_number, timestamp_seconds=offset,
                observation_type="anomaly_check", attributes={"detected": frame.flags["visual_anomaly"]}))

        for log in result.logs:
            self.db.add(EventLog(
                session_id=self.session.id,
                frame_id=frame_id,
                entity_id=self._entity_ids.get(log.entity_uid),
                occurred_at=log.timestamp,
                location_name=log.location,
                category=log.category,
                message=log.message,
            ))

        for alert in result.alerts:
            self.db.add(SecurityAlert(
                session_id=self.session.id,
                frame_id=frame_id,
                entity_id=self._entity_ids.get(alert.entity_uid),
                alert_type=alert.alert_type,
                severity=alert.severity,
                message=alert.message,
                timestamp_seconds=(alert.timestamp - self._t0).total_seconds(),
                occurred_at=alert.timestamp,
                location_name=alert.location,
                details=alert.details,
            ))

        self.db.commit()
        return result

    # ----------------------------------------------------------------- private

    def _sync_entity(self, uid: str) -> int:
        """Create or update the DB row for a tracked entity; return its id."""

        tracked = self.engine.tracker.entities[uid]
        attributes = {
            "presence_episodes": tracked.presence_episodes,
            "subtype": tracked.subtype,
            "color": tracked.color,
            "make": tracked.make,
            "model": tracked.model,
            "detail": tracked.detail,
            "visits": [
                {"at": v["at"].isoformat(), "location": v["location"]}
                for v in tracked.visits
            ],
        }

        row = None
        if uid in self._entity_ids:
            row = self.db.get(Entity, self._entity_ids[uid])

        if row is None:
            row = Entity(session_id=self.session.id, uid=uid,
                         category=tracked.category, label=tracked.label,
                         first_seen=tracked.first_seen)
            self.db.add(row)

        row.label = tracked.label
        row.attributes = attributes
        row.last_seen = tracked.last_seen
        row.visit_count = tracked.visit_count
        row.locations = list(tracked.locations)

        self.db.flush()
        self._entity_ids[uid] = row.id
        return row.id


def create_session(db, started_at: Optional[datetime] = None,
                   drone_id: str = "DRONE-001",
                   property_name: str = "FlytBase Demo Property") -> VideoSession:
    session = VideoSession(
        drone_id=drone_id,
        property_name=property_name,
        started_at=started_at,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def run_scenario(db, frames: list[FrameEvent],
                 config: Optional[RuleConfig] = None) -> dict:
    """Ingest a simulated scenario as a fresh session."""

    session = create_session(db, started_at=frames[0].timestamp if frames else None)
    pipeline = SessionPipeline(db, session, config=config)

    for frame in frames:
        pipeline.ingest(frame)

    session.ended_at = frames[-1].timestamp if frames else None
    db.commit()

    summary = refresh_session_summary(db, session.id)

    return {
        "summary": summary,
        "session_id": session.id,
        "frames": len(frames),
        "entities": len(pipeline.engine.tracker.entities),
        "logs": [l.message for l in pipeline.engine.logs],
        "alerts": [
            {"severity": a.severity, "type": a.alert_type, "message": a.message}
            for a in pipeline.engine.alerts
        ],
    }
