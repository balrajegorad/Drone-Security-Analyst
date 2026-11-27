
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.database.connection import SessionLocal
from app.database.models import (
    Entity,
    EventLog,
    VideoSession,
    VideoFrame,
    VideoObservation
)


router = APIRouter(
    prefix="/api/sessions",
    tags=["Drone Sessions"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# List all drone sessions
@router.get("/")
def get_sessions(db: Session = Depends(get_db)):

    sessions = db.query(VideoSession).order_by(
        VideoSession.started_at.desc()
    ).all()

    return [
        {
            "id": session.id,
            "drone_id": session.drone_id,
            "property_name": session.property_name,
            "started_at": session.started_at,
            "ended_at": session.ended_at,
            "total_frames": len(session.frames),
            "total_observations": len(session.observations)
        }
        for session in sessions
    ]


# Get a particular session
@router.get("/{session_id}")
def get_session(
    session_id: int,
    db: Session = Depends(get_db)
):

    session = db.query(VideoSession).filter(
        VideoSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    return {
        "id": session.id,
        "drone_id": session.drone_id,
        "property_name": session.property_name,
        "started_at": session.started_at,
        "ended_at": session.ended_at,
        "total_frames": len(session.frames),
        "total_observations": len(session.observations)
    }


# Get indexed frames with detected objects
@router.get("/{session_id}/frames")
def get_session_frames(
    session_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db)
):

    session = db.query(VideoSession.id).filter(
        VideoSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    frames = (
        db.query(VideoFrame)
        .options(
            selectinload(VideoFrame.objects),
            selectinload(VideoFrame.telemetry)
        )
        .filter(VideoFrame.session_id == session_id)
        .order_by(VideoFrame.frame_number)
        .offset(offset)
        .limit(limit)
        .all()
    )

    return [
        {
            "id": frame.id,
            "frame_number": frame.frame_number,
            "timestamp": frame.timestamp,
            "image_path": frame.image_path,
            "description": frame.description,
            "telemetry": (
                {
                    "latitude": frame.telemetry.latitude,
                    "longitude": frame.telemetry.longitude,
                    "altitude": frame.telemetry.altitude,
                    "location_name": frame.telemetry.location_name
                }
                if frame.telemetry else None
            ),
            "detected_objects": [
                {
                    "id": obj.id,
                    "object_type": obj.object_type,
                    "confidence": obj.confidence,
                    "attributes": obj.attributes
                }
                for obj in frame.objects
            ]
        }
        for frame in frames
    ]


# Get OpenCV observations
@router.get("/{session_id}/observations")
def get_session_observations(
    session_id: int,
    observation_type: str = None,
    db: Session = Depends(get_db)
):

    session = db.query(VideoSession.id).filter(
        VideoSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    query = db.query(VideoObservation).filter(
        VideoObservation.session_id == session_id
    )

    if observation_type:
        query = query.filter(
            VideoObservation.observation_type == observation_type
        )

    observations = query.order_by(
        VideoObservation.sample_number,
        VideoObservation.observation_type
    ).all()

    return [
        {
            "id": observation.id,
            "sample_number": observation.sample_number,
            "timestamp_seconds": observation.timestamp_seconds,
            "observation_type": observation.observation_type,
            "attributes": observation.attributes
        }
        for observation in observations
    ]


# Human-readable event log
@router.get("/{session_id}/logs")
def get_session_logs(
    session_id: int,
    db: Session = Depends(get_db)
):

    if not db.query(VideoSession.id).filter(
        VideoSession.id == session_id
    ).first():
        raise HTTPException(status_code=404, detail="Session not found")

    logs = (
        db.query(EventLog)
        .filter(EventLog.session_id == session_id)
        .order_by(EventLog.occurred_at)
        .all()
    )

    return [
        {
            "id": log.id,
            "occurred_at": log.occurred_at,
            "location": log.location_name,
            "category": log.category,
            "message": log.message,
            "frame_id": log.frame_id,
            "entity_id": log.entity_id
        }
        for log in logs
    ]


# Tracked identities (this truck, that person) with visit counts
@router.get("/{session_id}/entities")
def get_session_entities(
    session_id: int,
    category: str = None,
    db: Session = Depends(get_db)
):

    if not db.query(VideoSession.id).filter(
        VideoSession.id == session_id
    ).first():
        raise HTTPException(status_code=404, detail="Session not found")

    query = db.query(Entity).filter(Entity.session_id == session_id)

    if category:
        query = query.filter(Entity.category == category)

    return [
        {
            "id": entity.id,
            "uid": entity.uid,
            "category": entity.category,
            "label": entity.label,
            "visit_count": entity.visit_count,
            "first_seen": entity.first_seen,
            "last_seen": entity.last_seen,
            "locations": entity.locations,
            "attributes": entity.attributes
        }
        for entity in query.order_by(Entity.first_seen).all()
    ]


# One-sentence summary of the whole session (bonus feature)
@router.get("/{session_id}/summary")
def get_session_summary(
    session_id: int,
    db: Session = Depends(get_db)
):

    from app.services.summary_service import (
        get_session_overview,
        refresh_session_summary
    )

    session = db.get(VideoSession, session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    summary = session.summary or refresh_session_summary(db, session_id)

    overview = get_session_overview(db, session_id)

    return {
        "session_id": session_id,
        "summary": summary,
        "frames": overview["frame_count"],
        "events": overview["event_count"],
        "alerts": len(overview["alerts"]),
        "entities": len(overview["entities"])
    }
