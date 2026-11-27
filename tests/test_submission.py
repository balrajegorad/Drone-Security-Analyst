import unittest
from app.services.alert_service import SecurityEngine
from app.services.scenario_simulator import build_scenario
from app.schemas.event import FrameEvent, TelemetrySample
from datetime import datetime, timezone

class SubmissionTests(unittest.TestCase):
    def test_simulation(self):
        engine = SecurityEngine()
        for frame in build_scenario():
            engine.process_frame(frame)
        self.assertEqual(len(engine.alerts), 7)
    def test_text_review(self):
        t = datetime.now(timezone.utc)
        frame = FrameEvent(1,t,TelemetrySample(t,0,0,20,"Unknown"),"Dark scene",flags={"simulated_telemetry":True,"lighting":"dark","activities":["A guard standing near the gate"]})
        engine = SecurityEngine()
        result = engine.process_frame(frame)
        self.assertEqual([a.alert_type for a in result.alerts], ["dark_scene_text_review"])
        self.assertIsNone(result.alerts[0].entity_uid)
        self.assertEqual(len(engine.process_frame(frame).alerts),0)
    def test_negative(self):
        t = datetime.now(timezone.utc)
        frame = FrameEvent(1,t,TelemetrySample(t,0,0,20,"Unknown"),"Dark scene",flags={"simulated_telemetry":True,"lighting":"dark","activities":["No person visible"]})
        self.assertEqual(SecurityEngine().process_frame(frame).alerts,[])
