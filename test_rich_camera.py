import json
import unittest
from rich_notes import normalize_runs
from camera_tools import camera_source,camera_poll_delay,configure_camera_capture,fit_camera_frame

class RichCameraTests(unittest.TestCase):
    def test_note_weight_buttons_handle_whole_note_and_mixed_selection(self):
        import operator
        from unittest.mock import Mock
        from rich_notes import note_weight_selection
        text=Mock();selection=[]
        text.tag_ranges.side_effect=lambda tag:tuple(selection) if tag=='sel' else {'b1':(1,4),'b2':(4,6),'normal':(0,1,6,9)}[tag]
        styles={'b1':{'bold':True},'b2':{'bold':True},'normal':{'bold':False}}
        # Integer indexes model a Tk text interval in this headless test.
        def index(value):return {'1.0':0,'end-1c':9}.get(value,value)
        text.compare.side_effect=lambda a,op,b:{'<':operator.lt,'>':operator.gt}[op](index(a),index(b))
        text.count.side_effect=lambda a,b,*args:(index(b)-index(a),)
        for bounds,expected in (([],'Gemischt'),([1,6],'Fett'),([6,9],'Normal'),([0,2],'Gemischt'),([3,5],'Fett')):
            selection[:]=bounds
            self.assertEqual(note_weight_selection(text,styles),expected)

    def test_camera_library_available(self):
        import sys
        if sys.platform in ('win32','darwin'):
            from cv2_enumerate_cameras import enumerate_cameras
            self.assertTrue(callable(enumerate_cameras))
    def test_runs(self):
        runs=normalize_runs([{'text':'Hallo ','bold':True,'size':48},{'text':'Welt','bold':True,'size':48},{'text':'\nNächste Zeile','strike':True,'size':32}])
        self.assertEqual(len(runs),2)
        self.assertEqual(runs[0]['text'],'Hallo Welt')
        self.assertTrue(runs[0]['bold'])
        self.assertTrue(runs[1]['strike'])
        self.assertEqual(runs[1]['size'],32)
        self.assertEqual(normalize_runs(json.loads(json.dumps(runs))),runs)
        self.assertEqual(normalize_runs(None,'Alt')[0]['text'],'Alt')
    def test_underline_runs_preserved(self):
        runs=normalize_runs([{'text':'Unterstrichen','underline':True},{'text':' normal'},{'text':' kursiv','italic':True,'underline':True}])
        self.assertEqual(len(runs),3)
        self.assertTrue(runs[0]['underline'])
        self.assertFalse(runs[1]['underline'])
        self.assertTrue(runs[2]['italic'])
        self.assertEqual(normalize_runs(json.loads(json.dumps(runs))),runs)
    def test_camera_remapping(self):
        saved={'name':'USB Camera','path':'device-a','index':0,'backend':700}
        devices=[dict(saved,index=3),dict(saved,path='device-b',index=0)]
        self.assertEqual(camera_source(saved,devices),(3,700))
        with self.assertRaises(ValueError):camera_source(saved,devices[1:])
        self.assertEqual(camera_source(0),(0,None))
        self.assertEqual(camera_source('rtsp://example.invalid'),('rtsp://example.invalid',None))
        with self.assertRaises(ValueError):camera_source(dict(saved,path=''),devices)

    def test_camera_poll_accounts_for_rendering_time(self):
        self.assertEqual(camera_poll_delay(0,True),33)
        self.assertEqual(camera_poll_delay(12,True),21)
        self.assertEqual(camera_poll_delay(80,True),1)
        self.assertEqual(camera_poll_delay(0,False),8)

    def test_capture_preferences_are_best_effort(self):
        from types import SimpleNamespace
        from unittest.mock import Mock,call
        cv2=SimpleNamespace(CAP_PROP_BUFFERSIZE=38,CAP_PROP_FPS=5)
        cap=Mock()
        configure_camera_capture(cap,cv2,0)
        self.assertEqual(cap.set.call_args_list,[call(38,1),call(5,30)])
        cap.reset_mock()
        configure_camera_capture(cap,cv2,'rtsp://example.invalid')
        cap.set.assert_called_once_with(38,1)
        cap.set.side_effect=RuntimeError('unsupported')
        configure_camera_capture(cap,cv2,0)

    def test_fast_camera_resize_preserves_aspect_and_small_frames(self):
        from PIL import Image
        image=Image.new('RGB',(1920,1080),'red')
        self.assertEqual(fit_camera_frame(image,(640,480)).size,(640,360))
        self.assertIs(fit_camera_frame(image,(2560,1440)),image)
        self.assertEqual(image.size,(1920,1080))

    def test_camera_frame_updates_only_image(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from studio_ui import SlideSurface
        frame=object()
        surface=SimpleNamespace(mode='text',camera_image=False,image_item=1,
                                draw=Mock(),winfo_ismapped=lambda:True,update_camera_image=Mock())
        SlideSurface.camera_frame(surface,frame)
        surface.draw.assert_called_once()
        self.assertEqual(surface.mode,'image')
        self.assertIs(surface.original,frame)
        second=object()
        SlideSurface.camera_frame(surface,second)
        surface.draw.assert_called_once()
        surface.update_camera_image.assert_called_once()
        self.assertIs(surface.original,second)
        surface.winfo_ismapped=lambda:False
        SlideSurface.camera_frame(surface,frame)
        surface.update_camera_image.assert_called_once()
        self.assertIs(surface.original,frame)

    def test_reuse_tk_photo_only_if_dimensions_match(self):
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from PIL import Image
        from studio_ui import SlideSurface
        photo=Mock();photo.width.return_value=640;photo.height.return_value=360
        surface=SimpleNamespace(photo=photo,itemconfigure=Mock())
        frame=Image.new('RGB',(640,360))
        with patch('PIL.ImageTk.PhotoImage') as create:
            SlideSurface.update_frame_photo(surface,7,frame)
            photo.paste.assert_called_once_with(frame)
            create.assert_not_called()
            surface.itemconfigure.assert_not_called()
            larger=Image.new('RGB',(800,450))
            SlideSurface.update_frame_photo(surface,7,larger)
            create.assert_called_once_with(larger,master=surface)
            surface.itemconfigure.assert_called_once_with(7,image=create.return_value)

    def test_live_camera_canvas_keeps_clock_and_image_items(self):
        import tkinter as tk
        from PIL import Image
        from gui_test_tools import mapped_surface
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            surface=mapped_surface(root)
            surface.set_output_clock({'enabled':True})
            surface.camera_frame(Image.new('RGB',(640,360),'red'))
            items=surface.find_all();photo=surface.photo
            self.assertTrue(surface.find_withtag('output-clock'))
            frame=Image.new('RGB',(640,360),'blue')
            surface.camera_frame(frame)
            self.assertEqual(surface.find_all(),items)
            self.assertIs(surface.photo,photo)
            self.assertEqual(root.tk.call(str(photo),'get',0,0),(0,0,255))
            self.assertIs(surface.original,frame)
            # A normal photo switches back to the high-quality still-image path.
            surface.image_slide(frame)
            self.assertFalse(surface.camera_image)
            surface.camera_frame(frame)
            self.assertTrue(surface.camera_image)
            # The same persistent photo update also works with a text overlay.
            surface.combination_slide(frame,'overlay',50,False,'','Text','#000000',
                                      '#ffffff','Arial',32,'note',transparency=70)
            photo=surface.photo;items=surface.find_all()
            surface.combination_frame(Image.new('RGB',(640,360),'green'))
            self.assertEqual(surface.find_all(),items)
            self.assertIs(surface.photo,photo)
            self.assertTrue(surface.find_withtag('output-clock'))
        finally:root.destroy()
