import json
import unittest
from output_layouts import clock_layout,clock_layouts,clock_visual_signature,clock_position

class OutputLayoutTests(unittest.TestCase):
    def test_independent_layouts_and_roundtrip(self):
        cfg={'output_layouts':{'Beamer':{'enabled':False},'Stage':{'enabled':True,'x':.2,'y':.9,'size':64,'color':'#FFCC00','seconds':True,'auto_open':True}}}
        layouts=clock_layouts(cfg,['Beamer','Stage','Foyer'])
        self.assertFalse(layouts['Beamer']['enabled'])
        self.assertTrue(layouts['Stage']['enabled'])
        self.assertEqual(layouts['Stage']['size'],64)
        self.assertFalse(layouts['Foyer']['enabled'])
        self.assertEqual(clock_layouts(json.loads(json.dumps({'output_layouts':layouts})),layouts),layouts)
        self.assertNotEqual(clock_visual_signature(layouts['Beamer']),clock_visual_signature(layouts['Stage']))
        self.assertEqual(clock_visual_signature({'enabled':True}),clock_visual_signature({'enabled':True,'auto_open':True}))
    def test_transparent_default_and_legacy_migration(self):
        self.assertFalse(clock_layout()['background'])
        old={'enabled':True,'background':True,'x':.2,'size':64,'color':'#FFCC00'}
        migrated=clock_layouts({'output_layouts':{'Stage':old}},['Stage'])['Stage']
        self.assertFalse(migrated['background'])
        self.assertEqual((migrated['x'],migrated['size'],migrated['color']),(.2,64,'#FFCC00'))
        explicit=clock_layout(dict(migrated,background=True))
        self.assertTrue(clock_layouts({'output_layouts':{'Stage':explicit}},['Stage'])['Stage']['background'])
        self.assertFalse(clock_layouts({'output_layouts':{'Stage':migrated}},['Stage'])['Stage']['background'])
    def test_invalid_values_and_bounds(self):
        layout=clock_layout({'enabled':'false','x':-5,'y':4,'size':900,'color':'bad'})
        self.assertFalse(layout['enabled'])
        self.assertEqual((layout['x'],layout['y'],layout['size'],layout['color']),(0,1,180,'#FFFFFF'))
        self.assertEqual(clock_position(layout,(0,0,960,540),100,50),(50,515))
        self.assertEqual(clock_layout({'size':'nan'})['size'],42)
    def test_clock_position_scales(self):
        layout=clock_layout({'x':.25,'y':.75})
        self.assertEqual(clock_position(layout,(0,0,960,540),100,50),(240,405))
        self.assertEqual(clock_position(layout,(0,0,1920,1080),200,100),(480,810))
    def test_clock_survives_black_and_image(self):
        import tkinter as tk
        from studio_ui import SlideSurface
        from PIL import Image
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('640x480')
            surface=SlideSurface(root);surface.pack(fill='both',expand=True)
            root.update_idletasks()
            surface.set_output_clock({'enabled':True})
            self.assertTrue(surface.find_withtag('output-clock'))
            self.assertEqual([surface.type(i) for i in surface.find_withtag('output-clock')],['text'])
            surface.set_output_clock({'enabled':True,'background':True})
            self.assertEqual([surface.type(i) for i in surface.find_withtag('output-clock')],['rectangle','text'])
            surface.set_output_clock({'enabled':True})
            surface.clear()
            self.assertTrue(surface.find_withtag('output-clock'))
            surface.image_slide(Image.new('RGB',(960,540)))
            self.assertTrue(surface.find_withtag('output-clock'))
            surface.set_output_clock({'enabled':False})
            self.assertFalse(surface.find_withtag('output-clock'))
            self.assertIsNone(surface.clock_job)
        finally:root.destroy()
