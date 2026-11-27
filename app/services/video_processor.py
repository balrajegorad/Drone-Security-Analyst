"""Frame extraction with near-duplicate filtering.

A fixed camera pointed at an empty yard produces thousands of almost identical
frames. Sending every one to a VLM wastes money and time, so each sampled frame is
compared with the LAST KEPT frame (downscaled grayscale mean-absolute-difference);
if nothing changed it is skipped. A `max_skip_run` safety net still forces a frame
through periodically so slow changes (a person standing very still) are not lost.
"""

import os
from datetime import timedelta
from typing import Optional

import cv2
import numpy as np

FRAME_INTERVAL = int(os.getenv("FRAME_INTERVAL_SECONDS", 2))
MAX_FRAMES = int(os.getenv("MAX_FRAMES_PER_VIDEO", 0))
# Mean abs pixel difference (0-255) below which a frame counts as "unchanged".
FRAME_DIFF_THRESHOLD = float(os.getenv("FRAME_DIFF_THRESHOLD", 0.5))
# Never skip more than this many consecutive frames.
MAX_SKIP_RUN = int(os.getenv("MAX_SKIP_RUN", 2))

_SMALL = (64, 36)


def _signature(image) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return cv2.resize(gray, _SMALL, interpolation=cv2.INTER_AREA).astype(np.float32)


def frame_difference(a, b) -> float:
    """Mean absolute difference between two frames (0 = identical, 255 = opposite)."""
    return float(np.mean(np.abs(_signature(a) - _signature(b))))


class FrameDeduper:
    """Decides whether a sampled frame is worth analysing."""

    def __init__(self, threshold: float = FRAME_DIFF_THRESHOLD,
                 max_skip_run: int = MAX_SKIP_RUN):
        self.threshold = threshold
        self.max_skip_run = max_skip_run
        self._last_kept: Optional[np.ndarray] = None
        self._skip_run = 0

    def should_keep(self, image) -> bool:
        sig = _signature(image)
        if self._last_kept is None:
            keep = True
        else:
            changed = float(np.mean(np.abs(sig - self._last_kept))) >= self.threshold
            keep = changed or self._skip_run >= self.max_skip_run
        if keep:
            self._last_kept, self._skip_run = sig, 0
        else:
            self._skip_run += 1
        return keep


def extract_frames_with_stats(video_path, output_dir, start_time,
                              deduplicate: bool = True,
                              max_frames: Optional[int] = None):
    """Returns (frames_to_analyse, stats)."""

    os.makedirs(output_dir, exist_ok=True)
    max_frames = MAX_FRAMES if max_frames is None else max_frames

    if FRAME_INTERVAL <= 0:
        raise ValueError("FRAME_INTERVAL_SECONDS must be positive")
    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise ValueError("Unable to open uploaded video")

    fps = cap.get(cv2.CAP_PROP_FPS)

    if not fps or fps <= 0:
        cap.release()
        raise ValueError("Invalid video FPS")

    duration = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) / fps

    deduper = FrameDeduper() if deduplicate else None
    kept, sampled = [], 0
    elapsed_seconds = 0

    try:
        while elapsed_seconds < duration and (max_frames <= 0 or sampled < max_frames):

            cap.set(cv2.CAP_PROP_POS_MSEC, elapsed_seconds * 1000)
            success, frame = cap.read()
            if not success:
                break

            sampled += 1

            if deduper is None or deduper.should_keep(frame):
                image_path = os.path.join(output_dir, f"frame_{sampled:04d}.jpg")
                if not cv2.imwrite(image_path, frame):
                    raise IOError(f"Cannot write {image_path}")
                kept.append({
                    "frame_number": sampled,
                    "elapsed_seconds": elapsed_seconds,
                    "timestamp": start_time + timedelta(seconds=elapsed_seconds),
                    "image_path": image_path,
                })

            elapsed_seconds += FRAME_INTERVAL
    finally:
        cap.release()

    stats = {
        "duration_seconds": duration,
        "last_sample_seconds": (sampled - 1) * FRAME_INTERVAL if sampled else None,
        "truncated": elapsed_seconds < duration,
        "sampled_frames": sampled,
        "analysed_frames": len(kept),
        "skipped_duplicates": sampled - len(kept),
    }
    return kept, stats


def extract_frames(video_path, output_dir, start_time):
    """Backwards-compatible wrapper returning only the frames."""
    frames, _ = extract_frames_with_stats(video_path, output_dir, start_time)
    return frames
