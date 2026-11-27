"""Opt-in conservative keyframe selection; never reuse stale VLM descriptions."""
import os
from app.services.spatial_zones import locate, valid_box

class KeyframePolicy:
    def __init__(self, zones, interval=10, confidence=.5):
        self.zones = zones
        self.interval = max(1, interval)
        self.confidence = confidence
        self.previous = None
        self.last_vlm = None

    def decide(self, evidence, elapsed):
        if not evidence or evidence.get('status') != 'ok':
            self.previous = None
            return 'detector_unavailable'
        objects = evidence['objects']
        # Empty detections may be false negatives, especially in synthetic footage.
        if not objects or any(o.get('track_id') is None or o.get('confidence', 0) < self.confidence or not valid_box(o.get('bbox_2d')) for o in objects):
            self.previous = None
            return 'uncertain_detection'
        signature = frozenset((o['track_id'], o['object_type'], (locate(o['bbox_2d'], self.zones) or {}).get('name')) for o in objects)
        changed = signature != self.previous
        self.previous = signature
        if self.last_vlm is None or changed:
            return 'new_or_changed_tracks'
        if elapsed - self.last_vlm >= self.interval:
            return 'periodic_refresh'
        return None

    def mark_success(self, elapsed):
        self.last_vlm = elapsed


def detector_analysis(evidence):
    objects = [{'object_type': o['object_type'], 'attributes': {'bbox_2d': o['bbox_2d'], 'track_id': o['track_id'], 'confidence': o['confidence'], 'evidence_source': 'yolo', 'color': '', 'make': '', 'model': '', 'activity': '', 'other_details': ''}} for o in evidence['objects']]
    return {'description': 'Detector-only frame: ' + ', '.join(o['object_type'] for o in objects), 'objects': objects, 'activities': [], 'security_observation': 'Detailed visual review not performed on this frame.', 'lighting': 'uncertain'}


def selective_enabled():
    return os.getenv('ENABLE_SELECTIVE_VLM', 'false').lower() == 'true'
