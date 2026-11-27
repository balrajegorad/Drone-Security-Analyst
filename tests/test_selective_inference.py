import unittest
from app.services.selective_inference import KeyframePolicy, detector_analysis

def evidence(track=1, confidence=.9, box=None):
    return {'status':'ok','objects':[{'track_id':track,'confidence':confidence,'object_type':'person','bbox_2d':box or [10,10,100,100]}]}

class Tests(unittest.TestCase):
    def test_refresh(self):
        p=KeyframePolicy([],10)
        self.assertIsNotNone(p.decide(evidence(),0)); p.mark_success(0)
        self.assertIsNone(p.decide(evidence(),2))
        self.assertEqual(p.decide(evidence(),10),'periodic_refresh')
    def test_fallback(self):
        p=KeyframePolicy([])
        for e in [None, {'status':'error'}, {'status':'ok','objects':[]}, evidence(confidence=.2), evidence(track=None)]:
            self.assertIsNotNone(p.decide(e,0))
    def test_zone_and_track(self):
        p=KeyframePolicy([{'name':'gate','box':[0,0,200,200]}]); p.decide(evidence(),0); p.mark_success(0)
        self.assertIsNotNone(p.decide(evidence(box=[300,300,400,400]),2))
        self.assertIsNotNone(p.decide(evidence(track=2),3))
    def test_no_invented_attributes(self):
        a=detector_analysis(evidence()); self.assertEqual(a['lighting'],'uncertain'); self.assertEqual(a['objects'][0]['attributes']['color'],'')
