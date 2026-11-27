
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
    Index,
    UniqueConstraint
)

from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector


Base = declarative_base()


# 1. Stores each drone monitoring session
class VideoSession(Base):

    __tablename__ = "video_sessions"

    id = Column(Integer, primary_key=True, index=True)

    drone_id = Column(String(100), nullable=False)
    property_name = Column(String(200), nullable=False)

    started_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    ended_at = Column(DateTime(timezone=True), nullable=True)

    # One-sentence summary of the whole session, filled when processing ends
    summary = Column(Text, nullable=True)

    frames = relationship(
        "VideoFrame",
        back_populates="session"
    )

    telemetry = relationship(
        "DroneTelemetry",
        back_populates="session"
    )

    observations = relationship(
        "VideoObservation",
        back_populates="session"
    )


# 2. Stores drone telemetry readings
class DroneTelemetry(Base):

    __tablename__ = "drone_telemetry"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False
    )

    recorded_at = Column(DateTime(timezone=True), nullable=False)

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    altitude = Column(Float, nullable=False)

    location_name = Column(String(150), nullable=False)

    battery_percent = Column(Float, nullable=True)

    session = relationship(
        "VideoSession",
        back_populates="telemetry"
    )

    frames = relationship(
        "VideoFrame",
        back_populates="telemetry"
    )


# 3. Stores every extracted video frame
class VideoFrame(Base):

    __tablename__ = "video_frames"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False
    )

    telemetry_id = Column(
        Integer,
        ForeignKey("drone_telemetry.id"),
        nullable=True
    )

    frame_number = Column(Integer, nullable=False)

    timestamp = Column(
        DateTime(timezone=True),
        nullable=False
    )

    image_path = Column(String(500), nullable=True)

    description = Column(Text, nullable=True)

    # Sentence Transformer all-MiniLM-L6-v2
    # produces 384-dimensional embeddings
    embedding = Column(Vector(384), nullable=True)

    session = relationship(
        "VideoSession",
        back_populates="frames"
    )

    objects = relationship(
        "DetectedObject",
        back_populates="frame"
    )

    telemetry = relationship(
        "DroneTelemetry",
        back_populates="frames"
    )

    alerts = relationship(
        "SecurityAlert",
        back_populates="frame"
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "frame_number",
            name="uq_session_frame"
        ),

        Index(
            "idx_frame_timestamp",
            "timestamp"
        ),

        # Per-session time-range scans ("frames between 00:00 and 06:00")
        Index(
            "idx_frame_session_time",
            "session_id",
            "timestamp"
        ),

        # Approximate nearest-neighbour index so semantic search stays fast as
        # the number of frames grows (cosine distance, matches search_frames).
        Index(
            "idx_frame_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


# 4. Stores objects identified by VLM
class DetectedObject(Base):

    __tablename__ = "detected_objects"

    id = Column(Integer, primary_key=True, index=True)

    frame_id = Column(
        Integer,
        ForeignKey("video_frames.id"),
        nullable=False
    )

    object_type = Column(String(100), nullable=False)

    attributes = Column(JSON, nullable=True)

    confidence = Column(Float, nullable=True)

    # Persistent identity across frames (see services/entity_memory.py)
    entity_id = Column(
        Integer,
        ForeignKey("entities.id"),
        nullable=True,
        index=True
    )

    frame = relationship(
        "VideoFrame",
        back_populates="objects"
    )

    entity = relationship(
        "Entity",
        back_populates="objects"
    )


# 5. Stores OpenCV observations
class VideoObservation(Base):

    __tablename__ = "video_observations"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False
    )

    sample_number = Column(Integer, nullable=False)

    timestamp_seconds = Column(Float, nullable=False)

    observation_type = Column(String(100), nullable=False)

    attributes = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    session = relationship(
        "VideoSession",
        back_populates="observations"
    )

    alerts = relationship(
        "SecurityAlert",
        back_populates="observation"
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "sample_number",
            "observation_type",
            name="uq_session_sample_observation"
        ),

        Index(
            "idx_observation_timestamp",
            "timestamp_seconds"
        ),
    )


# 6. Stores generated security alerts
class SecurityAlert(Base):

    __tablename__ = "security_alerts"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=True
    )

    frame_id = Column(
        Integer,
        ForeignKey("video_frames.id"),
        nullable=True
    )

    observation_id = Column(
        Integer,
        ForeignKey("video_observations.id"),
        nullable=True
    )

    alert_type = Column(String(100), nullable=False)

    severity = Column(String(30), nullable=False)

    message = Column(Text, nullable=False)

    timestamp_seconds = Column(Float, nullable=True)

    # Simulated / capture time of the event (not the DB insert time)
    occurred_at = Column(DateTime(timezone=True), nullable=True, index=True)

    location_name = Column(String(150), nullable=True)

    entity_id = Column(Integer, ForeignKey("entities.id"), nullable=True)

    details = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    acknowledged = Column(Boolean, default=False)

    frame = relationship(
        "VideoFrame",
        back_populates="alerts"
    )

    observation = relationship(
        "VideoObservation",
        back_populates="alerts"
    )

    __table_args__ = (
        Index(
            "idx_alert_session",
            "session_id"
        ),

        Index(
            "idx_alert_created_at",
            "created_at"
        ),
    )


# 7. Persistent identities tracked across frames (a specific truck, a person)
class Entity(Base):

    __tablename__ = "entities"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False,
        index=True
    )

    # In-memory id from EntityTracker, e.g. "vehicle-1"
    uid = Column(String(50), nullable=False)

    category = Column(String(30), nullable=False)  # person | vehicle | ...

    label = Column(String(200), nullable=False)    # "Blue Ford F150"

    attributes = Column(JSON, nullable=True)

    first_seen = Column(DateTime(timezone=True), nullable=True)

    last_seen = Column(DateTime(timezone=True), nullable=True)

    visit_count = Column(Integer, default=1)

    locations = Column(JSON, nullable=True)

    objects = relationship(
        "DetectedObject",
        back_populates="entity"
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "uid",
            name="uq_session_entity_uid"
        ),
    )


# 8. Human-readable event log ("Blue Ford F150 spotted at Garage, 12:00.")
class EventLog(Base):

    __tablename__ = "event_logs"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False,
        index=True
    )

    frame_id = Column(Integer, ForeignKey("video_frames.id"), nullable=True)

    entity_id = Column(Integer, ForeignKey("entities.id"), nullable=True)

    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)

    location_name = Column(String(150), nullable=True)

    category = Column(String(30), nullable=True)

    message = Column(Text, nullable=False)


# 9. Conversation memory for the analyst agent
class ChatMessage(Base):

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("video_sessions.id"),
        nullable=False,
        index=True
    )

    conversation_id = Column(String(64), nullable=False, default="default", index=True)

    role = Column(String(20), nullable=False)  # user | assistant

    content = Column(Text, nullable=False)

    # What the planner resolved (intent, object, time window) so follow-ups
    # like "and what about the van?" can inherit it.
    meta = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True
    )
