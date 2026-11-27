import unittest
from types import SimpleNamespace
from app.services.object_detector import normalize_detections

class Array(list):
    def tolist(self): return list(self)

class DetectorTest(unittest.TestCase):
    def test_normalization(self):
        boxes = SimpleNamespace(xyxy=Array([[10,20,100,80],[0,0,10,10]]), cls=Array([0,1]), conf=Array([.9,.8]), id=Array([7,8]))
        class Boxes(SimpleNamespace):
            def __len__(self): return 2
        result = SimpleNamespace(orig_shape=(100,200), boxes=Boxes(**vars(boxes)), names={0:'person',1:'chair'})
        self.assertEqual(normalize_detections(result), [{'object_type':'person','confidence':.9,'bbox_2d':[50,200,500,800],'track_id':7}])
        result.boxes.id = None
        self.assertIsNone(normalize_detections(result)[0]['track_id'])
    def test_empty(self):
        self.assertEqual(normalize_detections(SimpleNamespace(orig_shape=(100,200), boxes=None)), [])
