
"""LangGraph agent for the drone security analyst.

    load_memory -> plan -> retrieve -> draft -> polish -> save_memory

* load_memory: Recent chat turns and conversation context.
* plan: Deterministic question understanding and follow-up resolution.
* retrieve: Alerts, events, entities, telemetry and frames.
* draft: Grounded answer built without an LLM.
* polish: Deterministic factual answer delivery.
* save_memory: Persist conversation and resolved plan.

Security answers are returned without generative rewriting.
"""

import re
import logging

from ollama import Client
from langgraph.graph import END, START, StateGraph

from app.agent import tools
from app.agent.answers import render_answer
from app.agent.planner import plan_question
from app.agent.state import AgentState

from app.config import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_TIMEOUT,
    OLLAMA_TEMPERATURE,
    OLLAMA_NUM_CTX,
    OLLAMA_KEEP_ALIVE,
    AGENT_USE_LLM
)

from app.database.models import ChatMessage
from app.services.summary_service import build_scene_context


logger = logging.getLogger(__name__)

HISTORY_TURNS = 6


# ---------------------------------------------------------
# Ollama LLM
# ---------------------------------------------------------

_client = None


def get_client():
    global _client

    if _client is None:
        _client = Client(
            host=OLLAMA_BASE_URL,
            timeout=OLLAMA_TIMEOUT
        )

    return _client


def ollama_llm(prompt: str) -> str:

    response = get_client().chat(
        model=OLLAMA_MODEL,

        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional drone security analyst. "
                    "Answer using only the provided facts. "
                    "Never invent objects, events, timestamps, "
                    "locations or security incidents."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],

        options={
            "temperature": OLLAMA_TEMPERATURE,
            "num_ctx": OLLAMA_NUM_CTX,
            "num_predict": 768
        },

        keep_alive=OLLAMA_KEEP_ALIVE,
        stream=False
    )

    return (response.message.content or "").strip()


def default_llm():
    """Enable Ollama when AGENT_USE_LLM is true."""

    if not AGENT_USE_LLM:
        return None

    return ollama_llm


# ---------------------------------------------------------
# Answer Validation
# ---------------------------------------------------------

_UNSET = object()

_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\b")


def required_times(draft: str) -> set[str]:
    """Extract timestamps that the rewritten answer must preserve."""

    data_lines = [
        line for line in draft.splitlines()
        if line.lstrip().startswith("-")
        or " appeared " in line
    ]

    source = "\n".join(data_lines) if data_lines else draft

    return set(_TIME_RE.findall(source))


def is_faithful(draft: str, rewritten: str) -> bool:
    """Only allow whitespace changes; semantic equivalence is not provable."""
    return bool(rewritten and draft.split() == rewritten.split())


# ---------------------------------------------------------
# Node 1: Load Conversation Memory
# ---------------------------------------------------------

def load_memory(state: AgentState):

    db = state["db"]

    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id == state["session_id"],
            ChatMessage.conversation_id
            == state.get("conversation_id", "default")
        )
        .order_by(ChatMessage.id.desc())
        .limit(HISTORY_TURNS)
        .all()
    )

    rows.reverse()

    history = [
        {
            "role": row.role,
            "content": row.content
        }
        for row in rows
    ]

    last_meta = next(
        (
            row.meta
            for row in reversed(rows)
            if row.role == "assistant" and row.meta
        ),
        None
    )

    return {
        "history": history,
        "last_meta": last_meta
    }


# ---------------------------------------------------------
# Node 2: Question Planning
# ---------------------------------------------------------

def plan_node(state: AgentState):

    db, sid = state["db"], state["session_id"]

    plan = plan_question(
        state["question"],
        session_day=tools.session_day(db, sid),
        entity_vocab=tools.entity_vocab(db, sid),
        last_meta=state.get("last_meta")
    )

    return {"plan": plan}


# ---------------------------------------------------------
# Node 3: Retrieve Database Information
# ---------------------------------------------------------

def retrieve(state: AgentState):

    db = state["db"]
    sid = state["session_id"]
    plan = state["plan"]

    data = {}

    if plan.intent == "summary":

        data["overview"] = tools.retrieve_overview(
            db, sid
        )

    elif plan.intent == "alerts":

        data["alerts"] = tools.retrieve_alerts(
            db,
            sid,
            severity=plan.severity,
            alert_type=plan.alert_type,
            windows=plan.windows,
            object_query=plan.object_query
        )

    elif plan.intent in ("visits", "entities"):

        data["entities"] = tools.retrieve_entities(
            db,
            sid,
            plan.object_query
        )

    elif plan.intent == "events":

        data["events"] = tools.retrieve_events(
            db,
            sid,
            plan.object_query,
            plan.windows
        )

    elif plan.intent == "telemetry":

        data["telemetry"] = tools.retrieve_telemetry(
            db,
            sid,
            plan.windows
        )

    else:

        data["frames"] = tools.retrieve_frames(
            db,
            sid,
            state["question"],
            windows=plan.windows
        )

    return {"data": data}


# ---------------------------------------------------------
# Node 4: Generate Grounded Draft
# ---------------------------------------------------------

def draft(state: AgentState):

    return {
        "draft": render_answer(
            state["plan"],
            state["data"]
        )
    }


# ---------------------------------------------------------
# Node 5: Ollama Answer Refinement
# ---------------------------------------------------------

def polish(state: AgentState):

    # Security answers are authoritative database renderings. Do not send them
    # through a generative rewrite that can change identities or event counts.
    return {"answer": state["draft"], "used_llm": False}


# ---------------------------------------------------------
# Node 6: Save Conversation Memory
# ---------------------------------------------------------

def save_memory(state: AgentState):

    db = state["db"]
    sid = state["session_id"]

    conversation_id = state.get(
        "conversation_id",
        "default"
    )

    meta = state["plan"].to_meta()

    db.add(
        ChatMessage(
            session_id=sid,
            conversation_id=conversation_id,
            role="user",
            content=state["question"],
            meta=meta
        )
    )

    db.add(
        ChatMessage(
            session_id=sid,
            conversation_id=conversation_id,
            role="assistant",
            content=state["answer"],
            meta=meta
        )
    )

    db.commit()

    return {}


# ---------------------------------------------------------
# Build LangGraph Workflow
# ---------------------------------------------------------

def build_graph():

    graph = StateGraph(AgentState)

    graph.add_node("load_memory", load_memory)
    graph.add_node("plan", plan_node)
    graph.add_node("retrieve", retrieve)
    graph.add_node("draft", draft)
    graph.add_node("polish", polish)
    graph.add_node("save_memory", save_memory)

    graph.add_edge(START, "load_memory")
    graph.add_edge("load_memory", "plan")
    graph.add_edge("plan", "retrieve")
    graph.add_edge("retrieve", "draft")
    graph.add_edge("draft", "polish")
    graph.add_edge("polish", "save_memory")
    graph.add_edge("save_memory", END)

    return graph.compile()


agent_graph = build_graph()
