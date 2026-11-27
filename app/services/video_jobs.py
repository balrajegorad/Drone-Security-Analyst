"""Single-process prototype queue. Job state is intentionally in memory."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from datetime import datetime, timezone
from copy import deepcopy
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat()


class VideoJobs:
    def __init__(self):
        self.lock = Lock()
        self.jobs = {}
        self.executor = ThreadPoolExecutor(max_workers=1)

    def update(self, job_id, **fields):
        with self.lock:
            self.jobs[job_id].update(fields)

    def get(self, job_id):
        with self.lock:
            return deepcopy(self.jobs.get(job_id))

    def submit(self, work):
        job_id = str(uuid4())
        with self.lock:
            self.jobs[job_id] = dict(job_id=job_id, status='queued', created_at=now(), processed_frames=0, total_frames=None)
        def run():
            self.update(job_id, status='running', started_at=now())
            try:
                result = work(lambda **fields: self.update(job_id, **fields))
                self.update(job_id, status='completed', result=result, finished_at=now())
            except Exception as exc:
                self.update(job_id, status='failed', error=str(exc), finished_at=now())
        self.executor.submit(run)
        return job_id


jobs = VideoJobs()
