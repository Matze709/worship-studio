"""Regression tests for the collapsible, persisted Bible editor workspace."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from bible_editor_dock import BibleEditorDock,bible_editor_layout,editor_height


class BibleDockTests(unittest.TestCase):
    def test_layout_defaults_validation_and_clamping(self):
        self.assertEqual(bible_editor_layout({}),{'collapsed':True,'height':300})
        self.assertEqual(bible_editor_layout({'bible_editor_layout':{'collapsed':False,'height':340}}),{'collapsed':False,'height':340})
        for raw in (None,[],{'height':'320','collapsed':'false'},{'height':True}):
            self.assertEqual(bible_editor_layout({'bible_editor_layout':raw}),{'collapsed':True,'height':300})
        self.assertEqual(bible_editor_layout({'bible_editor_layout':{'height':9999}})['height'],650)
        self.assertEqual(editor_height(600,680),440)
        self.assertEqual(editor_height(600,480),240)
        self.assertEqual(editor_height(100,680),220)
        self.assertEqual(editor_height(220,680,minimum=270),270)
        self.assertEqual(editor_height(330,1),330)

    def test_drag_updates_height_and_saves_only_on_release(self):
        dock=Mock();dock.layout={'collapsed':False,'height':300};dock.drag_origin=None
        dock.panel.winfo_height.return_value=300;dock.workspace.winfo_height.return_value=740
        dock.minimum_height.return_value=220
        BibleEditorDock.drag_start(dock,SimpleNamespace(y_root=500))
        BibleEditorDock.drag_move(dock,SimpleNamespace(y_root=560))
        self.assertEqual(dock.layout['height'],240)
        dock.save_layout.assert_not_called()
        BibleEditorDock.drag_end(dock,SimpleNamespace(y_root=560))
        dock.save_layout.assert_called_once();self.assertIsNone(dock.drag_origin)
        # Upward drag is limited to the available workspace.
        dock.panel.winfo_height.return_value=240
        BibleEditorDock.drag_start(dock,SimpleNamespace(y_root=500))
        BibleEditorDock.drag_move(dock,SimpleNamespace(y_root=100))
        self.assertEqual(dock.layout['height'],500)
        BibleEditorDock.drag_end(dock,SimpleNamespace(y_root=100))
        self.assertEqual(dock.save_layout.call_count,2)

    def test_toggle_hides_only_content_and_persists(self):
        dock=Mock();dock.layout={'collapsed':False,'height':320};dock.drag_origin=None
        dock.app.cfg={};dock.app.guarded.side_effect=lambda fn:fn()
        dock.sync_visibility=lambda:BibleEditorDock.sync_visibility(dock)
        dock.save_layout=lambda:BibleEditorDock.save_layout(dock)
        BibleEditorDock.toggle(dock)
        self.assertEqual(dock.app.cfg['bible_editor_layout'],{'collapsed':True,'height':320})
        dock.panel.pack_forget.assert_called_once();dock.grip.pack_forget.assert_called_once()
        dock.toggle_button.configure.assert_called_with(text='▼ Bibelstelle aufklappen')
        dock.panel.destroy.assert_not_called();dock.header.pack_forget.assert_not_called()
        BibleEditorDock.toggle(dock)
        self.assertEqual(dock.app.cfg['bible_editor_layout'],{'collapsed':False,'height':320})
        dock.panel.pack.assert_called_once();dock.resize_to_fit.assert_called_once()
        dock.toggle_button.configure.assert_called_with(text='▲ Bibelstelle zuklappen')
        self.assertEqual(dock.app.prefs.call_count,2)

    def test_app_only_shows_dock_for_bible_positions(self):
        from app import App
        a=Mock(bible_editor_row=None)
        a.bible_editor_panel.winfo_children.return_value=[]
        a.bible_editor_initial.return_value=(42,21,25,33,'TEST')
        row={'kind':'bible_reference','reference':'Lukas 21,25-33 (TEST)'}
        App.update_bible_editor(a,row)
        a.bible_editor_dock.show.assert_called_once_with(before=a.bible_editor_footer)
        a.bible_browser.assert_called_once()
        App.update_bible_editor(a,row)
        a.bible_browser.assert_called_once()  # No rebuilding on a slide selection.
        App.update_bible_editor(a,{'kind':'song'})
        a.bible_editor_dock.hide.assert_called_once()
        a.go.assert_not_called()

    def test_bible_action_styles_have_clear_hierarchy_in_both_themes(self):
        from unittest.mock import patch
        from app import App
        from workspace_style import palette
        for mode in ('light','dark'):
            a=Mock(appearance=mode,ui_palette={})
            with patch('studio_ui.ttk.Style') as style:
                App.apply_appearance_style(a)
            configs={call.args[0]:call.kwargs for call in style.return_value.configure.call_args_list}
            primary=configs['BibleDock.TButton'];secondary=configs['BibleLive.TButton']
            self.assertEqual(primary['background'],palette(mode)['accent'])
            self.assertEqual(secondary['background'],palette(mode)['selected'])
            self.assertEqual(primary['foreground'],'white')
            self.assertEqual(secondary['foreground'],palette(mode)['ink'])
            self.assertEqual(primary['font'][-1],'bold')
            self.assertEqual(secondary['font'][-1],'bold')

    def test_native_dock_reclaims_slide_space_and_keeps_editor_selection(self):
        import tkinter as tk
        from tkinter import ttk
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('840x720')
            work=ttk.Frame(root);work.pack(fill='both',expand=True)
            title=ttk.Label(work,text='Präsentation');title.pack(fill='x')
            slides=tk.Canvas(work,height=100);slides.pack(fill='both',expand=True)
            app=Mock(cfg={'developer_features':{'bible_live':True}},ui_palette=palette('light'));app.guarded.side_effect=lambda fn:fn()
            dock=BibleEditorDock(work,app)
            footer=ttk.Label(work,text='Ein Klick schaltet Folien live');footer.pack(fill='x')
            entry=ttk.Entry(dock.panel);entry.pack(fill='x');entry.insert(0,'Testauswahl')
            dock.show(footer);root.update()
            compact=slides.winfo_height();self.assertFalse(dock.panel.winfo_ismapped())
            self.assertTrue(dock.toggle_button.winfo_ismapped());self.assertTrue(footer.winfo_ismapped())
            self.assertEqual(dock.toggle_button.cget('style'),'BibleDock.TButton')
            self.assertEqual(dock.live_button.cget('style'),'BibleLive.TButton')
            self.assertTrue(dock.live_button.winfo_ismapped())
            dock.live_button.invoke();app.speech_bible_dialog.assert_called_once()
            dock.toggle_button.invoke();root.update()
            expanded=slides.winfo_height();self.assertLess(expanded,compact)
            self.assertTrue(dock.panel.winfo_ismapped());self.assertTrue(footer.winfo_ismapped())
            dock.drag_start(SimpleNamespace(y_root=500));dock.drag_move(SimpleNamespace(y_root=570));dock.drag_end(SimpleNamespace(y_root=570));root.update()
            self.assertGreater(slides.winfo_height(),expanded)
            dock.toggle_button.invoke();root.update()
            self.assertEqual(slides.winfo_height(),compact)
            dock.toggle_button.invoke();root.update();self.assertEqual(entry.get(),'Testauswahl')
            dock.hide();root.update();self.assertFalse(dock.winfo_ismapped())
            self.assertFalse(app.cfg['bible_editor_layout']['collapsed'])
        finally:root.destroy()
