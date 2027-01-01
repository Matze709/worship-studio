import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

from PIL import Image
from countdown_layout import (DEFAULT_COUNTDOWN_LAYOUT, countdown_layout, validate_countdown_layout,
                              countdown_center, countdown_image, render_background)
from studio_ui import countdown_settings, StudioUI
from app import App


class CountdownLayoutTests(unittest.TestCase):
    def test_weight_icon_buttons_preserve_boolean_and_reset(self):
        import tkinter as tk
        from countdown_dialog import countdown_weight_buttons
        from workspace_style import palette
        root=tk.Tcl();bold=tk.BooleanVar(master=root,value=True)
        with patch('countdown_dialog.OutputTabs') as tabs:
            control,weight=countdown_weight_buttons(root,bold,palette('light'))
            self.assertEqual(tabs.call_args.kwargs['icons'],{'Normal':'text_normal','Fett':'text_bold'})
            self.assertEqual(weight.get(),'Fett')
            weight.set('Normal');tabs.call_args.args[3]()
            self.assertFalse(bold.get())
            bold.set(True);self.assertEqual(weight.get(),'Fett')
            cleanup=control.bind.call_args.args[1]
            cleanup(Mock(widget=control))
            bold.set(False);self.assertEqual(weight.get(),'Fett')

    def test_defaults_roundtrip_and_time_edit(self):
        self.assertEqual(countdown_layout(),DEFAULT_COUNTDOWN_LAYOUT)
        style=countdown_layout({'size':158,'x':22,'y':76,'bold':True,'color':'#FFCC00',
                                'image':'saved.png','fit':'contain','dim':25})
        self.assertEqual(countdown_layout(json.loads(json.dumps(style))),style)
        row={'kind':'countdown','title':'Start','seconds':300,'countdown_layout':style,'outputs':['Stage']}
        result=countdown_settings(row,'duration','00:01:00','')
        self.assertEqual(result['countdown_layout'],style)
        self.assertEqual(result['outputs'],['Stage'])
        self.assertEqual(result['seconds'],60)
        self.assertEqual(row['seconds'],300)

    def test_values_are_bounded_and_invalid_ui_input_rejected(self):
        style=countdown_layout({'x':-12,'y':101,'size':999,'dim':'NaN','fit':[],'color':'bad','font':5})
        self.assertEqual((style['x'],style['y'],style['size'],style['dim']), (0,100,300,0))
        self.assertEqual(style['fit'],'cover')
        self.assertEqual(style['color'],'')
        for raw in ({'x':-1},{'size':301},{'dim':'abc'},{'y':'nan'}):
            with self.assertRaises(ValueError):validate_countdown_layout(raw)
        self.assertEqual(validate_countdown_layout({'x':'40'})['x'],40)

    def test_position_scales_and_clamps_at_edges(self):
        style=countdown_layout({'x':25,'y':75})
        self.assertEqual(countdown_center((0,0,960,540),style,(100,60)),(240,405))
        self.assertEqual(countdown_center((10,20,480,270),style,(50,30)),(130,222.5))
        edge=countdown_center((0,0,960,540),countdown_layout({'x':0,'y':100}),(300,90))
        self.assertGreaterEqual(edge[0],150)
        self.assertLessEqual(edge[1],495)

    def test_background_fit_and_dimming(self):
        image=Image.new('RGBA',(100,100),'#FF0000')
        contain=render_background(image,(160,90),countdown_layout({'fit':'contain'}),'#0000FF')
        self.assertEqual(contain.getpixel((0,45)),(0,0,255))
        self.assertEqual(contain.getpixel((80,45)),(255,0,0))
        cover=render_background(image,(160,90),countdown_layout(), '#0000FF')
        self.assertEqual(cover.getpixel((0,45)),(255,0,0))
        stretch=render_background(image,(160,90),countdown_layout({'fit':'stretch','dim':100}), '#0000FF')
        self.assertEqual(stretch.getpixel((80,45)),(0,0,0))
        transparent=render_background(Image.new('RGBA',(20,20),(0,0,0,0)),(160,90),countdown_layout({'background':'#ABCDEF'}),'#000000')
        self.assertEqual(transparent.getpixel((80,45)),(171,205,239))

    def test_image_cache_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'background.png'
            Image.new('RGB',(800,450),'blue').save(file)
            style=countdown_layout({'image':str(file)})
            image=countdown_image(style)
            self.assertIs(image,countdown_image(style))
            file.unlink()
            with self.assertRaisesRegex(ValueError,'Countdown-Hintergrundbild'):countdown_image(style)

    def test_live_timer_preserves_snapshot_and_all_outputs(self):
        app=Mock();app.font.get.return_value='Arial'
        a,b,monitor=Mock(),Mock(),Mock()
        app.windows={'Beamer':(Mock(),a),'Stage':(Mock(),b)}
        app.live=monitor;app.live_output_id='Stage';app.monitor_output='Beamer'
        image=Image.new('RGB',(100,100),'red')
        style=countdown_layout({'x':30,'size':180,'color':'#FFAA00'})
        with patch('studio_ui.time.monotonic',return_value=10):
            StudioUI.start_timer(app,5,['Beamer','Stage'],'#000000','#FFFFFF',deadline=15,layout=style,image=image)
            args=('00:05','#000000','#FFFFFF','Arial',style,image)
            for view in (a,b,monitor):view.countdown_slide.assert_called_with(*args)
            tick=app.r.after.call_args.args[1]
        style['size']=20
        with patch('studio_ui.time.monotonic',return_value=15):tick()
        for view in (a,b,monitor):
            args=view.countdown_slide.call_args.args
            self.assertEqual(args[0],'00:00')
            self.assertEqual(args[4]['size'],180)
            self.assertIs(args[5],image)
        self.assertIsNone(app.timer_job)

    def test_corrupt_background_does_not_replace_live(self):
        app=Mock();app.close_pending=False
        row={'kind':'countdown','title':'Timer','seconds':30,
             'countdown_layout':{'image':'/missing-countdown-test.png'}}
        app.idx.return_value=0;app.rows=[row];app.parts.curselection.return_value=(0,)
        app.slides=[('','00:30')];app.row_outputs.return_value=['Beamer']
        app.colors.return_value=('#000000','#FFFFFF');app.output_screens.return_value={}
        App.go(app)
        app.window.assert_not_called();app.stop_timer.assert_not_called();app.start_timer.assert_not_called()
        self.assertIn('Countdown-Hintergrundbild',app.status.set.call_args.args[0])

    def test_go_prepares_background_and_routes_stage_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'background.png'
            Image.new('RGB',(100,50),'#123456').save(file)
            row={'kind':'countdown','title':'Timer','seconds':30,
                 'countdown_layout':{'image':str(file),'x':70,'size':135}}
            app=Mock();app.close_pending=False
            app.idx.return_value=0;app.rows=[row];app.parts.curselection.return_value=(0,)
            app.slides=[('','00:30')];app.row_outputs.return_value=['Stage']
            app.colors.return_value=('#000000','#FFFFFF');app.output_screens.return_value={}
            app.monitor_output='Beamer';app.targets=['Beamer','Stage']
            app.output_name.side_effect=lambda n:n;app.output_profiles=[{'id':'Stage','name':'Stage'}]
            app.windows={'Stage':(Mock(),Mock())};app.window.return_value=app.windows['Stage']
            app.font.get.return_value='Arial';app.countdown_deadline.return_value=40
            with patch('app.time.monotonic',return_value=10):App.go(app)
            self.assertEqual(app.live_output_id,'Stage')
            self.assertIs(app.live_countdown_row,row)
            args=app.live.countdown_slide.call_args.args
            self.assertEqual(args[:4],('00:30','#000000','#FFFFFF','Arial'))
            self.assertEqual(args[4]['x'],70);self.assertEqual(args[4]['size'],135)
            self.assertEqual(args[5].size,(100,50))
            app.windows['Stage'][1].countdown_slide.assert_called_once_with(*args)
            app.start_timer.assert_called_once_with(30,['Stage'],'#000000','#FFFFFF',
                                                     deadline=40,layout=args[4],image=args[5])
            app.live.image_slide.assert_not_called()

    def test_native_canvas_keeps_background_between_ticks(self):
        import tkinter as tk
        from gui_test_tools import mapped_surface
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            surface=mapped_surface(root)
            image=Image.new('RGB',(200,100),'red')
            style=countdown_layout({'x':75,'y':75,'size':130,'shadow':True})
            surface.countdown_slide('01:00','#000000','#FFFFFF','Arial',style,image)
            photo=surface.photo;ids=surface.find_withtag('countdown-background')
            self.assertIsNotNone(photo);self.assertEqual(len(ids),2)
            surface.countdown_slide('00:59','#000000','#FFFFFF','Arial',style,image)
            self.assertIs(surface.photo,photo)
            self.assertEqual(surface.find_withtag('countdown-background'),ids)
            text=surface.find_withtag('countdown-text')[-1]
            self.assertEqual(surface.itemcget(text,'text'),'00:59')
            x,y,w,h=surface.viewport_rects()[1];cx,cy=surface.coords(text)
            self.assertAlmostEqual(cx,x+w*.75,delta=4)
            self.assertAlmostEqual(cy,y+h*.75,delta=4)
        finally:root.destroy()
