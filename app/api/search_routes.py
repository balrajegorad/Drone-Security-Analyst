
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.database.connection import SessionLocal
from app.services.search_service import (
    search_events,
    search_frames,
    search_objects
)


router = APIRouter(
    prefix="/api/search",
    tags=["Search"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Semantic search across indexed video frames
@router.get("/frames")
def semantic_frame_search(
    query: str = Query(..., min_length=2),
    session_id: int = None,
    limit: int = Query(default=5, ge=1, le=50),
    db: Session = Depends(get_db)
):

    frames = search_frames(
        db=db,
        query=query,
        limit=limit,
        session_id=session_id
    )

    return [
        {
            "frame_id": frame.id,
            "session_id": frame.session_id,
            "frame_number": frame.frame_number,
            "timestamp": frame.timestamp,
            "description": frame.description,
            "image_path": frame.image_path,
            "detected_objects": [
                {
                    "object_type": obj.object_type,
                    "attributes": obj.attributes
                }
                for obj in frame.objects
            ]
        }
        for frame in frames
    ]


# Search objects by type
@router.get("/objects")
def object_search(
    object_type: str = Query(..., min_length=2),
    session_id: int = None,
    db: Session = Depends(get_db)
):

    objects = search_objects(
        db=db,
        object_type=object_type,
        session_id=session_id
    )

    return [
        {
            "object_id": obj.id,
            "object_type": obj.object_type,
            "confidence": obj.confidence,
            "attributes": obj.attributes,
            "frame_id": obj.frame_id,
            "frame_number": obj.frame.frame_number,
            "session_id": obj.frame.session_id,
            "timestamp": obj.frame.timestamp
        }
        for obj in objects
    ]


# Hybrid event search: object text and/or time window
@router.get("/events")
def event_search(
    object_query: str = Query(None, description="e.g. truck, person, Ford"),
    start: datetime = Query(None, description="ISO time, inclusive"),
    end: datetime = Query(None, description="ISO time, inclusive"),
    session_id: int = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):

    events = search_events(
        db=db,
        session_id=session_id,
        object_query=object_query,
        start=start,
        end=end,
        limit=limit
    )

    return [
        {
            "id": event.id,
            "session_id": event.session_id,
            "occurred_at": event.occurred_at,
            "location": event.location_name,
            "category": event.category,
            "message": event.message,
            "frame_id": event.frame_id
        }
        for event in events
    ]
