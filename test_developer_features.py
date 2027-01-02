"""Developer-mode opt-in, persistence and independent module visibility."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from developer_features import developer_features,save_developer_features,developer_settings_dialog,SETTINGS_KEY
from settings_store import load_settings,save_settings
from studio_ui import StudioUI,add_menu_groups
from speech_bible_dialog import SpeechBibleTools
from bible_editor_dock import BibleEditorDock



class Notebook:
    def __init__(self):self.state='normal';self.selected='presentation'
    def tab(self,workspace,key):return self.state
    def select(self):return self.selected
    def hide(self,workspace):self.state='hidden'
    def add(self,workspace):self.state='normal'


class DeveloperModeTests(unittest.TestCase):
    def make(self):
        a=Mock(cfg={},speech_bible_controller=None)
        a.workspace_tabs=Notebook();a.bible_speech_workspace='bible'
        a.presentation_workspace='presentation'
        a.show_presentation_workspace.side_effect=lambda:setattr(a.workspace_tabs,'selected','presentation')
        a.show_add_menu.side_effect=lambda submenu=None:StudioUI.show_add_menu(a,submenu)
        a.add_button.winfo_rootx.return_value=40;a.add_button.winfo_rooty.return_value=60
        a.add_button.winfo_height.return_value=30
        return a

    def test_default_and_invalid_settings_are_disabled(self):
        for cfg in ({},{SETTINGS_KEY:None},{SETTINGS_KEY:True},{SETTINGS_KEY:{'bible_live':'true','song_ai':1}}):
            self.assertEqual(developer_features(cfg),{'bible_live':False,'song_ai':False})

    def test_independent_menu_and_tab_visibility_without_duplicates(self):
        a=self.make()
        base=[('INHALTE',['Text','Überschrift','Bibelstelle','Lieder']),
              ('MEDIEN',['Bild','PowerPoint-Import …','Audio / Video …']),
              ('WEITERE FUNKTIONEN',['Vorlagen','Countdown','Live-Kamera'])]
        for bible,song in ((False,False),(True,False),(False,True),(True,True),(True,True),(False,False)):
            a.cfg={SETTINGS_KEY:{'bible_live':bible,'song_ai':song}}
            StudioUI.sync_developer_features(a)
            groups=add_menu_groups(a)
            expected=base+([('KI-ASSISTENTEN',(['Bibel-Live-Erkennung'] if bible else [])+(['KI-Liedassistent …'] if song else []))] if bible or song else [])
            self.assertEqual([(group,[name for name,_ in entries]) for group,entries in groups],expected)
            self.assertEqual(a.workspace_tabs.state,'normal' if bible else 'hidden')
            StudioUI.show_add_menu(a)
            args,kwargs=a.modern_menu.call_args
            self.assertEqual([(g,label) for g,label,_ in args[2]],[(g,label) for g,labels in expected for label in labels])
            self.assertEqual(kwargs['anchor'],(40,90))
            self.assertEqual(kwargs['submenu_labels'],{'Lieder','Vorlagen'})
            self.assertTrue(kwargs['compact'])
        a.bible_editor_dock.sync_developer_visibility.assert_called()
        a.go.assert_not_called();a.black.assert_not_called()

    def test_grouped_commands_keep_original_actions(self):
        from template_tools import TEMPLATE_NAMES
        a=self.make();a.cfg={SETTINGS_KEY:{'bible_live':True,'song_ai':True}}
        StudioUI.show_add_menu(a)
        actions={label:fn for _,label,fn in a.modern_menu.call_args.args[2]}
        for label,method in [('Text','note'),('Überschrift','heading_dialog'),('Bibelstelle','add_bible'),
            ('Bild','add_image'),('PowerPoint-Import …','add_presentation'),('Audio / Video …','media_library'),
            ('Countdown','add_countdown'),('Live-Kamera','add_camera'),
            ('Bibel-Live-Erkennung','speech_bible_dialog'),('KI-Liedassistent …','speech_song_dialog')]:
            actions[label]();getattr(a,method).assert_called_once_with()
        actions['Lieder']()
        songs={label:fn for _,label,fn in a.modern_menu.call_args.args[2]}
        self.assertEqual(list(songs),['‹ Zurück','Lied aus Bibliothek','Neues Lied','Lied aus Datei …'])
        for label,method in [('Lied aus Bibliothek','library'),('Neues Lied','new'),('Lied aus Datei …','import_song_file')]:
            songs[label]();getattr(a,method).assert_called_once_with()
        songs['‹ Zurück']()
        self.assertEqual(a.modern_menu.call_args.kwargs['submenu_labels'],{'Lieder','Vorlagen'})
        actions['Vorlagen']()
        templates={label:fn for _,label,fn in a.modern_menu.call_args.args[2]}
        for kind,name in TEMPLATE_NAMES.items():
            templates[name]();a.add_template.assert_called_with(kind)
        self.assertNotIn('Vorlagen verwalten …',templates);a.manage_templates.assert_not_called()
        a.go.assert_not_called();a.black.assert_not_called()

    def test_disabling_current_module_closes_only_that_module(self):
        for lyrics,key in ((False,'bible_live'),(True,'song_ai')):
            a=self.make();a.cfg={SETTINGS_KEY:{'bible_live':True,'song_ai':True}}
            c=a.speech_bible_controller=Mock(closed=False,lyrics=lyrics)
            c.close.side_effect=lambda:setattr(c,'closed',True)
            StudioUI.sync_developer_features(a);c.close.assert_not_called()
            a.workspace_tabs.selected='bible'
            a.cfg[SETTINGS_KEY][key]=False
            StudioUI.sync_developer_features(a);c.close.assert_called_once()
            if key=='bible_live':self.assertEqual(a.workspace_tabs.selected,'presentation')
            a.go.assert_not_called();a.black.assert_not_called()

    def test_save_roundtrip_and_rollback_preserve_other_settings(self):
        a=self.make();a.cfg={'other':True,SETTINGS_KEY:{'future':'keep'}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'settings.json'
            a.prefs.side_effect=lambda:save_settings(path,a.cfg)
            save_developer_features(a,{'bible_live':True,'song_ai':False})
            saved=load_settings(path)[0]
            self.assertEqual(developer_features(saved),{'bible_live':True,'song_ai':False})
            self.assertEqual(saved[SETTINGS_KEY]['future'],'keep')
            self.assertTrue(saved['other'])
            a.sync_developer_features.assert_called_once()
            a.prefs.side_effect=OSError('Test')
            with self.assertRaises(OSError):save_developer_features(a,{'bible_live':False,'song_ai':True})
            self.assertEqual(a.cfg,saved)
            self.assertEqual(a.sync_developer_features.call_count,1)

    def test_direct_open_calls_are_blocked_when_not_enabled(self):
        a=Mock(cfg={})
        SpeechBibleTools.speech_bible_dialog(a);SpeechBibleTools.speech_song_dialog(a)
        SpeechBibleTools.bible_workspace_changed(a);SpeechBibleTools.ensure_bible_workspace(a)
        a.workspace_tabs.select.assert_not_called();a.ensure_bible_workspace.assert_not_called()
        a.dialog_window.assert_not_called()
        dock=Mock();dock.app.cfg={}
        BibleEditorDock.sync_developer_visibility(dock)
        dock.live_button.pack_forget.assert_called_once()
        dock.app.cfg[SETTINGS_KEY]={'bible_live':True};dock.live_button.winfo_manager.return_value=''
        BibleEditorDock.sync_developer_visibility(dock)
        dock.live_button.pack.assert_called_once()

    def test_settings_dialog_has_descriptions_and_two_independent_checkboxes(self):
        widgets=[]
        class Var:
            def __init__(self,*args,value=False,**kw):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs;widgets.append(item);return item
        a=self.make();a.guarded.side_effect=lambda fn:fn()
        with patch('developer_features.tk.BooleanVar',Var),patch.multiple('developer_features.ttk',Frame=widget,Checkbutton=widget,Label=widget,Button=widget):
            developer_settings_dialog(a)
            checks=[w for w in widgets if 'variable' in w.options]
            self.assertEqual([x.options['text'] for x in checks],['Bibel-Live-Erkennung','KI-Liedassistent'])
            self.assertTrue(all(not x.options['variable'].get() for x in checks))
            desc=[w.options['text'] for w in widgets if w.options.get('style')=='DialogMuted.TLabel']
            self.assertEqual(len(desc),2)
            self.assertTrue(all('Mikrofon' in text for text in desc))
            checks[1].options['variable'].set(True)
            next(w for w in widgets if w.options.get('text')=='Speichern').options['command']()
            self.assertEqual(developer_features(a.cfg),{'bible_live':False,'song_ai':True})
            a.dialog_window.return_value.destroy.assert_called_once()


class NativeGroupedMenuTests(unittest.TestCase):
    def test_group_headers_are_high_contrast_and_not_actions(self):
        import tkinter as tk
        from tkinter import ttk
        from editing_tools import EditingTools
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('700x650+20+40')
            a=Mock(cfg={SETTINGS_KEY:{'bible_live':True,'song_ai':True}})
            a.context_window=None;a.add_button=ttk.Button(root,text='+ Hinzufügen')
            a.add_button.pack(anchor='nw');root.update()
            a.guarded.side_effect=lambda fn:fn()
            a.modern_menu.side_effect=lambda *args,**kwargs:EditingTools.modern_menu(a,*args,**kwargs)
            a.show_add_menu.side_effect=lambda submenu=None:StudioUI.show_add_menu(a,submenu)
            def walk(parent):
                for child in parent.winfo_children():
                    yield child;yield from walk(child)
            for mode in ('light','dark'):
                a.ui_palette=palette(mode)
                StudioUI.show_add_menu(a);root.update_idletasks()
                window=a.context_window
                labels={w.cget('text'):w for w in walk(window) if isinstance(w,tk.Label)}
                for name in ('INHALTE','MEDIEN','WEITERE FUNKTIONEN','KI-ASSISTENTEN'):
                    header=labels[name]
                    self.assertEqual(header.cget('foreground'),a.ui_palette['ink'])
                    self.assertEqual(header.cget('background'),a.ui_palette['raised'])
                    self.assertFalse(header.bind('<ButtonRelease-1>'))
                self.assertIn('Lieder   ›',labels)
                # Trigger the submenu through the same click callback used in the UI.
                labels['Lieder   ›'].event_generate('<ButtonRelease-1>')
                root.update_idletasks()
                self.assertFalse(window.winfo_exists())
                submenu=a.context_window
                labels={w.cget('text'):w for w in walk(submenu) if isinstance(w,tk.Label)}
                self.assertIn('‹ Zurück',labels)
                self.assertIn('Lied aus Bibliothek',labels)
                labels['Lied aus Bibliothek'].event_generate('<ButtonRelease-1>')
                root.update_idletasks()
                self.assertFalse(submenu.winfo_exists())
            self.assertEqual(a.library.call_count,2)
            a.go.assert_not_called()
        finally:root.destroy()
