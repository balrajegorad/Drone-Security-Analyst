from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.services.pipeline_service import run_scenario
from app.services.scenario_simulator import get_scenario

router = APIRouter(
    prefix="/api/scenarios",
    tags=["Simulated Scenarios"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ScenarioRequest(BaseModel):
    name: str = "property_day"


@router.post("/run")
def run_simulated_scenario(
    request: Optional[ScenarioRequest] = None,
    db: Session = Depends(get_db)
):
    """Replay a scripted day (text frames + telemetry) through the full pipeline."""

    name = request.name if request else "property_day"

    try:
        frames = get_scenario(name)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

    return run_scenario(db, frames)
