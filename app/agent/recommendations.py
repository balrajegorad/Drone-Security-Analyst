"""Rule-based response playbook: alert type -> what an operator should do.

Deterministic on purpose: security recommendations should be auditable, not
improvised by an LLM. The LLM may rephrase them, never invent them.
"""

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

PLAYBOOK = {
    "restricted_zone_intrusion": (
        "Treat as a possible break-in: dispatch on-site security or the monitoring "
        "team now, review the frames from the zone, and confirm whether anyone was "
        "authorised to be there."
    ),
    "loitering": (
        "Review the frames around the event and verify whether the person is known "
        "(staff, delivery, resident). If not, send a guard to check and consider "
        "adding a patrol pass at this location."
    ),
    "night_activity": (
        "Check the night-time visitor against the expected-visitor list; if "
        "unexpected, review the footage and notify the property owner."
    ),
    "repeat_visit": (
        "Confirm the repeat visitor is authorised (e.g. resident, contractor); if "
        "not recognised, flag the vehicle for monitoring and note it in the log."
    ),
    "low_battery": (
        "Return the drone to the dock and charge it before the next patrol; "
        "consider shortening the route so the battery has more margin."
    ),
    "altitude_violation": (
        "Check the flight plan and geofence settings; an altitude outside the safe "
        "band can breach aviation rules or reduce image quality."
    ),
    "visual_anomaly": (
        "Inspect the flagged frame manually to decide whether it is a real "
        "obstruction or event or a false positive."
    ),
}

DEFAULT_RECOMMENDATION = "Review the related frames and acknowledge the alert once checked."


def recommend(alerts: list[dict], limit: int = 5) -> list[str]:
    """One recommendation per distinct alert type, most severe first."""
    ordered = sorted(
        alerts, key=lambda a: SEVERITY_ORDER.get(str(a.get("severity")).lower(), 9)
    )
    seen, out = set(), []
    for alert in ordered:
        kind = alert.get("alert_type")
        if kind in seen:
            continue
        seen.add(kind)
        label = str(kind).replace("_", " ")
        out.append(f"{label.capitalize()}: {PLAYBOOK.get(kind, DEFAULT_RECOMMENDATION)}")
        if len(out) >= limit:
            break
    return out
