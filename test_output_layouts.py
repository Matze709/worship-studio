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
    def test_shared_next_slide_layout_and_text(self):
        from output_layouts import next_slide_layout,next_slide_payload,next_slide_text
        slides=[('Vers 1','Aktuell'),('Refrain','Erste Zeile\nZweite Zeile')]
        layout=next_slide_layout({'x':.25,'y':.8,'size':36,'color':'#FFCC00','background':True,'background_color':'#123456'})
        self.assertEqual(next_slide_layout(json.loads(json.dumps(layout))),layout)
        footer=next_slide_payload(slides,0,layout)
        self.assertEqual(next_slide_text(footer),'Erste Zeile')
        self.assertEqual(footer['body'],'Erste Zeile')
        self.assertNotIn('heading',footer)
        legacy=dict(heading='Refrain',body='\n  Erste Zeile\nZweite Zeile',layout=dict(layout,full_text=True))
        self.assertEqual(next_slide_text(legacy),'Erste Zeile')
        self.assertNotIn('full_text',next_slide_layout({'full_text':True}))
        self.assertEqual(next_slide_text(dict(footer,layout=dict(layout,enabled=False))),'')
        self.assertEqual(next_slide_payload(slides,1,layout),'')
        self.assertEqual(next_slide_payload([('Vers 1','Jetzt'),('Vers 2','\n ')],0,layout),'')
        self.assertEqual(next_slide_text({'heading':'Vers 2','body':'\n '}),'')
        self.assertEqual(next_slide_layout({'x':-1,'y':2,'size':999,'color':'bad'})['size'],90)
    def test_next_slide_payload_same_for_all_outputs(self):
        from unittest.mock import Mock
        from app import App
        a=Mock()
        a.cfg={'next_slide_layout':{'enabled':True,'size':32}}
        a.headers={}
        a.override.get.return_value='Aus'
        a.font.get.return_value='Arial'
        a.slide_size.return_value=48
        a.slides=[('Vers 1','Aktuell'),('Vers 2','Weiter\nNoch eine Zeile')]
        payloads=[App.slide_payload(a,{'kind':'song'},'Vers 1','Aktuell','#000000','#FFFFFF',n,0)
                  for n in ('Beamer','Stage','Foyer')]
        self.assertEqual(payloads[0],payloads[1])
        self.assertEqual(payloads[1],payloads[2])
        self.assertEqual(payloads[0][-1]['layout']['size'],32)
        self.assertEqual(App.slide_payload(a,{'kind':'note'},'','Notiz','#000000','#FFFFFF','Stage',0)[-1],'')
    def test_next_slide_canvas_visibility(self):
        import tkinter as tk
        from output_layouts import next_slide_payload
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            surface=mapped_surface(root)
            slides=[('Vers 1','Aktuell'),('Vers 2','Weiter\nNoch eine Zeile')]
            footer=next_slide_payload(slides,0,{'background':True,'background_color':'#123456'})
            surface.text_slide('Vers 1','Aktuell','#000000','#FFFFFF',footer=footer)
            items=surface.find_withtag('next-slide-preview')
            self.assertTrue(items)
            self.assertEqual(surface.itemcget(items[0],'fill'),'#123456')
            self.assertEqual([surface.itemcget(i,'text') for i in items if surface.type(i)=='text'],['Weiter'])
            # Long source lines still occupy only one visual line.
            long_line='Eine längere Textzeile '*15
            long_footer=next_slide_payload([('Vers 1','Aktuell'),('Vers 2',long_line+'\nNicht anzeigen')],0,{'size':90})
            surface.text_slide('Vers 1','Aktuell','#000000','#FFFFFF',footer=long_footer)
            lines=[surface.itemcget(i,'text') for i in surface.find_withtag('next-slide-preview') if surface.type(i)=='text']
            self.assertEqual(len(lines),1)
            self.assertNotIn('Nicht anzeigen',lines[0])
            self.assertTrue(long_line.startswith(lines[0].removesuffix('…')))
            surface.text_slide('Vers 1','Aktuell','#000000','#FFFFFF',footer=dict(footer,layout={'enabled':False}))
            self.assertFalse(surface.find_withtag('next-slide-preview'))
            surface.clear()
            self.assertFalse(surface.find_withtag('next-slide-preview'))
        finally:root.destroy()
    def test_clock_survives_black_and_image(self):
        import tkinter as tk
        from PIL import Image
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            surface=mapped_surface(root)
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


    def test_payload_and_clock_render_when_window_maps_after_preparation(self):
        import tkinter as tk
        from studio_ui import SlideSurface
        from gui_test_tools import wait_for_surface
        from output_layouts import next_slide_payload
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.withdraw()
            root.geometry('640x480')
            surface=SlideSurface(root,width=640,height=480)
            surface.pack(fill='both',expand=True)
            footer=next_slide_payload([('Vers 1','Jetzt'),('Vers 2','Weiter')],0,{})
            surface.text_slide('Vers 1','Jetzt','#000000','#FFFFFF',footer=footer)
            surface.set_output_clock({'enabled':True})
            root.deiconify()
            wait_for_surface(root,surface)
            self.assertTrue(surface.find_withtag('next-slide-preview'))
            self.assertTrue(surface.find_withtag('output-clock'))
            self.assertEqual(surface.payload[1],'Jetzt')
        finally:root.destroy()
