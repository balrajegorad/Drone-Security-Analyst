"""Run the (slow, network-bound) VLM on many frames concurrently.

VLM calls are I/O-bound, so a small thread pool gives near-linear speed-up. Results
come back IN ORDER because entity memory and the rules engine are order-sensitive
(a vehicle must be seen arriving before it can be seen leaving). One bad frame never
sinks the batch.
"""

from app.config import VLM_CONCURRENCY
from concurrent.futures import ThreadPoolExecutor
from typing import Callable




def iter_analyses(frames: list[dict], analyze: Callable[[str], dict],
                         max_workers: int = VLM_CONCURRENCY):
    """-> list of (frame, analysis | None, error | None), same order as `frames`."""

    def run(frame):
        try:
            return frame, analyze(frame["image_path"]), None
        except Exception as error:  # isolated per frame
            return frame, None, str(error)

    if not frames:
        return

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        yield from pool.map(run, frames)


def analyze_concurrently(frames, analyze, max_workers=VLM_CONCURRENCY):
    return list(iter_analyses(frames, analyze, max_workers))
