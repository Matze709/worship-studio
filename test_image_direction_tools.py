import unittest
from image_direction_tools import plan_image_choices,effective_direction

class ImageDirectionTests(unittest.TestCase):
    def test_existing_plan_images(self):
        image={'kind':'image','title':'Weihnachten','path':'/media/christmas.jpg'}
        other={'kind':'image','title':'Stern','path':'/media/star.png'}
        rows=[{'kind':'heading','title':'Lieder'},image,
              {'kind':'combination','visual':other,'content':{'kind':'note','title':'Text'}},
              dict(image),{'kind':'image','title':'Fehlt','path':''}]
        self.assertEqual(plan_image_choices(rows),[('02 · Weihnachten','/media/christmas.jpg'),('03 · Stern','/media/star.png')])
        self.assertEqual(plan_image_choices([]),[])
    def test_inheritance_and_overrides(self):
        mapping={'0':'/media/christmas.jpg','2':'','4':':lyrics:','6':':black:','8':'/media/star.png'}
        self.assertEqual(effective_direction({},0),'')
        self.assertEqual(effective_direction(mapping,3),'/media/christmas.jpg')
        self.assertEqual(effective_direction(mapping,5),':lyrics:')
        self.assertEqual(effective_direction(mapping,7),':black:')
        self.assertEqual(effective_direction(mapping,9),'/media/star.png')
