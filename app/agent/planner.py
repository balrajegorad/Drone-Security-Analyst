"""Question understanding for the analyst agent - pure Python, no DB, no LLM.

Turns a free-text question into a structured Plan:
    intent        what to look up (summary / alerts / visits / events / ...)
    object_query  which thing the user means ("truck", "Ford", "person")
    windows       time windows the user mentioned ("between 00:00 and 06:00")
    severity / alert_type filters

It also resolves FOLLOW-UPS using what the previous turn was about, so
"how many times did the truck come in?" -> "and what about the van?" works.

Deterministic routing keeps the agent fast, free, testable and available when the
LLM quota is exhausted; the LLM is only used afterwards to phrase the answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from app.services.property_time import PROPERTY_TZ
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

INTENTS = ("summary", "alerts", "visits", "telemetry", "entities", "events", "frames")

CATEGORY_WORDS = {
    "vehicle": "vehicle", "vehicles": "vehicle",
    "person": "person", "people": "person", "someone": "person", "anyone": "person",
    "visitor": "person", "visitors": "person", "intruder": "person",
    "intruders": "person", "man": "person", "woman": "person", "pedestrian": "person",
}
SUBTYPE_WORDS = {
    "truck": "truck", "trucks": "truck", "pickup": "truck", "pickups": "truck",
    "car": "car", "cars": "car", "sedan": "car",
    "van": "van", "vans": "van", "suv": "suv", "motorcycle": "motorcycle",
}
COLORS = ("blue", "white", "red", "black", "grey", "gray", "green", "silver",
          "yellow", "dark", "orange")

ALERT_TYPE_WORDS = [
    (r"loiter", "loitering"),
    (r"intru|restricted|unauthori[sz]ed|trespass|break-?in", "restricted_zone_intrusion"),
    (r"batter", "low_battery"),
    (r"altitude|too high|too low", "altitude_violation"),
    (r"repeat|came back|come back|returned", "repeat_visit"),
]

FOLLOWUP_CUE = re.compile(
    r"\b(it|they|them|that|those|this|he|she|again|same|also|too)\b"
)
FOLLOWUP_START = re.compile(r"^\s*(and\b|what about|how about|what of|same for)")


@dataclass
class Plan:
    intent: str = "frames"
    object_query: Optional[str] = None
    category: Optional[str] = None
    windows: list = field(default_factory=list)   # [(start, end)] datetimes
    severity: Optional[str] = None
    alert_type: Optional[str] = None
    followup: bool = False
    brief: bool = False      # user asked for a one-liner

    def to_meta(self) -> dict:
        return {
            "intent": self.intent,
            "object_query": self.object_query,
            "category": self.category,
            "windows": [[s.isoformat(), e.isoformat()] for s, e in self.windows],
            "severity": self.severity,
            "alert_type": self.alert_type,
        }

    @staticmethod
    def from_meta(meta: Optional[dict]) -> "Plan":
        meta = meta or {}
        return Plan(
            intent=meta.get("intent", "frames"),
            object_query=meta.get("object_query"),
            category=meta.get("category"),
            windows=[(datetime.fromisoformat(s), datetime.fromisoformat(e))
                     for s, e in meta.get("windows", [])],
            severity=meta.get("severity"),
            alert_type=meta.get("alert_type"),
        )


# ---------------------------------------------------------------------------- time

def _to_24h(hour: int, minute: int, meridiem: Optional[str]) -> tuple[int, int]:
    if meridiem == "pm" and hour < 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    return hour, minute


_CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?"


def parse_time_windows(question: str, day: date) -> list[tuple[datetime, datetime]]:
    """Time windows mentioned in the question, on the session's day (UTC clock)."""

    q = question.lower()
    tz = PROPERTY_TZ

    def at(h, m=0, s=0):
        return datetime.combine(day, time(h, m, s), tzinfo=tz)

    # "between 00:00 and 06:00" / "from 8am to 12pm"
    m = re.search(rf"(?:between|from)\s+{_CLOCK}\s*(?:and|to|-)\s*{_CLOCK}", q)
    if m:
        h1, m1 = _to_24h(int(m[1]), int(m[2] or 0), m[3])
        h2, m2 = _to_24h(int(m[4]), int(m[5] or 0), m[6])
        # "8 and 12" with no meridiem is read as 24h clock values
        return [(at(h1, m1), at(h2, m2, 59))]

    windows = []

    # explicit clock times: "at 12:00", "at 3pm", bare "00:01"
    for m in re.finditer(r"(?<![\d:])(\d{1,2}):(\d{2})(?!\d)\s*(am|pm)?", q):
        h, mi = _to_24h(int(m[1]), int(m[2]), m[3])
        if h < 24 and mi < 60:
            windows.append((at(h, mi) - timedelta(minutes=2),
                            at(h, mi) + timedelta(minutes=2, seconds=59)))
    if not windows:
        for m in re.finditer(r"\bat\s+(\d{1,2})\s*(am|pm)\b", q):
            h, mi = _to_24h(int(m[1]), 0, m[2])
            windows.append((at(h) - timedelta(minutes=2), at(h) + timedelta(minutes=2, seconds=59)))
    if windows:
        return windows

    if "midnight" in q:
        return [(at(0), at(0, 30, 59)), (at(23, 30), at(23, 59, 59))]
    if re.search(r"\bnoon\b", q):
        return [(at(11, 30), at(12, 30, 59))]
    if re.search(r"\bovernight\b|\bnight\b|\bnighttime\b|\bnight-time\b", q):
        return [(at(0), at(4, 59, 59)), (at(22), at(23, 59, 59))]
    if "morning" in q:
        return [(at(5), at(11, 59, 59))]
    if "afternoon" in q:
        return [(at(12), at(16, 59, 59))]
    if "evening" in q:
        return [(at(17), at(21, 59, 59))]
    return []


