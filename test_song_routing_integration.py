"""Integration tests for the shared preview/live song routing, with and without Tk."""
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from app import App
from image_direction_tools import direction_content, NO_IMAGE
from output_layouts import next_slide_text
from output_profiles import load_outputs

class SongRoutingTests(unittest.TestCase):
    def make_app(self):
        a=Mock()
        a.cfg={'next_slide_layout':{'enabled':True}}
        a.output_profiles=load_outputs({})+[
            {'id':'foyer','name':'Foyer','default':True},
            {'id':'side','name':'Seitendisplay','default':True},
        ]
        a.targets={p['id']:Mock() for p in a.output_profiles}
        a.headers={}
        a.font.get.return_value='Arial'
        a.override.get.return_value='Aus'
        a.slide_size.return_value=48
        a.slides=[('Vers 1','Erster Text'),('Vers 2','Zweiter Text'),('Refrain','Letzter Text')]
        a.slide_payload=lambda *args:App.slide_payload(a,*args)
        a.image_direction=lambda *args:App.image_direction(a,*args)
        a.paint_song_output=lambda *args,**kw:App.paint_song_output(a,*args,**kw)
        a.behavior.get.return_value='Beibehalten'
        a.windows={}
        a.output_screens.return_value={}
        a.combo_image.side_effect=lambda visual:visual['path']
        def window(n,*args,**kw):
            if n not in a.windows:a.windows[n]=(Mock(),Mock())
            return a.windows[n]
        a.window.side_effect=window
        return a

    def test_all_five_modes_two_verses_and_next_text(self):
        a=self.make_app()
        row={'kind':'song','title':'Lied','image_direction':{'0':'first','1':'second','2':':black:'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics','Zusatz':'both','foyer':'black','side':'none'}}
        selected=list(a.targets)
        for index,path in [(0,'first'),(1,'second')]:
            head,body=a.slides[index]
            App.go_song(a,row,head,body,index,selected,'#101820','#FFFFFF')
            self.assertEqual(list(a.windows),['Beamer','Stage','Zusatz','foyer'])
            a.windows['Beamer'][1].image_slide.assert_called_with(path)
            lyric=a.windows['Stage'][1].text_slide.call_args.args
            self.assertEqual(lyric[1],body)
            self.assertIn(a.slides[index+1][1],next_slide_text(lyric[-1]))
            overlay=a.windows['Zusatz'][1].directed_slide.call_args.args
            self.assertEqual((overlay[0],overlay[1][1]),(path,body))
            self.assertEqual(overlay[1][-1],lyric[-1])
            a.windows['foyer'][1].clear.assert_called()
            self.assertEqual(a.parts.mark_live.call_args.args,(row,index))
        self.assertEqual(a.combo_image.call_count,2) # one decode per verse, shared across modes
        App.go_song(a,row,*a.slides[2],2,selected,'#101820','#FFFFFF')
        a.windows['Beamer'][1].clear.assert_called()
        a.windows['Zusatz'][1].clear.assert_called()
        self.assertEqual(next_slide_text(a.windows['Stage'][1].text_slide.call_args.args[-1]),'')
        self.assertNotIn('side',a.windows)

    def test_per_output_background_modes_for_live_and_explicit_picture(self):
        a=self.make_app()
        a.output_profiles[0]['background_mode']='text'
        a.output_profiles[1]['background_mode']='fill'
        row={'kind':'song','title':'Lied','song_background':'background.png'}
        App.go_song(a,row,*a.slides[0],0,['Beamer','Stage'],'#123456','#FF0000')
        beamer=a.windows['Beamer'][1].text_slide.call_args.args
        self.assertEqual(beamer[2:4],('#000000','#FFFFFF'))
        stage=a.windows['Stage'][1].directed_slide.call_args.args
        self.assertEqual(stage[0],'background.png')
        self.assertEqual(stage[1][-1]['output_background'],'fill')
        a.windows['Beamer'][1].reset_mock()
        row['image_direction']={'0':'chosen.png'}
        row['image_direction_outputs']={'Beamer':'images'}
        App.go_song(a,row,*a.slides[0],0,['Beamer','Stage'],'#123456','#FF0000')
        a.windows['Beamer'][1].image_slide.assert_called_once_with('chosen.png')

    def test_background_on_every_lyrics_output_and_preview(self):
        a=self.make_app()
        row={'kind':'song','title':'Lied','song':{'sections':[]},'song_background':'background.png'}
        a.rows=[row];a.idx.return_value=0;a.parts.curselection.return_value=(1,)
        a.colors.return_value=('#101820','#FFFFFF');a.monitor_output='Beamer'
        App.preview_slide(a)
        a.preview.directed_slide.assert_called_once()
        self.assertTrue(a.preview.directed_slide.call_args.kwargs['cover'])
        App.go_song(a,row,*a.slides[1],1,['Beamer','Stage','foyer'],'#101820','#FFFFFF')
        for n in ('Beamer','Stage','foyer'):
            call=a.windows[n][1].directed_slide.call_args
            self.assertEqual(call.args[0],'background.png')
            self.assertEqual(call.args[1][1],'Zweiter Text')
            self.assertTrue(call.kwargs['cover'])
        self.assertEqual(a.combo_image.call_count,2) # preview + a shared live decode

    def test_background_is_position_specific_and_removable_without_live_change(self):
        a=self.make_app()
        row={'kind':'song','title':'Lied','song':{'sections':[]},'image_direction':{'0':'verse.png'}}
        other=dict(row);a.rows=[row,other]
        a.import_image.return_value='/media/copied.png'
        App.set_song_background(a,row,'/pc/selected.png',import_from_pc=True)
        self.assertEqual(row['song_background'],'/media/copied.png')
        self.assertNotIn('song_background',other);self.assertEqual(row['image_direction'],{'0':'verse.png'})
        a.import_image.assert_called_once_with('/pc/selected.png')
        App.set_song_background(a,row,'')
        self.assertNotIn('song_background',row)
        self.assertEqual(a.record_undo.call_count,2);self.assertEqual(a.autosave.call_count,2)
        a.go.assert_not_called();a.window.assert_not_called()

    def test_no_output_and_bad_image_do_not_open_windows(self):
        a=self.make_app()
        row={'kind':'song','image_direction':{'0':'bad'},'image_direction_outputs':{'Beamer':'none','Stage':'both'}}
        a.combo_image.side_effect=OSError('missing')
        App.go_song(a,row,*a.slides[0],0,['Beamer','Stage'],'#000000','#FFFFFF')
        a.window.assert_not_called()
        a.stop_camera.assert_not_called()
        a.stop_timer.assert_not_called()
        a.combo_image.reset_mock()
        App.go_song(a,row,*a.slides[0],0,['Beamer'],'#000000','#FFFFFF')
        a.window.assert_not_called()
        a.combo_image.assert_not_called()
        a.black.assert_called_once()

    def test_preview_uses_same_modes_and_payload(self):
        a=self.make_app()
        row={'kind':'song','title':'Lied','image_direction':{'0':'first'},
             'image_direction_outputs':{'Beamer':'both','Stage':'lyrics','Zusatz':'black','foyer':'images','side':'none'}}
        a.rows=[row];a.idx.return_value=0;a.parts.curselection.return_value=(0,)
        a.colors.return_value=('#101820','#FFFFFF')
        a.monitor_output='Beamer';a.row_outputs.return_value=list(a.targets)
        views={n:Mock() for n in a.targets}
        def display(key,primary,others,paint):
            self.assertEqual(key,'preview')
            self.assertEqual(primary,'Beamer')
            self.assertEqual(others,['Stage','Zusatz','foyer','side'])
            for n in [primary]+others:paint(views[n],n)
        a.show_monitor_choices.side_effect=display
        App.preview_slide(a)
        App.go_song(a,row,*a.slides[0],0,list(a.targets),'#101820','#FFFFFF')
        views['Beamer'].directed_slide.assert_called_with(*a.windows['Beamer'][1].directed_slide.call_args.args,rich_runs=None)
        views['Stage'].text_slide.assert_called_with(*a.windows['Stage'][1].text_slide.call_args.args,rich_runs=None)
        views['Zusatz'].clear.assert_called_with()
        views['foyer'].image_slide.assert_called_with('first')
        views['side'].clear.assert_called_with('Keine Ausgabe')

    def test_explicit_none_always_blacks_even_with_legacy_policy(self):
        a=self.make_app()
        old=(Mock(),Mock())
        a.windows['Beamer']=old
        row={'kind':'song','image_direction_outputs':{'Beamer':'none','Stage':'lyrics'}}
        App.go_song(a,row,*a.slides[0],0,['Beamer','Stage'],'#000000','#FFFFFF')
        old[1].clear.assert_called_once()
        App.go_song(a,row,*a.slides[1],1,['Beamer','Stage'],'#000000','#FFFFFF')
        self.assertEqual(old[1].clear.call_count,2)
        self.assertNotIn('Beamer',[call.args[0] for call in a.window.call_args_list])

    def test_overlay_renders_image_text_and_next_verse_on_canvas(self):
        import tkinter as tk
        from output_layouts import next_slide_payload
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            surface=mapped_surface(root)
            image=Image.new('RGB',(960,540),'red')
            footer=next_slide_payload([('Vers 1','Aktuell'),('Vers 2','Weiter')],0,{'enabled':True})
            payload=('Vers 1','Aktuell','#101820','#FFFFFF','Arial',48,'song',footer)
            surface.directed_slide(image,payload)
            self.assertEqual(surface.mode,'directed')
            self.assertTrue(any(surface.type(item)=='image' for item in surface.find_all()))
            self.assertTrue(any(surface.type(item)=='text' and surface.itemcget(item,'text')=='Aktuell' for item in surface.find_all()))
            self.assertTrue(surface.find_withtag('next-slide-preview'))
            surface.clear()
            self.assertFalse(surface.find_withtag('next-slide-preview'))
        finally:root.destroy()

    def test_dialog_saves_screen_mapping_and_undo_restores_legacy_song(self):
        import tkinter as tk
        from tkinter import ttk
        from pathlib import Path
        import copy
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            a=self.make_app()
            row={'kind':'song','title':'Lied','song':{'sections':[{'label':'Vers 1','text':'Erster Text'}],'order':['Vers 1']},
                 'image_direction':{'0':'/old/assignment.png'}}
            original=copy.deepcopy(row)
            a.rows=[row];a.idx.return_value=0;a.r=root
            a.ui_palette={'panel':'#202020'}
            dialogs=[]
            def dialog(*args,**kwargs):
                w=tk.Toplevel(root);dialogs.append(w);return w
            a.dialog_window.side_effect=dialog
            a.media_title.side_effect=lambda path:Path(path).name
            a.record_undo=lambda *args:App.record_undo(a,*args)
            a.clear_undo=lambda:App.clear_undo(a)
            App.configure_image_direction(a,row)
            w=dialogs[0]
            def widgets(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from widgets(child)
            combos=[widget for widget in widgets(w) if isinstance(widget,ttk.Combobox)]
            self.assertEqual(len(combos),5)
            self.assertEqual([widget.get() for widget in combos],['Zugeordnete Bilder','Liedtext','Liedtext','Liedtext','Liedtext'])
            combos[0].set('Bild und Liedtext')
            combos[3].set('Schwarz')
            combos[4].set('Keine Ausgabe')
            save=next(widget for widget in widgets(w) if isinstance(widget,ttk.Button) and widget.cget('text')=='Speichern')
            save.invoke()
            self.assertEqual(row['image_direction'],original['image_direction'])
            self.assertEqual(row['image_direction_outputs']['Beamer'],'both')
            self.assertEqual(row['image_direction_outputs']['foyer'],'black')
            self.assertEqual(row['image_direction_outputs']['side'],'none')
            a.autosave.assert_called_once()
            self.assertEqual(a.undo_rows,[original])
            with patch('app.mb.askyesno',return_value=True):App.undo(a)
            self.assertEqual(a.rows,[original])
        finally:root.destroy()

    def test_removal_dialog_preview_and_undo(self):
        import tkinter as tk
        from tkinter import ttk
        from pathlib import Path
        import copy
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            a=self.make_app()
            sections=[{'label':f'Vers {i}','text':'Text' if i!=2 else 'Text\n--\nFortsetzung'}
                      for i in range(1,5)]
            row={'kind':'song','title':'Lied','song':{'sections':sections,'order':[part['label'] for part in sections]},
                 'song_max_lines':1,
                 'image_direction':{'0':'/old/assignment.png','2':'/hidden/page.png','4':'/later/assignment.png'}}
            original=copy.deepcopy(row)
            a.rows=[row];a.idx.return_value=0;a.r=root
            a.ui_palette={'panel':'#202020'}
            dialogs=[]
            def dialog(*args,**kwargs):
                w=tk.Toplevel(root);dialogs.append(w);return w
            a.dialog_window.side_effect=dialog
            a.media_title.side_effect=lambda path:Path(path).name
            a.record_undo=lambda *args:App.record_undo(a,*args)
            a.clear_undo=lambda:App.clear_undo(a)
            def widgets(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from widgets(child)
            App.configure_image_direction(a,row)
            w=dialogs[-1]
            buttons=[widget for widget in widgets(w) if isinstance(widget,ttk.Button) and widget.cget('text')=='Bild entfernen']
            self.assertEqual(len(buttons),4)
            buttons[1].invoke()
            self.assertIn('Kein Bild',[widget.cget('text') for widget in widgets(w) if isinstance(widget,ttk.Label)])
            self.assertIn('Wie zuvor · Kein Bild',[widget.cget('text') for widget in widgets(w) if isinstance(widget,ttk.Label)])
            self.assertEqual(row,original) # editing is not live until saved
            save=next(widget for widget in widgets(w) if isinstance(widget,ttk.Button) and widget.cget('text')=='Speichern')
            save.invoke()
            self.assertEqual(row['image_direction'],{'0':'/old/assignment.png','1':NO_IMAGE,'4':'/later/assignment.png'})
            a.combo_image.assert_not_called()
            a.import_image.assert_not_called()
            a.autosave.assert_called_once()
            self.assertEqual(a.undo_rows,[original])
            App.configure_image_direction(a,row)
            w=dialogs[-1]
            self.assertIn('Kein Bild',[widget.cget('text') for widget in widgets(w) if isinstance(widget,ttk.Label)])
            w.destroy()
            with patch('app.mb.askyesno',return_value=True):App.undo(a)
            self.assertEqual(a.rows,[original])
        finally:root.destroy()

    def test_removal_live_and_preview_retain_lyrics_without_old_image(self):
        a=self.make_app()
        row={'kind':'song','title':'Lied','image_direction':{'0':'first','1':NO_IMAGE,'2':'next'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics','Zusatz':'both','foyer':'black','side':'none'}}
        selected=list(a.targets)
        App.go_song(a,row,*a.slides[0],0,selected,'#101820','#FFFFFF')
        self.assertEqual(a.combo_image.call_count,1)
        for _,surface in a.windows.values():surface.reset_mock()
        a.combo_image.reset_mock()
        App.go_song(a,row,*a.slides[1],1,selected,'#101820','#FFFFFF')
        a.combo_image.assert_not_called()
        a.windows['Beamer'][1].clear.assert_called_once_with()
        a.windows['Beamer'][1].image_slide.assert_not_called()
        for output in ['Stage','Zusatz']:
            surface=a.windows[output][1]
            surface.directed_slide.assert_not_called()
            payload=surface.text_slide.call_args.args
            self.assertEqual(payload[1],a.slides[1][1])
            self.assertIn(a.slides[2][1],next_slide_text(payload[-1]))
        a.rows=[row];a.idx.return_value=0;a.parts.curselection.return_value=(1,)
        a.colors.return_value=('#101820','#FFFFFF')
        a.monitor_output='Beamer';a.row_outputs.return_value=selected
        views={n:Mock() for n in selected}
        a.show_monitor_choices.side_effect=lambda key,primary,others,paint:[paint(views[n],n) for n in [primary]+others]
        App.preview_slide(a)
        views['Beamer'].clear.assert_called_once_with()
        for output in ['Stage','Zusatz']:
            views[output].text_slide.assert_called_with(*a.windows[output][1].text_slide.call_args.args,rich_runs=None)
        a.combo_image.assert_not_called()
        App.go_song(a,row,*a.slides[2],2,selected,'#101820','#FFFFFF')
        a.windows['Beamer'][1].image_slide.assert_called_with('next')
