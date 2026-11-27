"""Session overview + one-sentence video summary.

This is the agent's *rolling scene context*: instead of stuffing thousands of frame
rows into a prompt, we keep a compact, structured digest (entities with visit
counts, alerts by severity, time span). It grows with the number of distinct things
seen, not with the number of frames - which is what lets the agent reason over a
whole day (or week) of footage.
"""

from __future__ import annotations

from collections import Counter

from app.services.property_time import PROPERTY_TZ, local_time

from app.database.models import (
    Entity,
    EventLog,
    SecurityAlert,
    VideoFrame,
    VideoSession,
)

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def get_session_overview(db, session_id: int) -> dict:
    """Plain-dict digest of everything known about a session."""

    session = db.get(VideoSession, session_id)

    frames = (
        db.query(VideoFrame.timestamp)
        .filter(VideoFrame.session_id == session_id)
        .order_by(VideoFrame.timestamp)
        .all()
    )
    alerts = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.session_id == session_id)
        .order_by(SecurityAlert.occurred_at, SecurityAlert.id)
        .all()
    )
    entities = (
        db.query(Entity)
        .filter(Entity.session_id == session_id)
        .order_by(Entity.first_seen)
        .all()
    )
    event_count = db.query(EventLog).filter(EventLog.session_id == session_id).count()

    return {
        "session_id": session_id,
        "drone_id": session.drone_id if session else None,
        "property_name": session.property_name if session else None,
        "frame_count": len(frames),
        "start": frames[0][0] if frames else None,
        "end": frames[-1][0] if frames else None,
        "event_count": event_count,
        "alerts": [
            {
                "id": a.id, "entity_id": a.entity_id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "message": a.message,
                "occurred_at": a.occurred_at,
                "location": a.location_name,
            }
            for a in alerts
        ],
        "entities": [
            {
                "label": e.label,
                "category": e.category,
                "visit_count": e.visit_count,
                "locations": e.locations or [],
            }
            for e in entities
        ],
    }


def severity_breakdown(alerts: list[dict]) -> str:
    counts = Counter(str(a["severity"]).lower() for a in alerts)
    return ", ".join(
        f"{counts[s]} {s}" for s in ("critical", "high", "medium", "low") if counts[s]
    )


def _clock(ts) -> str:
    return local_time(ts).strftime("%H:%M") if ts else "?"


def build_summary_sentence(overview: dict) -> str:
    """One sentence summarising the whole video / session."""

    if not overview["frame_count"]:
        return "No frames have been analysed for this session yet."

    span = f"{_clock(overview['start'])}-{_clock(overview['end'])}"
    base = (
        f"Between {span} the drone analysed {overview['frame_count']} frames, "
        f"logged {overview['event_count']} events and tracked "
        f"{len(overview['entities'])} distinct people/vehicles"
    )

    alerts = overview["alerts"]
    if not alerts:
        return base + ", with no security alerts raised."

    top = sorted(
        alerts,
        key=lambda a: (SEVERITY_ORDER.get(str(a["severity"]).lower(), 9),
                       a["occurred_at"] or 0),
    )[0]
    return (
        f"{base}; it raised {len(alerts)} alerts ({severity_breakdown(alerts)}), "
        f"most serious: {top['message'].rstrip('.')}."
    )


def build_scene_context(overview: dict) -> str:
    """Compact multi-line context block for LLM prompts."""

    lines = [
        f"Session {overview['session_id']} at {overview['property_name']} "
        f"(drone {overview['drone_id']}).",
        build_summary_sentence(overview),
    ]
    if overview["entities"]:
        lines.append("Tracked entities:")
        for e in overview["entities"]:
            lines.append(
                f"- {e['label']} ({e['category']}): {e['visit_count']} visit(s) "
                f"at {', '.join(e['locations']) or 'unknown'}"
            )
    return "\n".join(lines)


def refresh_session_summary(db, session_id: int) -> str:
    """Compute and store the one-sentence summary on the session row."""

    summary = build_summary_sentence(get_session_overview(db, session_id))
    session = db.get(VideoSession, session_id)
    if session is not None:
        session.summary = summary
        db.commit()
    return summary
