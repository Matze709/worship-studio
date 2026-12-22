"""Regression coverage for inexpensive split projector/stage slide changes."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from app import App
from slide_layout import fit_body
from studio_ui import SlideSurface


class LivePerformanceTests(unittest.TestCase):
    def test_decoded_picture_reused_and_replaced_when_file_changes(self):
        app=SimpleNamespace()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'picture.png'
            Image.new('RGB',(100,60),'red').save(path)
            first=App.combo_image(app,{'path':str(path)})
            with patch('PIL.Image.open',side_effect=AssertionError('unexpected decode')):
                self.assertIs(App.combo_image(app,{'path':str(path)}),first)
            # Even a same-size replacement must invalidate the cached source.
            old=path.stat().st_mtime_ns
            Image.new('RGB',(100,60),'blue').save(path)
            os.utime(path,ns=(old+2_000_000_000,old+2_000_000_000))
            second=App.combo_image(app,{'path':str(path)})
            self.assertIsNot(first,second)
            self.assertEqual(second.getpixel((0,0)),(0,0,255))
            self.assertEqual(len(app._static_image_cache),1)
            path.unlink()
            with self.assertRaises(FileNotFoundError):App.combo_image(app,{'path':str(path)})

    def test_unchanged_projector_image_is_not_repainted_but_new_image_is(self):
        first=Image.new('RGB',(100,60),'red');second=Image.new('RGB',(100,60),'blue')
        surface=SimpleNamespace(mode='text',original=None,camera_image=False,draw=Mock())
        SlideSurface.image_slide(surface,first)
        SlideSurface.image_slide(surface,first)
        surface.draw.assert_called_once()
        SlideSurface.image_slide(surface,second)
        self.assertEqual(surface.draw.call_count,2)
        surface.camera_image=True
        SlideSurface.image_slide(surface,second)
        self.assertFalse(surface.camera_image)
        self.assertEqual(surface.draw.call_count,3)

    def test_stage_text_changes_while_projector_picture_stays(self):
        from test_song_routing_integration import SongRoutingTests
        app=SongRoutingTests().make_app()
        app.slide_payload=Mock(wraps=app.slide_payload)
        row={'kind':'song','title':'Lied','image_direction':{'0':'first'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics'}}
        for i in (0,1):
            App.go_song(app,row,*app.slides[i],i,['Beamer','Stage'],'#000000','#FFFFFF')
            self.assertEqual(app.windows['Stage'][1].text_slide.call_args.args[1],app.slides[i][1])
            app.windows['Beamer'][1].image_slide.assert_called_with('first')
        self.assertEqual([call.args[5] for call in app.slide_payload.call_args_list],['Stage','Stage'])
        for window,_ in app.windows.values():window.update_idletasks.assert_not_called()

    def test_live_first_then_coalesced_preview(self):
        app=SimpleNamespace(parts=Mock(),r=Mock(),go=Mock(),preview_slide=Mock(),close_pending=False)
        app.r.after_idle.return_value='preview-job'
        App.step_live(app,1);App.step_live(app,2)
        self.assertEqual(app.go.call_count,2)
        app.preview_slide.assert_not_called()
        app.r.after_idle.assert_called_once()
        app.parts.selection_set.assert_called_with(2)
        app.r.after_idle.call_args.args[0]()
        app.preview_slide.assert_called_once()
        self.assertIsNone(app._live_preview_job)

    def test_font_measurement_cached_but_layout_changes_are_measured(self):
        root=SimpleNamespace(tk=Mock())
        root.tk.call.return_value=1.5
        a=Mock();a._root.return_value=root
        b=Mock();b._root.return_value=root
        with patch('slide_layout._fit_body_uncached',return_value=(['Text'],40,45)) as measured:
            first=fit_body(a,'Text','Arial',48,500,300)
            first[0].append('Changed outside the cache')
            self.assertEqual(fit_body(b,'Text','Arial',48,500,300),(['Text'],40,45))
            measured.assert_called_once()
            fit_body(b,'Text','Arial',48,450,300)
            self.assertEqual(measured.call_count,2)
            root.tk.call.return_value=2
            fit_body(b,'Text','Arial',48,500,300)
            self.assertEqual(measured.call_count,3)

    def test_grid_markers_change_without_rebuilding_slide_thumbnails(self):
        import tkinter as tk
        from slide_browser import SlideBrowser
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('800x500')
            row={'kind':'note','title':'Test'}
            app=SimpleNamespace(ui_palette=palette('light'),rows=[row],idx=lambda:0,cfg={},
                slides=[('','First'),('','Second')],colors=lambda:('#000000','#FFFFFF'),
                monitor_output='Beamer',output_profiles=[],live_frame=Mock(),live_status_label=Mock(),go=Mock(),
                slide_payload=lambda row,h,t,bg,fg,n,i:(h,t,bg,fg,'Arial',48,'note',''))
            browser=SlideBrowser(root,app);browser.pack(fill='both',expand=True)
            browser.insert('end','First');browser.insert('end','Second')
            root.update()
            browser.render()
            before=[item for item in browser.canvas.find_withtag('slide-0')
                    if not set(browser.canvas.gettags(item)) & {'section-bar','section-label','live-badge','live-badge-text'}]
            self.assertTrue(before)
            with patch.object(browser,'render',wraps=browser.render) as render:
                browser.selection_set(0);browser.mark_live(row,0);root.update_idletasks()
                browser.selection_clear(0,'end');browser.selection_set(1);browser.mark_live(row,1);root.update_idletasks()
                render.assert_not_called()
                self.assertTrue(all(item in browser.canvas.find_all() for item in before))
                self.assertEqual(len(browser.canvas.find_withtag('live-badge')),1)
                badge=browser.canvas.find_withtag('live-badge')[0]
                self.assertIn('slide-1',browser.canvas.gettags(badge))
                browser.schedule();browser.selection_set(0);root.update_idletasks()
                render.assert_called_once()
        finally:root.destroy()
