import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from slide_browser import SlideBrowser, grid_view_layout

class SlideScrollbarTests(unittest.TestCase):
    def test_grid_fits_and_overflows_with_resize_or_more_slides(self):
        for count,height,target,expected in [(7,650,200,False),(7,400,200,True),
                                             (7,650,300,True),(20,650,200,True),(0,100,200,False)]:
            with self.subTest(count=count,height=height,target=target):
                layout=grid_view_layout(800,height,16,target,count)
                self.assertEqual(layout[-1],expected)
                self.assertEqual(layout[-1],layout[-2]>height)

    def test_narrow_tiles_can_fit_without_causing_visibility_loop(self):
        # The full-width tiles are slightly taller than the viewport.
        full=grid_view_layout(800,650,16,200,7)
        height=full[-2]-1
        narrow=grid_view_layout(800,height,16,200,7)
        self.assertFalse(narrow[-1])
        self.assertEqual(narrow[0],784)
        self.assertLessEqual(narrow[-2],height)

    def test_mode_callbacks_ignore_the_hidden_viewport(self):
        browser=SimpleNamespace(mode='grid',scroll=Mock(),native=Mock(),_show_scrollbar=Mock())
        SlideBrowser._native_scroll(browser,'0','.5')
        browser.scroll.set.assert_not_called()
        SlideBrowser._grid_scroll(browser,'0','1')
        browser.scroll.set.assert_called_once_with('0','1')
        browser.mode='list'
        SlideBrowser._grid_scroll(browser,'0','.5')
        browser._show_scrollbar.assert_not_called()
        SlideBrowser._native_scroll(browser,'0','.5')
        browser._show_scrollbar.assert_called_with(True,browser.native)
        SlideBrowser._native_scroll(browser,'0','1')
        browser._show_scrollbar.assert_called_with(False,browser.native)

    def test_wheel_does_not_scroll_when_all_tiles_fit(self):
        browser=SimpleNamespace(canvas=Mock())
        browser.canvas.yview.return_value=(0,1)
        self.assertEqual(SlideBrowser._wheel(browser,SimpleNamespace(delta=-120)),'break')
        browser.canvas.yview_scroll.assert_not_called()
        browser.canvas.yview.return_value=(0,.7)
        SlideBrowser._wheel(browser,SimpleNamespace(delta=-120))
        browser.canvas.yview_scroll.assert_called_once_with(1,'units')

    def test_real_grid_and_list_scrollbars_follow_visible_content(self):
        import tkinter as tk
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('800x650')
            app=SimpleNamespace(ui_palette=palette('light'),rows=[],idx=lambda:None,
                                cfg={},slides=[],colors=lambda:('#000000','#FFFFFF'),
                                monitor_output='Beamer')
            browser=SlideBrowser(root,app);browser.pack(fill='both',expand=True)
            browser.set_size(200)
            def populate(n):
                browser.delete(0,'end')
                app.slides=[('',str(i)) for i in range(n)]
                for i in range(n):browser.insert('end',str(i))
                root.update()
            populate(7)
            self.assertFalse(browser.scroll.winfo_ismapped())
            self.assertEqual(browser.canvas.yview(),(0.,1.))
            root.geometry('800x300');root.update()
            self.assertTrue(browser.scroll.winfo_ismapped())
            root.geometry('800x650');root.update()
            self.assertFalse(browser.scroll.winfo_ismapped())
            populate(60)
            self.assertTrue(browser.scroll.winfo_ismapped())
            browser.set_mode('list');root.update()
            self.assertTrue(browser.scroll.winfo_ismapped())
            populate(7)
            self.assertFalse(browser.scroll.winfo_ismapped())
            browser.set_mode('grid');root.update()
            self.assertFalse(browser.scroll.winfo_ismapped())
        finally:root.destroy()
