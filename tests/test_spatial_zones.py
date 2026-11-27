import unittest
from app.services.spatial_zones import annotate, locate

class SpatialTests(unittest.TestCase):
    def test_inside(self):
        z = {'name':'Warehouse','box':[100,100,500,500],'restricted':True}
        self.assertEqual(annotate({'bbox_2d':[200,200,300,300]},[z])['object_zone'],'Warehouse')
        self.assertIsNone(locate([0,0,50,50],[z]))
        self.assertIsNone(locate([200,200,300,300],[z,z]))
        self.assertIsNone(locate([300,200,100,300],[z]))
        self.assertIsNone(locate(None,[z]))
        self.assertEqual(annotate({},[])['object_zone'],'Unknown')