# --------------------------------------------------------------------------- object

def extract_object(question: str, entity_vocab: list[dict]) -> tuple[Optional[str], Optional[str]]:
    """Which thing is the user asking about? -> (object_query, category).

    Prefers specifics learned from this session's tracked entities (make, model,
    colour+type), then generic words (truck, van, person, vehicle).
    """

    words = set(re.findall(r"[a-z0-9]+", question.lower()))

    for entity in entity_vocab:
        for key in ("model", "make"):
            value = (entity.get(key) or "").lower()
            if value and value in words:
                return value, entity.get("category")

    color = next((c for c in COLORS if c in words), None)
    subtype = next((SUBTYPE_WORDS[w] for w in words if w in SUBTYPE_WORDS), None)
    if subtype:
        # "blue truck" is narrower than "truck" only if that combination exists.
        if color:
            combo = f"{color} {subtype}"
            for entity in entity_vocab:
                if (entity.get("color") or "").lower() == color and \
                        (entity.get("subtype") or "") == subtype:
                    return combo, "vehicle"
        return subtype, "vehicle"

    category = next((CATEGORY_WORDS[w] for w in words if w in CATEGORY_WORDS), None)
    if category:
        return category, category
    return None, None


_NOT_OBJECTS = {"drone", "day", "video", "session", "property", "gate", "garage",
                "warehouse", "parking", "area", "night", "morning", "afternoon",
                "evening", "time", "alert", "alerts", "event", "events", "log",
                "same", "other", "first", "last", "next", "whole", "entire"}


def extract_unknown_object(question: str) -> Optional[str]:
    """'did the bicycle visit?' -> 'bicycle'.

    Used when the user names a thing this session has never seen, so we can answer
    "no bicycle was tracked" instead of silently returning everything.
    """
    m = re.search(
        r"\b(?:the|a|an)\s+([a-z0-9]+(?:\s+[a-z0-9]+)?)\s+"
        r"(?:enter|visit|come|came|arriv|appear|return|stop|pass|park|leav|go|went|show)",
        question.lower(),
    )
    if not m:
        return None
    words = [w for w in m.group(1).split() if w not in _NOT_OBJECTS]
    return " ".join(words) or None


