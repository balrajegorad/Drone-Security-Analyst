import unittest
from app.services.capture_context import parse_capture_start, capture_flags

class CaptureTests(unittest.TestCase):
    def test_unknown(self):
        self.assertIsNone(capture_flags(None, 90, 'dark')['capture_timestamp'])
        self.assertFalse(capture_flags(None, 90, 'dark')['capture_time_known'])
    def test_midnight(self):
        start = parse_capture_start('2026-11-27T23:59:30+05:30')
        self.assertEqual(capture_flags(start, 60, 'dark')['capture_timestamp'], '2026-11-28T00:00:30+05:30')
    def test_naive(self):
        with self.assertRaises(ValueError):
            parse_capture_start('2026-11-27T23:59:30')
