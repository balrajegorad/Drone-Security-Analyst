import re
from datetime import datetime
from typing import Optional

from sqlalchemy import String, and_, cast, or_

from app.database.models import (
    DetectedObject,
    Entity,
    EventLog,
    VideoFrame,
)
from app.services.embeddings import embed_text


def search_frames(db, query, limit=5, session_id=None):

    query_embedding = embed_text(query)

    db_query = db.query(VideoFrame).filter(
        VideoFrame.embedding.is_not(None)
    )

    if session_id is not None:
        db_query = db_query.filter(
            VideoFrame.session_id == session_id
        )

    return (
        db_query
        .order_by(VideoFrame.embedding.cosine_distance(query_embedding))
        .limit(limit)
        .all()
    )


def search_objects(db, object_type, session_id=None):
    """Partial, case-insensitive match on the object label OR its attributes,
    so "truck" finds "pickup truck" and "ford" finds a Ford F150."""

    pattern = f"%{object_type}%"

    db_query = (
        db.query(DetectedObject)
        .join(VideoFrame)
        .filter(or_(
            DetectedObject.object_type.ilike(pattern),
            cast(DetectedObject.attributes, String).ilike(pattern),
        ))
    )

    if session_id is not None:
        db_query = db_query.filter(VideoFrame.session_id == session_id)

    return db_query.order_by(VideoFrame.timestamp).all()


def entity_clause(object_query: str, include_message: bool = False):
    """SQL filter: every word of the query must match the tracked entity
    (label, category or attributes such as colour/type/make/model).

    "blue truck" therefore matches an entity whose colour is blue and whose type is
    truck even though those live in different fields.
    """

    clauses = []
    for token in re.findall(r"[a-z0-9]+", object_query.lower()):
        pattern = f"%{token}%"
        options = [
            Entity.label.ilike(pattern),
            Entity.category.ilike(pattern),
            cast(Entity.attributes, String).ilike(pattern),
        ]
        if include_message:
            options.append(EventLog.message.ilike(pattern))
        clauses.append(or_(*options))
    return and_(*clauses) if clauses else None


def window_clause(column, windows):
    """OR of BETWEEN clauses for [(start, end), ...]; None when no windows."""

    if not windows:
        return None
    return or_(*[column.between(start, end) for start, end in windows])


def search_events(
    db,
    session_id: Optional[int] = None,
    object_query: Optional[str] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = 100,
    windows=None,
):
    """Hybrid query over the event log: by object and/or time.

    e.g. "show all truck events between 00:00 and 12:00".
    """

    query = db.query(EventLog).outerjoin(Entity, EventLog.entity_id == Entity.id)

    if session_id is not None:
        query = query.filter(EventLog.session_id == session_id)

    if object_query:
        clause = entity_clause(object_query, include_message=True)
        if clause is not None:
            query = query.filter(clause)

    if start is not None:
        query = query.filter(EventLog.occurred_at >= start)

    if end is not None:
        query = query.filter(EventLog.occurred_at <= end)

    clause = window_clause(EventLog.occurred_at, windows)
    if clause is not None:
        query = query.filter(clause)

    return query.order_by(EventLog.occurred_at).limit(limit).all()
