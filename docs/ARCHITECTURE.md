# System architecture

```mermaid
flowchart TD
 S[Scripted text frames and telemetry] --> P[Shared session pipeline]
 V[Recorded MP4] --> F[OpenCV sampling and deduplication]
 F --> Q[Ollama Qwen3-VL structured observations]
 Q --> P
 F -. optional experiment .-> Y[YOLO and ByteTrack]
 Y -. detection evidence .-> Q
 P --> E[Entity memory and security rules]
 P --> D[(PostgreSQL and pgvector)]
 E --> D
 D --> A[LangGraph retrieval and grounded answers]
 D --> U[Streamlit dashboard via FastAPI]
 A --> U
 J[In-process background job status] --> U
 V --> J
```

## Feature specification
Value: help a property owner review security activity without manually inspecting every frame.
1. Ingest simulated telemetry and text frames or sampled recorded footage; store timestamped observations and entity evidence.
2. Evaluate predefined security and safety rules as frames are ingested; expose alerts with severity and context.
3. Retrieve historical evidence by object and time and answer session-scoped natural-language questions.

## Data and control flow
VideoSession groups VideoFrame, VideoObservation, DroneTelemetry, DetectedObject, Entity, EventLog, SecurityAlert and ChatMessage records. Frame descriptions are embedded using MiniLM; semantic search uses cosine distance. Event queries combine object text and inclusive timestamp filters and return frame references. Entity matching is heuristic, not biometric identity or reliable long-gap reidentification. The agent loads conversation history, plans a query, retrieves records, drafts an answer and optionally polishes it under factual restrictions. Deterministic answers are preferred when rewriting is unsafe.

## Rules and evidence
Scripted telemetry supplies known zones, altitude and battery. Loitering threshold is 60 seconds; altitude limit 120 m; low battery threshold 20%. Repeat visits depend on entry evidence. Uploaded footage uses unverified VLM boxes and optional fixed-view zone calibration; dark-scene review alerts are not confirmed incidents. Time proxies are explicitly distinguished from capture timestamps.

## Scalability
Frame sampling, deduplication and optional selective inference reduce potential workload. Background jobs avoid blocking the upload request but do not accelerate inference. In-memory job state is lost on restart. A future durable queue, independent detection and VLM workers, backpressure, per-stage timings and calibrated geospatial mapping would improve robustness. No measured concurrent-load benchmark is available.
