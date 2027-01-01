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
        self.assertFalse(layouts['Stage']['auto_open'])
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
        self.assertFalse(explicit['background'])
        self.assertFalse(clock_layouts({'output_layouts':{'Stage':dict(migrated,background=True)}},['Stage'])['Stage']['background'])
        self.assertEqual(clock_visual_signature(dict(migrated,background=True)),clock_visual_signature(migrated))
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
            self.assertEqual([surface.type(i) for i in surface.find_withtag('output-clock')],['text'])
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

    def test_legacy_seconds_are_removed_without_losing_clock_settings(self):
        old={'enabled':True,'seconds':True,'x':.17,'y':.42,'size':31,'color':'#FFCC00','background_version':1,'auto_open':True}
        layout=clock_layout(old)
        self.assertNotIn('seconds',layout)
        self.assertEqual({key:layout[key] for key in old if key!='seconds'},
                         {key:(False if key=='auto_open' else val) for key,val in old.items() if key!='seconds'})
        self.assertEqual(clock_visual_signature(old),clock_visual_signature(dict(old,seconds=False)))

    def test_clock_font_sizes_include_custom_values_and_validate_input(self):
        from output_layouts import clock_size_options,parse_clock_size
        options=clock_size_options(31)
        self.assertEqual(options,sorted(set(options)))
        self.assertIn(31,options)
        self.assertIn(42,options)
        self.assertEqual((options[0],options[-1]),(12,180))
        for value in ('12','31','180',' 48 '):
            self.assertEqual(parse_clock_size(value),int(value))
        for value in ('','0','11','181','30.5','abc','nan','-1'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                parse_clock_size(value)

    def test_clock_renderer_and_editor_frame_are_separate(self):
        from datetime import datetime
        from unittest.mock import Mock,patch
        from output_layouts import draw_clock,draw_clock_editor
        layout=clock_layout({'enabled':True,'seconds':True,'size':30})
        canvas=Mock()
        now=datetime(2026,12,25,23,59,48)
        with patch('tkinter.font.Font') as font:
            font.return_value.measure.return_value=80
            font.return_value.metrics.return_value=32
            bounds=draw_clock(canvas,layout,(0,0,960,540),now)
            self.assertEqual(canvas.create_text.call_args.kwargs['text'],'23:59')
            canvas.create_rectangle.assert_not_called()
            self.assertIsNotNone(bounds)
            canvas.reset_mock()
            self.assertEqual(draw_clock_editor(canvas,layout,(0,0,960,540),now),bounds)
            self.assertEqual(canvas.create_rectangle.call_args.args,bounds)
            self.assertEqual(canvas.create_rectangle.call_args.kwargs['tags'],('clock-editor-frame',))
            self.assertEqual(canvas.create_rectangle.call_args.kwargs['fill'],'')
            self.assertEqual(canvas.create_text.call_args.kwargs['tags'],('output-clock',))
            canvas.reset_mock()
            draw_clock(canvas,dict(layout,background=True),(0,0,960,540),now)
            canvas.create_rectangle.assert_not_called()
            canvas.create_text.assert_called_once()
            canvas.reset_mock()
            self.assertIsNone(draw_clock_editor(canvas,dict(layout,enabled=False),(0,0,960,540),now))
            canvas.create_rectangle.assert_not_called()
            canvas.create_text.assert_not_called()
            canvas.delete.assert_any_call('clock-editor-frame')

    def test_drag_only_inside_frame_without_jump_and_clamped_to_slide(self):
        from output_layouts import clock_drag_offset,clock_drag_position
        rect=(20,40,960,540)
        bounds=(450,285,550,335)
        self.assertIsNone(clock_drag_offset(None,490,300))
        self.assertIsNone(clock_drag_offset(bounds,250,250))
        offset=clock_drag_offset(bounds,490,300)
        self.assertEqual(offset,(-10,-10))
        self.assertEqual(clock_drag_position(rect,bounds,offset,490,300),(.5,.5))
        self.assertEqual(clock_drag_position(rect,bounds,offset,730,435),(.75,.75))
        self.assertEqual(clock_drag_position(rect,bounds,offset,-100,-100),(50/960,25/540))
        self.assertEqual(clock_drag_position(rect,bounds,offset,2000,2000),(910/960,515/540))
        self.assertIsNone(clock_drag_position(rect,bounds,None,400,300))


class ClockLayoutFormTests(unittest.TestCase):
    """Exercise the actual layout dialog callbacks without a display."""

    def setUp(self):
        from contextlib import ExitStack
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from output_layouts import open_clock_layout_dialog
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.widgets=[];self.jobs={}
        owner=self
        class Variable:
            def __init__(self,master=None,value=''):self.value=value;self.traces=[]
            def set(self,value):
                self.value=value
                for fn in self.traces:fn()
            def get(self):return self.value
            def trace_add(self,mode,fn):self.traces.append(fn)
        class Widget:
            def __init__(self,master=None,**kw):
                self.kind=type(self).__name__;self.kw=kw;self.callbacks={}
                owner.widgets.append(self)
            def __getattr__(self,key):return lambda *args,**kw:None
            def configure(self,**kw):self.kw.update(kw)
            def bind(self,event,fn,**kw):self.callbacks[event]=fn
            def winfo_width(self):return 960
            def winfo_height(self):return 540
            def get(self):return self.kw['textvariable'].get()
            def set(self,value):self.kw['textvariable'].set(value)
            def invoke(self):return self.kw['command']()
            def after(self,delay,fn):
                job=object();owner.jobs[job]=fn;return job
            def after_cancel(self,job):owner.jobs.pop(job,None)
            def destroy(self):self.callbacks['<Destroy>'](SimpleNamespace(widget=self))
        class OutputTabs(Widget):
            def __init__(self,parent,variable,options,command,p):
                super().__init__(parent,textvariable=variable,values=[v for v,_ in options],command=command)
            def choose(self,index):
                self.set(self.kw['values'][index]);self.invoke()
        stack.enter_context(patch('workspace_style.OutputTabs',OutputTabs))
        classes={name:type(name,(Widget,),{}) for name in ('Frame','Button','Label','Combobox','Checkbutton','Scale')}
        stack.enter_context(patch.multiple('tkinter.ttk',**classes))
        stack.enter_context(patch.multiple('tkinter',StringVar=Variable,BooleanVar=Variable,Canvas=type('Canvas',(Widget,),{})))
        def render(canvas,layout,rect):
            if not layout['enabled']:return None
            cx,cy=clock_position(layout,rect,100,50)
            return cx-50,cy-25,cx+50,cy+25
        self.draw=stack.enter_context(patch('output_layouts.draw_clock_editor',side_effect=render))
        self.app=Mock()
        self.app.cfg={'output_layouts':{'Beamer':{'enabled':True,'x':.5,'y':.5,'size':31,'seconds':True},'Stage':{'enabled':True,'x':.25,'y':.75,'size':64,'background':True,'background_version':1}}}
        self.app.output_profiles=[{'id':'Beamer','name':'Beamer'},{'id':'Stage','name':'Stage'}]
        self.app.output_format_size.return_value=(960,540)
        self.app.bg.get.return_value='#000000';self.app.fg.get.return_value='#FFFFFF'
        self.app.dialog_window.side_effect=lambda *a,**kw:Widget()
        self.app.guarded.side_effect=lambda fn:fn()
        open_clock_layout_dialog(self.app)
        self.canvas=self.widget('Canvas')
        self.size=self.widget('Combobox')
        self.scope=self.widget('OutputTabs')

    def widget(self,kind,predicate=lambda w:True):
        return next(w for w in self.widgets if w.kind==kind and predicate(w))

    def click(self,name):
        self.widget('Button',lambda w:w.kw.get('text')==name).invoke()

    def switch(self,name):
        self.scope.choose(self.scope.kw['values'].index(name))

    def pointer(self,event,x,y):
        from types import SimpleNamespace
        self.canvas.callbacks[event](SimpleNamespace(x=x,y=y))

    def test_removed_controls_and_dropdown_sizes_saved_per_output(self):
        texts=[w.kw.get('text','') for w in self.widgets]
        self.assertNotIn('Sekunden anzeigen',texts)
        self.assertNotIn('Schwarzen Hintergrund anzeigen',texts)
        self.assertFalse(any('Beim Programmstart öffnen' in text for text in texts))
        self.assertFalse(any('Manuelle Fenster bleiben geschlossen' in text for text in texts))
        self.assertFalse(any('Lied-Einstellungen' in text for text in texts))
        self.assertEqual(self.app.dialog_window.call_args.args[1],'Uhrzeit je Ausgabe gestalten.')
        self.assertNotIn('Horizontal',texts)
        self.assertNotIn('Vertikal',texts)
        self.assertFalse(any(w.kind=='Scale' for w in self.widgets))
        self.assertEqual(self.size.kw['state'],'readonly')
        from font_size_controls import font_size_options
        self.size.kw['postcommand']()
        self.assertEqual(self.size.kw['values'],font_size_options(12,180,31))
        self.assertEqual(int(self.size.get()),31)
        self.size.set('48')
        self.switch('Stage')
        self.assertEqual(int(self.size.get()),64)
        self.size.kw['postcommand']()
        self.assertIn(64,self.size.kw['values'])
        self.assertNotIn(31,self.size.kw['values'])
        self.size.set('55')
        self.switch('Beamer')
        self.assertEqual(int(self.size.get()),48)
        self.click('Speichern')
        saved=self.app.save_output_layouts.call_args.args[0]
        self.assertEqual((saved['Beamer']['size'],saved['Stage']['size']),(48,55))
        self.assertNotIn('seconds',saved['Beamer'])
        self.assertFalse(saved['Stage']['background'])
        self.assertEqual((saved['Stage']['x'],saved['Stage']['y']),(.25,.75))
        self.assertFalse(self.jobs)

    def test_invalid_size_blocks_save_and_switch_without_mutating_previous_preview(self):
        self.size.set('')
        self.assertEqual(self.draw.call_args.args[1]['size'],31)
        self.switch('Stage')
        self.assertEqual(self.scope.get(),'Beamer')
        self.click('Speichern')
        self.app.save_output_layouts.assert_not_called()
        self.assertTrue(any('12 bis 180 px' in str(w.kw['textvariable'].get())
                            for w in self.widgets if w.kind=='Label' and 'textvariable' in w.kw))
        self.click('Zurücksetzen')
        self.assertEqual(int(self.size.get()),42)
        self.click('Abbrechen')
        self.app.save_output_layouts.assert_not_called()

    def test_drag_only_via_clock_and_keep_position_on_output_switch(self):
        self.pointer('<Button-1>',30,30)
        self.pointer('<B1-Motion>',300,200)
        self.pointer('<ButtonRelease-1>',300,200)
        self.assertEqual(self.draw.call_args.args[1]['x'],.5)
        self.pointer('<Button-1>',470,260)
        self.pointer('<B1-Motion>',710,395)
        self.pointer('<ButtonRelease-1>',710,395)
        self.assertEqual((self.draw.call_args.args[1]['x'],self.draw.call_args.args[1]['y']),(.75,.75))
        self.switch('Stage')
        self.switch('Beamer')
        self.click('Speichern')
        saved=self.app.save_output_layouts.call_args.args[0]
        self.assertEqual((saved['Beamer']['x'],saved['Beamer']['y']),(.75,.75))
        self.assertEqual((saved['Stage']['x'],saved['Stage']['y']),(.25,.75))
