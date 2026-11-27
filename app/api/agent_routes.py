from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.graph import agent_graph
from app.database.connection import SessionLocal
from app.database.models import ChatMessage, VideoSession

router = APIRouter(
    prefix="/api/agent",
    tags=["Drone Security Agent"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class AgentQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    session_id: int
    # Same id = same conversation = follow-up questions keep their context.
    conversation_id: str = Field(default="default", max_length=64)


def _require_session(db, session_id):
    if not db.get(VideoSession, session_id):
        raise HTTPException(status_code=404, detail="Drone session not found")


@router.post("/ask")
def ask_agent(request: AgentQuestion, db: Session = Depends(get_db)):

    _require_session(db, request.session_id)

    try:
        result = agent_graph.invoke({
            "question": request.question,
            "session_id": request.session_id,
            "conversation_id": request.conversation_id,
            "db": db,
        })
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"Agent execution failed: {error}"
        )

    plan = result["plan"]

    return {
        "session_id": request.session_id,
        "conversation_id": request.conversation_id,
        "question": request.question,
        "intent": plan.intent,
        "object": plan.object_query,
        "followup": plan.followup,
        "used_llm": result.get("used_llm", False),
        "answer": result["answer"],
    }


@router.get("/history")
def get_history(
    session_id: int,
    conversation_id: str = "default",
    limit: int = 50,
    db: Session = Depends(get_db)
):

    _require_session(db, session_id)

    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id,
                ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
        .all()
    )

    return [
        {"role": r.role, "content": r.content, "created_at": r.created_at}
        for r in reversed(rows)
    ]
