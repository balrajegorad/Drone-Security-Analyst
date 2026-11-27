import os
from datetime import datetime, timezone, timedelta

from app.schemas.event import FrameEvent, ObjectObservation, TelemetrySample
from app.services.pipeline_service import SessionPipeline, create_session
from app.services.summary_service import refresh_session_summary
from app.services.telemetry_service import get_telemetry_at
from app.services.batch_analysis import iter_analyses
from app.services.video_processor import extract_frames_with_stats
from app.services.vlm_service import analyze_frame
from app.services.capture_context import capture_flags
from app.services.spatial_zones import load_zones, annotate
from app.services.object_detector import ObjectDetector, enabled
from app.services.selective_inference import KeyframePolicy, detector_analysis, selective_enabled

# The OpenCV red-circle detector only makes sense for the bundled synthetic demo
# footage; on real footage a big red object would be a false positive.
ENABLE_SYNTHETIC_ANOMALY = (
    os.getenv("ENABLE_SYNTHETIC_ANOMALY_DETECTOR", "false").lower() == "true"
)


def _visual_anomaly(image_path) -> bool:
    import cv2
    from app.services.opencv_anomaly_detector import detect_red_anomaly

    image = cv2.imread(image_path)
    return bool(image is not None and detect_red_anomaly(image)["detected"])


def process_video(db, video_path, output_dir, capture_start=None, progress=None):
    """Real-video path.

    1. sample frames, dropping near-duplicates          (cheap, local)
    2. VLM-analyse the remaining frames concurrently    (slow, network)
    3. feed results IN ORDER into the engine/pipeline   (entity memory, rules,
       alerts, indexing) - the same path as the simulated scenario
    """

    progress = progress or (lambda **fields: None)
    progress(stage="initializing")
    zones = load_zones()
    selective = selective_enabled()
    detector = None
    if enabled() or selective:
        try:
            detector = ObjectDetector()
        except Exception as exc:
            print(f"Detector unavailable; using VLM: {exc}")
    policy = KeyframePolicy(zones, float(os.getenv("VLM_REFRESH_SECONDS", "10")))
    processing_started = datetime.now(timezone.utc)
    start_time = capture_start or processing_started

    session = create_session(db, started_at=start_time)
    pipeline = SessionPipeline(db, session)

    progress(stage="extracting", session_id=session.id)
    frames, extraction = extract_frames_with_stats(video_path, output_dir, start_time)

    progress(stage="analyzing", total_frames=len(frames))
    successful_frames = 0
    failed_frames = []
    vlm_calls = detector_only_frames = 0

    def detect(frame):
        if detector is None:
            return None
        try:
            return {"status": "ok", "objects": detector.track(frame["image_path"])}
        except Exception as exc:
            return {"status": "error", "error": str(exc), "objects": []}

    def selective_analyses():
        for frame in frames:
            evidence = detect(frame)
            reason = policy.decide(evidence, frame["elapsed_seconds"])
            if reason is None and ENABLE_SYNTHETIC_ANOMALY and _visual_anomaly(frame["image_path"]):
                reason = "synthetic_anomaly"
            if reason is None:
                yield frame, detector_analysis(evidence), None, evidence, "detector_only"
            else:
                try:
                    analysis = analyze_frame(frame["image_path"])
                    policy.mark_success(frame["elapsed_seconds"])
                    yield frame, analysis, None, evidence, reason
                except Exception as exc:
                    policy.previous = None
                    yield frame, None, str(exc), evidence, reason

    analysed = selective_analyses() if selective else (
        (f, a, e, detect(f), "full_vlm") for f, a, e in iter_analyses(frames, analyze_frame))
    for frame, analysis, vlm_error, detector_evidence, reason in analysed:
        if reason == "detector_only":
            detector_only_frames += 1
        else:
            vlm_calls += 1

        if vlm_error is not None:
            failed_frames.append({
                "frame_number": frame["frame_number"], "error": vlm_error
            })
            print(f"Failed frame {frame['frame_number']}: {vlm_error}")
            progress(processed_frames=successful_frames + len(failed_frames), successful_frames=successful_frames, failed_frame_count=len(failed_frames))
            continue

        try:
            telemetry = get_telemetry_at(
                frame["timestamp"], frame["elapsed_seconds"]
            )

            # Searchable text includes activities and the VLM's own observation.
            description = (
                f"{analysis['description']} "
                f"Activities: {', '.join(analysis['activities'])}. "
                f"Security observation: {analysis['security_observation']}"
            )

            event = FrameEvent(
                frame_number=frame["frame_number"],
                timestamp=frame["timestamp"],
                telemetry=TelemetrySample(
                    timestamp=telemetry["recorded_at"],
                    latitude=telemetry["latitude"],
                    longitude=telemetry["longitude"],
                    altitude=telemetry["altitude"],
                    location_name=telemetry["location_name"],
                    battery_percent=telemetry["battery_percent"],
                ),
                description=description,
                objects=[
                    ObjectObservation(
                        object_type=obj["object_type"],
                        attributes=annotate(obj["attributes"], zones) if reason != "detector_only" else {**annotate(obj["attributes"], zones), "zone_source": "yolo_bbox_estimate"},
                    )
                    for obj in analysis["objects"]
                ],
                image_path=frame["image_path"],
                flags=(
                    {"visual_anomaly": _visual_anomaly(frame["image_path"])}
                    if ENABLE_SYNTHETIC_ANOMALY else {}
                ) | {"activities": analysis["activities"],
                     "security_observation": analysis["security_observation"],
                     "simulated_telemetry": True,
                     "elapsed_seconds": frame["elapsed_seconds"], "analysis_mode": "detector_only" if reason == "detector_only" else "vlm", "inference_reason": reason, "detector_evidence": detector_evidence} | capture_flags(capture_start, frame["elapsed_seconds"], analysis.get("lighting")),
            )

            pipeline.ingest(event)
            successful_frames += 1
            progress(processed_frames=successful_frames + len(failed_frames), successful_frames=successful_frames, failed_frame_count=len(failed_frames))

            print(f"Processed frame {frame['frame_number']}")

        except Exception as error:

            db.rollback()
            # In-memory engine has already mutated; do not continue with inconsistent state.
            raise

    session.ended_at = start_time + timedelta(seconds=extraction["last_sample_seconds"] or 0)
    db.commit()

    progress(stage="summarizing")
    summary = refresh_session_summary(db, session.id)

    return {
        "summary": summary,
        "processing_started_at": processing_started.isoformat(),
        "processing_finished_at": datetime.now(timezone.utc).isoformat(),
        "capture_time_known": capture_start is not None,
        "session_id": session.id,
        "total_frames": len(frames),
        "vlm_calls": vlm_calls,
        "detector_only_frames": detector_only_frames,
        "successful_frames": successful_frames,
        "failed_frames": failed_frames,
        "extraction": extraction,
        "entities": len(pipeline.engine.tracker.entities),
        "logs": [l.message for l in pipeline.engine.logs],
        "alerts": [
            {"severity": a.severity, "type": a.alert_type, "message": a.message}
            for a in pipeline.engine.alerts
        ],
    }
