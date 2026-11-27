from app.database.models import VideoFrame, DetectedObject
from app.services.embeddings import embed_text


def index_frame(
    db,
    session_id,
    telemetry_id,
    frame_data,
    timestamp,
    image_path=None,
    entity_ids=None,
):
    """Persist one frame: description, embedding, and its detected objects.

    `entity_ids` (optional) is aligned with frame_data["objects"] and links each
    object to its tracked identity.
    """

    description = frame_data["description"]

    frame = VideoFrame(
        session_id=session_id,
        telemetry_id=telemetry_id,
        frame_number=frame_data["frame_number"],
        timestamp=timestamp,
        image_path=image_path,
        description=description,
        embedding=embed_text(description)
    )

    db.add(frame)
    db.flush()

    for position, obj in enumerate(frame_data["objects"]):

        db.add(DetectedObject(
            frame_id=frame.id,
            object_type=obj["object_type"],
            attributes=obj.get("attributes", {}),
            confidence=obj.get("confidence"),
            entity_id=(
                entity_ids[position]
                if entity_ids and position < len(entity_ids)
                else None
            )
        ))

    db.flush()

    return frame.id
