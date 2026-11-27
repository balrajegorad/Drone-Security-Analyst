"""Deterministic answer rendering.

Every answer is first built here from retrieved data - no LLM involved - so the
agent always returns something correct and grounded, even offline or out of quota.
The LLM (if enabled) may only rephrase this draft.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.services.property_time import PROPERTY_TZ, local_time

from app.agent.planner import Plan
from app.agent.recommendations import recommend
from app.services.summary_service import (
    build_summary_sentence,
    severity_breakdown,
)


def _t(ts) -> str:
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    return local_time(ts).strftime("%H:%M") if ts else "?"


def _ts(ts) -> str:
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    return local_time(ts).strftime("%H:%M:%S") if ts else "?"


def describe_filters(plan: Plan) -> str:
    parts = []
    if plan.object_query:
        parts.append(f"for '{plan.object_query}'")
    if plan.windows:
        spans = ", ".join(f"{_t(s)}-{_t(e)}" for s, e in plan.windows)
        parts.append(f"during {spans}")
    if plan.severity:
        parts.append(f"with {plan.severity} severity")
    if plan.alert_type:
        parts.append(f"of type {plan.alert_type.replace('_', ' ')}")
    return (" " + " ".join(parts)) if parts else ""


def _alert_lines(alerts):
    return [f"- [{str(a['severity']).upper()}] {a['message']}" for a in alerts]


def _entity_line(e):
    visits = e.get("visit_count", 0)
    where = ", ".join(e.get("locations") or []) or "unknown location"
    return f"- {e['label']}: {visits} visit{'s' if visits != 1 else ''}, seen at {where}"


def _recommendation_block(alerts):
    recs = recommend(alerts)
    if not recs:
        return []
    return ["", "Recommended actions:"] + [f"- {r}" for r in recs]


def render_answer(plan: Plan, data: dict) -> str:
    intent = plan.intent
    filters = describe_filters(plan)

    # ------------------------------------------------------------------ summary
    if intent == "summary":
        overview = data["overview"]
        if plan.brief:
            return build_summary_sentence(overview)
        lines = [build_summary_sentence(overview)]
        alerts = overview["alerts"]
        if alerts:
            lines += ["", "Alerts:"] + _alert_lines(alerts)
        if overview["entities"]:
            lines += ["", "Tracked entities:"] + [_entity_line(e) for e in overview["entities"]]
        lines += _recommendation_block(alerts)
        return "\n".join(lines)

    # ------------------------------------------------------------------- alerts
    if intent == "alerts":
        alerts = data["alerts"]
        if not alerts:
            return f"No security alerts were found{filters}."
        lines = [f"Found {len(alerts)} alert{'s' if len(alerts) != 1 else ''}{filters} "
                 f"({severity_breakdown(alerts)}):"]
        ids = {a.get("entity_id") for a in alerts if a.get("entity_id") is not None}
        if ids:
            lines.append(f"These alerts reference {len(ids)} distinct tracked entit{'y' if len(ids) == 1 else 'ies'}. Multiple alerts may refer to the same entity.")
        lines += _alert_lines(alerts)
        lines += _recommendation_block(alerts)
        return "\n".join(lines)

    # ------------------------------------------------------------------- visits
    if intent == "visits":
        entities = data["entities"]
        if not entities:
            what = plan.object_query or "people or vehicles"
            return f"I haven't tracked any {what} in this session."
        lines = []
        repeat = False
        for e in entities:
            n = e["visit_count"]
            repeat = repeat or (e["category"] == "vehicle" and n >= 2)
            when = "; ".join(f"{_t(v['at'])} at {v['location']}" for v in e.get("visits", []))
            lines.append(
                f"{e['label']} appeared {n} time{'s' if n != 1 else ''}"
                + (f": {when}." if when else ".")
            )
        if repeat:
            lines += _recommendation_block([{"alert_type": "repeat_visit", "severity": "medium"}])
        return "\n".join(lines)

    # ----------------------------------------------------------------- entities
    if intent == "entities":
        entities = data["entities"]
        if not entities:
            return f"No tracked people or vehicles{filters}."
        return "\n".join([f"{len(entities)} tracked:"] + [_entity_line(e) for e in entities])

    # ------------------------------------------------------------------- events
    if intent == "events":
        events = data["events"]
        if not events:
            return f"No matching events were found{filters}."
        lines = [f"Found {len(events)} event{'s' if len(events) != 1 else ''}{filters}:"]
        lines += [f"- {e['message']}" for e in events]
        return "\n".join(lines)

    # ---------------------------------------------------------------- telemetry
    if intent == "telemetry":
        rows = data["telemetry"]
        if not rows:
            return f"No drone telemetry was recorded{filters}."
        lines = [f"Drone telemetry{filters} ({len(rows)} readings):"]
        for r in rows[:10]:
            batt = f"{r['battery_percent']:.0f}%" if r["battery_percent"] is not None else "n/a"
            lines.append(f"- {_ts(r['recorded_at'])} at {r['location']}: altitude "
                         f"{r['altitude']:.0f} m, battery {batt}")
        if len(rows) > 10:
            lines.append(f"- ... and {len(rows) - 10} more readings")
        batteries = [r["battery_percent"] for r in rows if r["battery_percent"] is not None]
        if batteries:
            lines.append(f"Battery ranged from {min(batteries):.0f}% to {max(batteries):.0f}%.")
        return "\n".join(lines)

    # ------------------------------------------------------------------- frames
    frames = data.get("frames", [])
    if not frames:
        return "No matching video frames were found."
    lines = [f"Top {len(frames)} matching frames:"]
    for f in frames:
        lines.append(f"- {_ts(f['timestamp'])} (frame {f['frame_number']}): {f['description']}")
    return "\n".join(lines)
