
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.database.models import SecurityAlert


router = APIRouter(
    prefix="/api/alerts",
    tags=["Security Alerts"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Get all alerts, optionally filtered by session
@router.get("/")
def get_alerts(
    session_id: int = None,
    severity: str = None,
    acknowledged: bool = None,
    db: Session = Depends(get_db)
):

    query = db.query(SecurityAlert)

    if session_id is not None:
        query = query.filter(
            SecurityAlert.session_id == session_id
        )

    if severity:
        query = query.filter(
            SecurityAlert.severity == severity
        )

    if acknowledged is not None:
        query = query.filter(
            SecurityAlert.acknowledged == acknowledged
        )

    alerts = query.order_by(
        SecurityAlert.created_at.desc()
    ).all()

    return [
        {
            "id": alert.id,
            "session_id": alert.session_id,
            "frame_id": alert.frame_id,
            "observation_id": alert.observation_id,
            "alert_type": alert.alert_type,
            "severity": alert.severity,
            "message": alert.message,
            "timestamp_seconds": alert.timestamp_seconds,
            "occurred_at": alert.occurred_at,
            "location": alert.location_name,
            "entity_id": alert.entity_id,
            "details": alert.details,
            "created_at": alert.created_at,
            "acknowledged": alert.acknowledged
        }
        for alert in alerts
    ]


# Get a particular alert
@router.get("/{alert_id}")
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db)
):

    alert = db.query(SecurityAlert).filter(
        SecurityAlert.id == alert_id
    ).first()

    if not alert:
        raise HTTPException(
            status_code=404,
            detail="Alert not found"
        )

    return {
        "id": alert.id,
        "session_id": alert.session_id,
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "message": alert.message,
        "timestamp_seconds": alert.timestamp_seconds,
        "occurred_at": alert.occurred_at,
        "location": alert.location_name,
        "entity_id": alert.entity_id,
        "details": alert.details,
        "observation_id": alert.observation_id,
        "acknowledged": alert.acknowledged
    }


# Acknowledge an alert
@router.patch("/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db)
):

    alert = db.query(SecurityAlert).filter(
        SecurityAlert.id == alert_id
    ).first()

    if not alert:
        raise HTTPException(
            status_code=404,
            detail="Alert not found"
        )

    alert.acknowledged = True

    db.commit()
    db.refresh(alert)

    return {
        "message": "Alert acknowledged successfully",
        "alert_id": alert.id,
        "acknowledged": alert.acknowledged
    }
