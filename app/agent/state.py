from typing import Any, TypedDict


class AgentState(TypedDict, total=False):

    # input
    question: str
    session_id: int
    conversation_id: str
    db: Any
    llm: Any               # optional callable(prompt) -> str; None disables the LLM

    # context management
    history: list          # last few chat messages of this conversation
    last_meta: dict        # what the previous turn was about (for follow-ups)

    # reasoning
    plan: Any              # app.agent.planner.Plan
    data: dict             # retrieved facts
    draft: str             # deterministic, grounded answer

    # output
    answer: str
    used_llm: bool
