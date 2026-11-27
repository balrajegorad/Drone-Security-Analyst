"""Optional detector shadow mode: independent evidence, never replaces VLM facts."""
import os

MOBILE_CLASSES = {'person', 'car', 'truck', 'bus', 'motorcycle', 'bicycle', 'dog', 'cat'}


def normalize_detections(result):
    height, width = result.orig_shape
    boxes = result.boxes
    if boxes is None or not len(boxes):
        return []
    ids = boxes.id.tolist() if boxes.id is not None else [None] * len(boxes)
    detections = []
    for xy, cls, conf, track_id in zip(boxes.xyxy.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), ids):
        label = result.names[int(cls)]
        if label not in MOBILE_CLASSES:
            continue
        box = [round(max(0, min(1000, v * 1000 / scale))) for v, scale in zip(xy, (width, height, width, height))]
        detections.append({'object_type': label, 'confidence': float(conf), 'bbox_2d': box,
                           'track_id': int(track_id) if track_id is not None else None})
    return detections


class ObjectDetector:
    def __init__(self):
        from ultralytics import YOLO
        self.model = YOLO(os.getenv('YOLO_MODEL', 'yolo11n.pt'))
        self.conf = float(os.getenv('YOLO_CONFIDENCE', '0.25'))
        self.device = os.getenv('YOLO_DEVICE', 'cpu')

    def track(self, image_path):
        results = self.model.track(source=image_path, persist=True, tracker='bytetrack.yaml',
                                   conf=self.conf, device=self.device, verbose=False)
        return normalize_detections(results[0])


def enabled():
    return os.getenv('ENABLE_YOLO_SHADOW', 'false').lower() == 'true'
