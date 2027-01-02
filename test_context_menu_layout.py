"""Regression tests for the menu at the bottom of the operator's monitor."""
import sys
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from context_menu_layout import context_anchor,fit_menu,menu_available_size,menu_work_area,mapped_menu_size


class ContextMenuLayoutTests(unittest.TestCase):
    def assert_inside(self,rect,area):
        x,y,w,h=rect;l,t,r,b=area
        self.assertGreaterEqual(x,l+6)
        self.assertGreaterEqual(y,t+6)
        self.assertLessEqual(x+w,r-6)
        self.assertLessEqual(y+h,b-6)

    def test_lower_plan_row_opens_upwards_above_taskbar(self):
        area=(0,0,1920,1040) # 40px taskbar reservation
        rect=fit_menu((560,980),(400,620),area)
        self.assertEqual(rect,(560,361,400,620))
        self.assert_inside(rect,area)

    def test_right_edge_and_negative_monitor_positions(self):
        area=(-1920,-200,0,840)
        anchor=(-50,790)
        rect=fit_menu(anchor,(400,650),area)
        self.assertEqual(rect,(-449,141,400,650))
        self.assert_inside(rect,area)
        event=SimpleNamespace(x_root=-1100,y_root=-42,type=tk.EventType.ButtonPress)
        self.assertEqual(context_anchor(event,Mock()),(-1100,-42))

    def test_menu_larger_than_work_area_has_bounded_viewport(self):
        area=(100,60,800,400)
        rect=fit_menu((780,380),(940,900),area)
        self.assertEqual(rect,(106,66,*menu_available_size(area)))
        self.assert_inside(rect,area)

    def test_mapped_popup_shift_below_menu_bar_reduces_viewport(self):
        area=(0,0,800,420)
        self.assertEqual(mapped_menu_size((6,25),(788,408),area),(788,389))
        self.assertEqual(mapped_menu_size((6,6),(788,408),area),(788,408))

    def test_keyboard_menu_anchor(self):
        widget=Mock();widget.winfo_rootx.return_value=-600;widget.winfo_rooty.return_value=120
        self.assertEqual(context_anchor(SimpleNamespace(type=tk.EventType.KeyPress,x_root=0,y_root=0),widget),(-580,140))

    def test_native_monitor_work_area_not_virtual_desktop(self):
        widget=Mock()
        with patch('context_menu_layout.sys.platform','win32'),patch('context_menu_layout.windows_work_area',return_value=(-1280,0,0,984)) as native:
            self.assertEqual(menu_work_area(widget,-100,900),(-1280,0,0,984))
            native.assert_called_once_with(-100,900)
            widget.winfo_vrootwidth.assert_not_called()

    @unittest.skipUnless(sys.platform=='win32','Windows native work area')
    def test_real_windows_monitor_work_area(self):
        from context_menu_layout import windows_work_area
        area=windows_work_area(0,0)
        self.assertGreater(area[2],area[0]);self.assertGreater(area[3],area[1])

    def test_menu_dismissal_requires_click_or_focus_loss_not_pointer_movement(self):
        from editing_tools import bind_menu_dismissal
        window=Mock();close=Mock();bindings={}
        window.winfo_rootx.return_value=100;window.winfo_rooty.return_value=100
        window.winfo_width.return_value=320;window.winfo_height.return_value=500
        window.bind.side_effect=lambda name,fn,**kwargs:bindings.update({name:fn})
        window.after.return_value='focus-timer'
        cancel=bind_menu_dismissal(window,close)
        # No pointer polling, motion or leave binding can close the menu.
        window.after.assert_not_called()
        self.assertEqual(set(bindings),{'<ButtonPress-1>','<ButtonPress-2>','<ButtonPress-3>','<FocusOut>'})
        bindings['<ButtonPress-1>'](SimpleNamespace(x_root=120,y_root=130))
        close.assert_not_called()
        self.assertEqual(bindings['<ButtonPress-1>'](SimpleNamespace(x_root=50,y_root=130)),'break')
        close.assert_called_once_with(False)
        close.reset_mock()
        # Switching focus between checkboxes, buttons and title entry is safe.
        window.focus_displayof.return_value.winfo_toplevel.return_value=window
        bindings['<FocusOut>'](None);bindings['<FocusOut>'](None)
        window.after.assert_called_once()
        window.after.call_args.args[1]()
        close.assert_not_called()
        # Actual focus loss still dismisses the menu.
        window.focus_displayof.return_value=None
        bindings['<FocusOut>'](None);window.after.call_args.args[1]()
        close.assert_called_once_with(False)
        bindings['<FocusOut>'](None);cancel();cancel()
        window.after_cancel.assert_called_once_with('focus-timer')

    def test_outside_click_precedes_underlying_actions_and_restores_bindings(self):
        from editing_tools import bind_menu_dismissal
        root=Mock();slide=Mock();other=Mock();window=Mock()
        root._root.return_value=root
        root.winfo_children.return_value=[slide,other,window]
        slide.winfo_children.return_value=[];other.winfo_children.return_value=[];window.winfo_children.return_value=[]
        original={}
        for w in (root,slide,other,window):
            tags=[('Original','Class','all')]
            original[w]=tags
            w.bindtags.side_effect=lambda *args,tags=tags:tags.__setitem__(0,tuple(args[0])) if args else tags[0]
            w.winfo_exists.return_value=True
        window.winfo_rootx.return_value=100;window.winfo_rooty.return_value=100
        window.winfo_width.return_value=320;window.winfo_height.return_value=500
        handlers={}
        root.bind_class.side_effect=lambda tag,event,fn:handlers.setdefault(event,fn) and event
        close=Mock()
        cancel=bind_menu_dismissal(window,close,root)
        tag=slide.bindtags()[0]
        self.assertTrue(tag.startswith('WorshipContextDismiss:'))
        self.assertEqual(slide.bindtags()[1:],('Original','Class','all'))
        self.assertEqual(other.bindtags()[0],tag)
        self.assertIsNone(handlers['<ButtonPress-1>'](SimpleNamespace(x_root=120,y_root=130)))
        close.assert_not_called()
        for button in (1,2,3):
            self.assertEqual(handlers[f'<ButtonPress-{button}>'](SimpleNamespace(x_root=50,y_root=130)),'break')
        self.assertEqual(close.call_count,3)
        cancel();cancel()
        for w in original:self.assertEqual(w.bindtags(),('Original','Class','all'))
        self.assertEqual(root.unbind_class.call_count,3)
        self.assertEqual(root.deletecommand.call_count,3)

    def test_pencil_icon_is_vector_and_scales_to_requested_size(self):
        from workspace_style import draw_toolbar_icon
        canvas=Mock()
        draw_toolbar_icon(canvas,'pencil',12,12,'#112233',size=24)
        strokes=canvas.create_line.call_args_list
        self.assertEqual(len(strokes),3)
        self.assertEqual((min(strokes[0].args),max(strokes[0].args)),(3,21))
        self.assertTrue(all(call.kwargs['fill']=='#112233' for call in strokes))

    def test_long_real_menu_stays_visible_and_scrolls(self):
        from editing_tools import EditingTools
        from workspace_style import palette,Action
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('500x300+20+20');root.update_idletasks()
            panel=tk.Frame(root);panel.pack(fill='both',expand=True);root.update_idletasks()
            # Choose a deliberately small but physically usable rectangle.
            # On Aqua y=0 is inside the system menu bar; Tk correctly refuses
            # to place a popup there. Use the actual work area's origin.
            if sys.platform=='darwin':
                l,t,r,b=menu_work_area(panel,root.winfo_rootx(),root.winfo_rooty())
                area=(l,t,min(l+800,r),min(t+420,b))
            else:
                area=(0,0,min(800,root.winfo_screenwidth()),min(420,root.winfo_screenheight()))
            anchor=(area[2]-25,area[3]-20)
            app=Mock();app.context_window=None;app.ui_palette=palette('light')
            app.output_profiles=[{'id':'Beamer','name':'Beamer'},{'id':'Stage','name':'Stagemonitor'}]
            row={'kind':'song','title':'Lied am unteren Rand'};app.row_outputs.return_value=['Stage']
            items=[('Bearbeiten',f'Aktion {i}',Mock()) for i in range(25)]
            event=SimpleNamespace(type=tk.EventType.ButtonPress,x_root=anchor[0],y_root=anchor[1])
            with patch('editing_tools.menu_work_area',return_value=area):
                EditingTools.modern_menu(app,event,panel,items,title=row['title'],output_row=row)
            w=app.context_window;root.update()
            self.assertTrue(w.winfo_ismapped())
            self.assert_inside((w.winfo_rootx(),w.winfo_rooty(),w.winfo_width(),w.winfo_height()),area)
            def walk(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from walk(child)
            bar=next(c for c in walk(w) if isinstance(c,ttk.Scrollbar))
            self.assertTrue(bar.winfo_ismapped())
            edit=next(c for c in walk(w) if isinstance(c,Action) and c.icon=='pencil')
            self.assertEqual(edit.icon_size,24)
            self.assertEqual(int(edit.cget('height')),30)
            self.assertTrue(edit.find_all())
            canvas=next(c for c in walk(w) if type(c) is tk.Canvas)
            canvas.yview_moveto(1);root.update_idletasks()
            self.assertGreaterEqual(canvas.yview()[1],.98)
            last=next(c for c in walk(w) if isinstance(c,tk.Label) and c.cget('text')=='›  Aktion 24')
            self.assertLess(last.winfo_rooty(),w.winfo_rooty()+w.winfo_height())
            self.assertGreater(last.winfo_rooty()+last.winfo_height(),canvas.winfo_rooty())
            # Moving away for longer than the old 450 ms timeout must be safe.
            # Mock only the pointer and focus to isolate this from the desktop WM.
            with patch.object(w,'winfo_pointerxy',return_value=(w.winfo_rootx()-30,w.winfo_rooty()-30)), \
                 patch.object(w,'focus_displayof',return_value=w):
                waited=tk.BooleanVar(master=root,value=False)
                root.after(750,lambda:waited.set(True))
                root.wait_variable(waited)
                self.assertTrue(w.winfo_exists())
                self.assertTrue(w.winfo_ismapped())
            action=Mock()
            panel.bind('<Button-1>',action)
            panel.event_generate('<ButtonPress-1>',rootx=w.winfo_rootx()-20,rooty=w.winfo_rooty()-20)
            root.update()
            self.assertFalse(w.winfo_exists())
            action.assert_not_called()
            self.assertIsNone(app.context_window)
        finally:root.destroy()