# --------------------------------------------------------------------------- intent

def _severity(q: str) -> Optional[str]:
    for sev in ("critical", "high", "medium", "low"):
        if re.search(rf"\b{sev}\b", q) and re.search(r"severity|priority|alert|risk|critical", q):
            return sev
    return None


def _alert_type(q: str) -> Optional[str]:
    for pattern, kind in ALERT_TYPE_WORDS:
        if re.search(pattern, q):
            return kind
    return None


def plan_question(
    question: str,
    session_day: date,
    entity_vocab: Optional[list[dict]] = None,
    last_meta: Optional[dict] = None,
) -> Plan:
    q = question.lower().strip()
    vocab = entity_vocab or []

    windows = parse_time_windows(question, session_day)
    object_query, category = extract_object(question, vocab)
    severity = _severity(q)
    alert_type = _alert_type(q)

    has_alert_word = bool(re.search(
        r"alert|alarm|incident|suspicious|threat|intru|anomal|loiter|unauthori[sz]ed|"
        r"security (issue|concern|risk)|\bcritical\b|trespass|severity", q))

    if re.search(r"how many times|how often|number of (visits|times)|\bvisits?\b|"
                 r"entered|come back|came back|returned|twice|more than once", q) \
            and not has_alert_word:
        intent = "visits"
    elif re.search(r"summar|overview|recap|tl;?dr|in one sentence|brief me|"
                   r"status report|what happened( today| overall| in (the|this) (video|session))?\s*\??$", q) \
            and not windows:
        intent = "summary"
    elif has_alert_word or (alert_type and re.search(r"\balerts?\b|warning", q)):
        intent = "alerts"
    elif re.search(r"battery|altitude|where (was|is) the drone|drone (position|location|"
                   r"status)|telemetry|how high|flight path|coordinates", q):
        intent = "telemetry"
    elif re.search(r"what (objects|vehicles|people)|which (vehicles|people|objects|cars|trucks)|"
                   r"list (all |the )?(vehicles|people|objects|visitors)|who (was|were|visited|came)|"
                   r"what was in the (video|session)|everyone|everything", q):
        intent = "entities"
    elif windows or re.search(r"timeline|what happened|events?\b|\blog\b|spotted|\bseen\b|"
                              r"show (me )?(all|every)|sightings?|appear", q):
        intent = "events"
    else:
        intent = "frames"

    if object_query is None and intent in ("visits", "events", "entities"):
        object_query = extract_unknown_object(question)

    plan = Plan(
        intent=intent, object_query=object_query, category=category,
        windows=windows, severity=severity, alert_type=alert_type,
        brief=bool(re.search(r"one[- ]sentence|in a sentence|one line|one-liner|briefly|tl;?dr", q)),
    )

    # ---------------------------------------------------------------- follow-ups
    if last_meta:
        last = Plan.from_meta(last_meta)
        starts = bool(FOLLOWUP_START.search(q))
        cue = bool(FOLLOWUP_CUE.search(q)) or starts
        short = len(q.split()) <= 8

        if cue and short:
            if not plan.object_query and last.object_query:
                plan.object_query, plan.category = last.object_query, last.category
                plan.followup = True
            if not plan.windows and last.windows and plan.intent in ("events", "alerts", "telemetry"):
                plan.windows = last.windows
                plan.followup = True
            # "and what about the van?" has no verb of its own: reuse the last intent.
            if plan.intent == "frames" and last.intent != "frames":
                plan.intent = last.intent
                plan.followup = True
            if starts and plan.intent in ("summary", "frames") and last.intent not in ("summary", "frames"):
                plan.intent = last.intent
                plan.followup = True

    return plan
