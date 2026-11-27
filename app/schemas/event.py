"""Plain-Python domain objects.

Everything in the detection / alerting core is built on these dataclasses and has
NO dependency on the database, the VLM or the web layer. That keeps the rules and
entity memory fast to unit-test and lets the same logic run on simulated text
frames, real VLM output, or (later) a live stream.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class ObjectObservation:
    """One object reported inside a single frame (by the VLM or the simulator)."""

    object_type: str
    attributes: dict = field(default_factory=dict)
    confidence: Optional[float] = None


@dataclass
class TelemetrySample:
    """Drone state at the moment a frame was captured."""

    timestamp: datetime
    latitude: float
    longitude: float
    altitude: float
    location_name: str
    battery_percent: Optional[float] = None


@dataclass
class FrameEvent:
    """A frame plus everything known about it: the engine's unit of input."""

    frame_number: int
    timestamp: datetime
    telemetry: TelemetrySample
    description: str
    objects: list[ObjectObservation] = field(default_factory=list)
    image_path: Optional[str] = None
    # Free-form per-frame signals, e.g. {"visual_anomaly": True} from OpenCV.
    flags: dict[str, Any] = field(default_factory=dict)

    @property
    def location(self) -> str:
        return self.telemetry.location_name


@dataclass
class LogEntry:
    """Human-readable event log line, e.g. 'Blue Ford F150 spotted at Garage, 12:00.'"""

    timestamp: datetime
    frame_number: int
    message: str
    location: str
    entity_uid: Optional[str] = None
    category: Optional[str] = None


@dataclass
class AlertEvent:
    """A real-time security / safety alert produced by a rule."""

    alert_type: str
    severity: str  # low | medium | high | critical
    message: str
    timestamp: datetime
    frame_number: int
    location: str
    entity_uid: Optional[str] = None
    details: dict = field(default_factory=dict)
    # Rules use this to avoid firing the same alert repeatedly.
    dedupe_key: Optional[tuple] = None


@dataclass
class FrameResult:
    """Everything the engine produced for one frame."""

    frame_number: int
    # One entry per FrameEvent.objects item (same order): the tracked entity uid.
    entity_uids: list[Optional[str]] = field(default_factory=list)
    logs: list[LogEntry] = field(default_factory=list)
    alerts: list[AlertEvent] = field(default_factory=list)
