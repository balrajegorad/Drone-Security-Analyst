"""Retrieval tools the agent can call. Every tool returns plain dicts/lists so the
answer renderer (and the tests) never touch ORM objects."""

import re
from datetime import date, datetime, timezone

from app.services.property_time import PROPERTY_TZ, local_time

from app.database.models import (
    DroneTelemetry,
    Entity,
    SecurityAlert,
    VideoFrame,
)
from app.services.search_service import (
    entity_clause,
    search_events,
    search_frames,
    window_clause,
)
from app.services.summary_service import get_session_overview


def session_day(db, session_id) -> date:
    """The calendar day the session's footage covers (for 'at 12:00')."""
    first = (
        db.query(VideoFrame.timestamp)
        .filter(VideoFrame.session_id == session_id)
        .order_by(VideoFrame.timestamp)
        .first()
    )
    return local_time(first[0]).date() if first else datetime.now(PROPERTY_TZ).date()


def entity_vocab(db, session_id) -> list[dict]:
    """What the planner may refer to: this session's tracked entities."""
    rows = db.query(Entity).filter(Entity.session_id == session_id).all()
    out = []
    for e in rows:
        attrs = e.attributes or {}
        out.append({
            "label": e.label, "category": e.category,
            "color": attrs.get("color", ""), "make": attrs.get("make", ""),
            "model": attrs.get("model", ""), "subtype": attrs.get("subtype", ""),
        })
    return out


def retrieve_overview(db, session_id) -> dict:
    return get_session_overview(db, session_id)


def retrieve_alerts(db, session_id, severity=None, alert_type=None,
                    windows=None, object_query=None) -> list[dict]:
    query = (
        db.query(SecurityAlert)
        .outerjoin(Entity, SecurityAlert.entity_id == Entity.id)
        .filter(SecurityAlert.session_id == session_id)
    )
    if severity:
        query = query.filter(SecurityAlert.severity == severity)
    if alert_type:
        query = query.filter(SecurityAlert.alert_type == alert_type)
    clause = window_clause(SecurityAlert.occurred_at, windows)
    if clause is not None:
        query = query.filter(clause)
    if object_query:
        ent = entity_clause(object_query)
        if ent is not None:
            query = query.filter(ent)

    return [
        {
            "id": a.id, "entity_id": a.entity_id, "alert_type": a.alert_type, "severity": a.severity,
            "message": a.message, "occurred_at": a.occurred_at,
            "location": a.location_name, "acknowledged": a.acknowledged,
        }
        for a in query.order_by(SecurityAlert.occurred_at, SecurityAlert.id).all()
    ]


def retrieve_events(db, session_id, object_query=None, windows=None,
                    limit=50) -> list[dict]:
    rows = search_events(db, session_id=session_id, object_query=object_query,
                         windows=windows, limit=limit)
    return [
        {"occurred_at": r.occurred_at, "location": r.location_name,
         "category": r.category, "message": r.message}
        for r in rows
    ]


def retrieve_entities(db, session_id, object_query=None) -> list[dict]:
    query = db.query(Entity).filter(Entity.session_id == session_id)
    if object_query:
        clause = entity_clause(object_query)
        if clause is not None:
            query = query.filter(clause)
    return [
        {
            "label": e.label, "category": e.category,
            "visit_count": e.visit_count, "locations": e.locations or [],
            "first_seen": e.first_seen, "last_seen": e.last_seen,
            "visits": (e.attributes or {}).get("visits", []),
        }
        for e in query.order_by(Entity.first_seen).all()
    ]


def retrieve_telemetry(db, session_id, windows=None, limit=40) -> list[dict]:
    query = db.query(DroneTelemetry).filter(DroneTelemetry.session_id == session_id)
    clause = window_clause(DroneTelemetry.recorded_at, windows)
    if clause is not None:
        query = query.filter(clause)
    rows = query.order_by(DroneTelemetry.recorded_at).limit(limit).all()
    return [
        {"recorded_at": r.recorded_at, "location": r.location_name,
         "altitude": r.altitude, "battery_percent": r.battery_percent,
         "latitude": r.latitude, "longitude": r.longitude}
        for r in rows
    ]


def retrieve_frames(db, session_id, question, limit=5, windows=None) -> list[dict]:
    frames = search_frames(db=db, query=question, limit=limit * 4 if windows else limit,
                           session_id=session_id)
    if windows:
        frames = [f for f in frames
                  if any(s <= f.timestamp <= e for s, e in windows)][:limit]
    return [
        {
            "frame_id": f.id, "frame_number": f.frame_number,
            "timestamp": f.timestamp, "description": f.description,
            "objects": [o.object_type for o in f.objects],
        }
        for f in frames
    ]
