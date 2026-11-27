"""Rule-based security / safety alerting.

`SecurityEngine.process_frame()` is the real-time core: feed it one FrameEvent at a
time (telemetry + frame description + detected objects) and it returns the event
log lines and alerts for THAT frame, using entity memory for cross-frame context.

Rules are small classes with an `evaluate(ctx)` method, so adding a rule means
adding a class to `default_rules()` - nothing else changes. All thresholds live in
`RuleConfig`.

Built-in rules
  loitering          person lingering in one place (higher severity at night)
  restricted_zone    person/vehicle in a restricted zone at night  -> critical
  night_activity     person/vehicle seen at night outside restricted zones
  repeat_visit       same vehicle entered the property N+ times today
  drone_safety       low battery / altitude outside the safe band
  visual_anomaly     optional OpenCV anomaly flag on the frame
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.services.property_time import PROPERTY_TZ, local_time

from app.schemas.event import (
    AlertEvent,
    FrameEvent,
    FrameResult,
    LogEntry,
)
from app.services.entity_memory import EntityTracker, Sighting, is_moving, canonical_category


# --------------------------------------------------------------------------- config

@dataclass
class RuleConfig:
    # Night window, property-local time. 22 -> 05 wraps past midnight.
    night_start_hour: int = 22
    night_end_hour: int = 5

    # A person standing in one place this long is "loitering".
    loiter_seconds: int = 60
    # Sightings further apart than this break the loitering episode.
    loiter_continuity_seconds: int = 180

    restricted_zones: tuple = ("Warehouse",)

    repeat_visit_threshold: int = 2

    low_battery_percent: float = 20.0
    min_altitude_m: float = 5.0
    max_altitude_m: float = 120.0


def is_night(ts: datetime, config: RuleConfig) -> bool:
    hour = local_time(ts).hour
    start, end = config.night_start_hour, config.night_end_hour
    if start > end:  # window wraps midnight
        return hour >= start or hour < end
    return start <= hour < end


def hhmm(ts: datetime) -> str:
    return local_time(ts).strftime("%H:%M")


# ---------------------------------------------------------------------- rule context

@dataclass
class RuleContext:
    frame: FrameEvent
    sightings: list[Sighting]
    config: RuleConfig

    @property
    def night(self) -> bool:
        return is_night(self.frame.timestamp, self.config)


class Rule:
    name = "rule"

    def evaluate(self, ctx: RuleContext) -> list[AlertEvent]:  # pragma: no cover
        raise NotImplementedError


def _alert(ctx, alert_type, severity, message, sighting=None, key=None, **details):
    return AlertEvent(
        alert_type=alert_type,
        severity=severity,
        message=message,
        timestamp=ctx.frame.timestamp,
        frame_number=ctx.frame.frame_number,
        location=ctx.frame.location,
        entity_uid=sighting.entity.uid if sighting else None,
        details=details,
        dedupe_key=key,
    )


# ------------------------------------------------------------------------------ rules

class LoiteringRule(Rule):
    """Fires once per episode when a person has stood in one place long enough."""

    name = "loitering"

    def __init__(self):
        # entity uid -> {"location", "start", "last", "fired"}
        self._episodes: dict[str, dict] = {}

    def evaluate(self, ctx):
        if ctx.frame.flags.get("simulated_telemetry"):
            return []  # drone position is not evidence of object dwell location
        alerts = []
        ts = ctx.frame.timestamp
        for s in ctx.sightings:
            if s.entity.category != "person":
                continue
            uid = s.entity.uid
            activity = (s.observation.attributes or {}).get("activity", "")
            episode = self._episodes.get(uid)

            continues = (
                episode is not None
                and episode["location"] == ctx.frame.location
                and (ts - episode["last"]).total_seconds()
                <= ctx.config.loiter_continuity_seconds
                and not s.is_new_visit
            )

            if is_moving(activity):
                self._episodes.pop(uid, None)  # walking through is not loitering
                continue

            if not continues:
                episode = {"location": ctx.frame.location, "start": ts, "last": ts,
                           "fired": False}
                self._episodes[uid] = episode
            else:
                episode["last"] = ts

            dwell = (ts - episode["start"]).total_seconds()
            if dwell >= ctx.config.loiter_seconds and not episode["fired"]:
                episode["fired"] = True
                severity = "high" if ctx.night else "medium"
                when = "at night" if ctx.night else "during the day"
                alerts.append(_alert(
                    ctx, "loitering", severity,
                    f"Person loitering at {ctx.frame.location}, {hhmm(ts)}.",
                    sighting=s, key=("loitering", uid, episode["start"]),
                    dwell_seconds=dwell, period=when,
                ))
        return alerts


class RestrictedZoneRule(Rule):
    name = "restricted_zone"

    def evaluate(self, ctx):
        if ctx.frame.flags.get("simulated_telemetry") or ctx.frame.location not in ctx.config.restricted_zones:
            return []
        alerts = []
        for s in ctx.sightings:
            if s.entity.category not in ("person", "vehicle"):
                continue
            if not s.is_new_visit and not s.moved:
                continue
            noun = "person" if s.entity.category == "person" else "vehicle"
            alerts.append(_alert(
                ctx, "restricted_zone_intrusion", "critical",
                f"{noun.capitalize()} detected in restricted zone {ctx.frame.location}, "
                f"{hhmm(ctx.frame.timestamp)}.",
                sighting=s,
                key=("restricted", s.entity.uid, s.entity.visit_count),
                zone=ctx.frame.location,
            ))
        return alerts


class NightActivityRule(Rule):
    name = "night_activity"

    def evaluate(self, ctx):
        if ctx.frame.flags.get("simulated_telemetry") or not ctx.night or ctx.frame.location in ctx.config.restricted_zones:
            return []  # restricted zones are handled by RestrictedZoneRule
        alerts = []
        for s in ctx.sightings:
            if s.entity.category not in ("person", "vehicle") or not s.is_new_visit:
                continue
            noun = "Person" if s.entity.category == "person" else s.entity.label
            alerts.append(_alert(
                ctx, "night_activity", "medium",
                f"{noun} detected at {ctx.frame.location} at night, "
                f"{hhmm(ctx.frame.timestamp)}.",
                sighting=s,
                key=("night", s.entity.uid, s.entity.visit_count),
            ))
        return alerts


class RepeatVisitRule(Rule):
    """Same vehicle entering N+ times on the SAME calendar day."""

    name = "repeat_visit"

    def evaluate(self, ctx):
        alerts = []
        today = local_time(ctx.frame.timestamp).date()
        for s in ctx.sightings:
            e = s.entity
            if e.category != "vehicle" or not s.is_new_visit:
                continue
            visits_today = sum(1 for v in e.visits if local_time(v["at"]).date() == today)
            if visits_today >= ctx.config.repeat_visit_threshold:
                alerts.append(_alert(
                    ctx, "repeat_visit", "medium",
                    f"{e.label} entered {visits_today} times today, latest at "
                    f"{ctx.frame.location}, {hhmm(ctx.frame.timestamp)}.",
                    sighting=s, key=("repeat", e.uid, today, visits_today),
                    visit_count=visits_today,
                ))
        return alerts


class DroneSafetyRule(Rule):
    """Safety (not security) alerts about the drone itself."""

    name = "drone_safety"

    def __init__(self):
        self._battery_low = False
        self._altitude_bad = False

    def evaluate(self, ctx):
        alerts = []
        t = ctx.frame.telemetry
        cfg = ctx.config

        if t.battery_percent is not None:
            low = t.battery_percent < cfg.low_battery_percent
            if low and not self._battery_low:
                alerts.append(_alert(
                    ctx, "low_battery", "medium",
                    f"Drone battery low ({t.battery_percent:.0f}%) at "
                    f"{ctx.frame.location}, {hhmm(ctx.frame.timestamp)}.",
                    key=("battery", ctx.frame.frame_number),
                    battery_percent=t.battery_percent,
                ))
            self._battery_low = low

        bad = t.altitude > cfg.max_altitude_m or t.altitude < cfg.min_altitude_m
        if bad and not self._altitude_bad:
            limit = cfg.max_altitude_m if t.altitude > cfg.max_altitude_m else cfg.min_altitude_m
            side = "above" if t.altitude > cfg.max_altitude_m else "below"
            alerts.append(_alert(
                ctx, "altitude_violation", "high",
                f"Drone altitude {t.altitude:.0f} m is {side} the safe limit "
                f"({limit:.0f} m) at {ctx.frame.location}, "
                f"{hhmm(ctx.frame.timestamp)}.",
                key=("altitude", ctx.frame.frame_number),
                altitude=t.altitude,
            ))
        self._altitude_bad = bad
        return alerts


class VisualAnomalyRule(Rule):
    name = "visual_anomaly"

    def evaluate(self, ctx):
        if not ctx.frame.flags.get("visual_anomaly"):
            return []
        return [_alert(
            ctx, "visual_anomaly", "high",
            f"Visual anomaly detected at {ctx.frame.location}, "
            f"{hhmm(ctx.frame.timestamp)}.",
            key=("visual", ctx.frame.frame_number),
        )]


class SpatialReviewRule(Rule):
    """Review-only alert from estimated object positions, never confirmed intrusion."""
    def evaluate(self, ctx):
        if not ctx.frame.flags.get("simulated_telemetry"):
            return []
        alerts = []
        for s in ctx.sightings:
            a = s.observation.attributes
            if s.entity.category not in ("person", "vehicle") or not a.get("zone_restricted") or a.get("zone_source") not in ("vlm_bbox_estimate", "yolo_bbox_estimate"):
                continue
            zone = a["object_zone"]
            alert = _alert(ctx, "spatial_review", "medium",
                           f"Possible {s.entity.category} in {zone}; verify frame before action.",
                           sighting=s, key=("spatial_review", s.entity.uid, zone, s.entity.visit_count),
                           evidence="vlm_bbox_estimate", zone=zone)
            alert.location = zone
            alerts.append(alert)
        return alerts


class VideoNightReviewRule(Rule):
    """Review only: user-supplied clock or visual darkness, never inferred identity."""
    def evaluate(self, ctx):
        flags = ctx.frame.flags
        if not flags.get("simulated_telemetry"):
            return []
        known = flags.get("capture_time_known") is True
        night = known and ctx.night
        dark = flags.get("lighting") == "dark"
        if not night and not dark:
            return []
        alerts = []
        for s in ctx.sightings:
            if s.entity.category not in ("person", "vehicle"):
                continue
            evidence = "supplied_capture_time" if night else "visual_darkness"
            label = "during configured night hours" if night else "in a visually dark scene (clock time unconfirmed as night)"
            a = _alert(ctx, "night_review" if night else "dark_scene_review", "medium",
                       f"Possible {s.entity.category} activity {label}; review frame.",
                       sighting=s, key=(evidence, s.entity.uid), evidence=evidence)
            a.location = s.observation.attributes.get("object_zone", "Unknown")
            alerts.append(a)
        # Text-only evidence is not a confirmed detection or tracked identity.
        if dark and not alerts:
            import re
            activities = flags.get("activities") or []
            for activity in activities:
                if not isinstance(activity, str):
                    continue
                if re.search(r"\b(?:no|not|without|absent|empty|unclear|uncertain|possible|possibly|may|might)\b", activity, re.I):
                    continue
                if re.search(r"\b(?:person|people|guard|pedestrian|man|woman|vehicle|truck|car|van)\b", activity, re.I):
                    a = _alert(ctx, "dark_scene_text_review", "low",
                               "VLM activity text mentions a person or vehicle in a dark scene; verify the frame (no structured detection).",
                               key=("dark_scene_text_review",), evidence="unverified_vlm_activity_text", activity=activity)
                    a.location = "Unknown"
                    alerts.append(a)
                    break
        return alerts


def default_rules() -> list[Rule]:
    return [
        SpatialReviewRule(),
        VideoNightReviewRule(),
        LoiteringRule(),
        RestrictedZoneRule(),
        NightActivityRule(),
        RepeatVisitRule(),
        DroneSafetyRule(),
        VisualAnomalyRule(),
    ]


# ---------------------------------------------------------------------------- engine

class SecurityEngine:
    """Stateful per-session engine: entity memory + rules + event log."""

    def __init__(
        self,
        config: Optional[RuleConfig] = None,
        tracker: Optional[EntityTracker] = None,
        rules: Optional[list[Rule]] = None,
    ):
        self.config = config or RuleConfig()
        self.tracker = tracker or EntityTracker()
        self.rules = rules if rules is not None else default_rules()
        self._fired: set = set()
        self.logs: list[LogEntry] = []
        self.alerts: list[AlertEvent] = []

    def process_frame(self, frame: FrameEvent) -> FrameResult:
        result = FrameResult(frame_number=frame.frame_number)

        self.tracker.begin_frame(frame.timestamp, continuous=bool(frame.flags.get("simulated_telemetry")))
        sightings: list[Sighting] = []
        for obs in frame.objects:
            if canonical_category(obs.object_type) not in ("person", "vehicle", "animal"):
                result.entity_uids.append(None)
                continue
            location = obs.attributes.get("object_zone", "Unknown") if frame.flags.get("simulated_telemetry") else frame.location
            sighting = self.tracker.observe(obs, frame.timestamp, location)
            sightings.append(sighting)
            result.entity_uids.append(sighting.entity.uid)

            # Log only when something is new or changed - not every parked frame.
            if sighting.is_new_visit or sighting.moved:
                result.logs.append(LogEntry(
                    timestamp=frame.timestamp,
                    frame_number=frame.frame_number,
                    message=f"{sighting.entity.label} spotted at "
                            f"{location}, {hhmm(frame.timestamp)}.",
                    location=location,
                    entity_uid=sighting.entity.uid,
                    category=sighting.entity.category,
                ))

        self.tracker.end_frame()
        ctx = RuleContext(frame=frame, sightings=sightings, config=self.config)
        for rule in self.rules:
            for alert in rule.evaluate(ctx):
                if alert.dedupe_key is not None:
                    if alert.dedupe_key in self._fired:
                        continue
                    self._fired.add(alert.dedupe_key)
                result.alerts.append(alert)

        self.logs.extend(result.logs)
        self.alerts.extend(result.alerts)
        return result
