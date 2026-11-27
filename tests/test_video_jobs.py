import unittest
from threading import Event
from app.services.video_jobs import VideoJobs

class JobTests(unittest.TestCase):
    def test_queue_and_completion(self):
        jobs = VideoJobs()
        gate = Event()
        def work(progress):
            gate.wait(2)
            progress(processed_frames=2)
            return {'session_id': 1}
        first = jobs.submit(work)
        second = jobs.submit(lambda progress: {})
        self.assertEqual(jobs.get(second)['status'], 'queued')
        gate.set()
        jobs.executor.shutdown(wait=True)
        self.assertEqual(jobs.get(first)['status'], 'completed')
        self.assertEqual(jobs.get(first)['processed_frames'], 2)
        self.assertEqual(jobs.get(first)['result']['session_id'], 1)
        self.assertEqual(jobs.get(second)['status'], 'completed')
    def test_failure(self):
        jobs = VideoJobs()
        def fail(progress):
            raise ValueError('test failure')
        job = jobs.submit(fail)
        jobs.executor.shutdown(wait=True)
        self.assertEqual(jobs.get(job)['status'], 'failed')
        self.assertEqual(jobs.get(job)['error'], 'test failure')
        self.assertIsNone(jobs.get('missing'))
