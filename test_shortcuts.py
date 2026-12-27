import unittest
from unittest.mock import Mock
from shortcuts import DEFAULTS, KEYS, load_shortcuts, validate_shortcuts, shortcut_label, install_shortcuts

class ShortcutTests(unittest.TestCase):
    def test_defaults_and_custom(self):
        self.assertEqual(load_shortcuts({}),DEFAULTS)
        custom=dict(DEFAULTS,next='Pfeil rechts',previous='Pfeil links',black='Nicht belegt')
        self.assertEqual(load_shortcuts({'shortcuts':custom}),custom)
        self.assertEqual(shortcut_label('Nächste Folie',custom['next']),'Nächste Folie · Pfeil rechts')
        self.assertEqual(shortcut_label('Ausblenden',custom['black']),'Ausblenden')
        self.assertEqual(KEYS['Bild ab'],'Next')
    def test_duplicate_invalid_and_disabled(self):
        with self.assertRaises(ValueError):validate_shortcuts(dict(DEFAULTS,next='F5'))
        with self.assertRaises(ValueError):validate_shortcuts(dict(DEFAULTS,next='F11'))
        with self.assertRaises(ValueError):validate_shortcuts(dict(DEFAULTS,next=[]))
        disabled={key:'Nicht belegt' for key in DEFAULTS}
        self.assertEqual(validate_shortcuts(disabled),disabled)
        self.assertEqual(load_shortcuts({'shortcuts':{'next':'F5'}}),DEFAULTS)
    def test_free_keys_and_modifier_capture(self):
        from shortcuts import capture_shortcut, parse_shortcut
        self.assertEqual(capture_shortcut(Mock(keysym='Right',state=8),'darwin'),'Cmd + Pfeil rechts')
        self.assertEqual(capture_shortcut(Mock(keysym='space',state=4),'win32'),'Strg + Leertaste')
        self.assertEqual(capture_shortcut(Mock(keysym='A',state=1),'darwin'),'Umschalt + A')
        self.assertEqual(capture_shortcut(Mock(keysym='F9',state=0),'win32'),'F9')
        self.assertEqual(capture_shortcut(Mock(keysym='F9',state=0x20000),'win32'),'Alt + F9')
        self.assertIsNone(capture_shortcut(Mock(keysym='Shift_L',state=1),'darwin'))
        custom=validate_shortcuts(dict(DEFAULTS,next='Control + Right',previous='Alt + 7'))
        self.assertEqual(custom['next'],'Strg + Pfeil rechts')
        self.assertEqual(custom['previous'],'Alt + 7')
        self.assertEqual(parse_shortcut('Cmd + Umschalt + A'),(('Cmd','Umschalt'),'a'))
        with self.assertRaises(ValueError):validate_shortcuts(dict(DEFAULTS,next='Ctrl + Right',previous='Strg + Pfeil rechts'))
        for value in ('Cmd + Q','Strg + S','Cmd + Umschalt + F12','F11','Escape'):
            with self.assertRaises(ValueError):validate_shortcuts(dict(DEFAULTS,next=value))

    def test_windows_lock_flags_are_not_modifiers(self):
        from shortcuts import capture_shortcut
        # Caps Lock, Num Lock, Scroll Lock, extended/numpad flag.
        for locks in (0,0x2,0x8,0x20,0x80,0x40000,0x2|0x8|0x20|0x40000):
            with self.subTest(locks=locks):
                self.assertEqual(capture_shortcut(Mock(keysym='B',state=locks),'win32'),'B')
                self.assertEqual(capture_shortcut(Mock(keysym='b',state=locks|0x20000),'win32'),'Alt + B')
                self.assertEqual(capture_shortcut(Mock(keysym='b',state=locks|4),'win32'),'Strg + B')
                self.assertEqual(capture_shortcut(Mock(keysym='B',state=locks|1),'win32'),'Umschalt + B')

    def test_windows_dispatch_matches_display_with_num_lock(self):
        from unittest.mock import patch
        a=Mock()
        a.shortcuts=dict(DEFAULTS,next='B',black='Alt + B')
        a.shortcut_buttons={}
        root=a.r
        root.winfo_toplevel.return_value=root
        root.grab_current.return_value=None
        root.bindtags.return_value=('.', 'all')
        root.winfo_children.return_value=[]
        install_shortcuts(a)
        handler=root.bind_class.call_args.args[2]
        event=Mock(keysym='b')
        event.widget.winfo_toplevel.return_value=root
        event.widget.winfo_class.return_value='Canvas'
        with patch('shortcuts.sys.platform','win32'):
            for state,action in ((0,'next'),(8,'next'),(8|0x20|2,'next'),(0x20000,'black'),(0x20008,'black')):
                with self.subTest(state=state):
                    a.guarded.reset_mock()
                    event.state=state
                    self.assertEqual(handler(event),'break')
                    a.guarded.assert_called_once_with(getattr(a,action))
        self.assertEqual(shortcut_label('Nächste Folie',a.shortcuts['next']),'Nächste Folie · B')
        self.assertEqual(shortcut_label('Ausblenden',a.shortcuts['black']),'Ausblenden · Alt + B')
        # A saved intentional Alt combination stays intact; no silent migration.
        self.assertEqual(load_shortcuts({'shortcuts':a.shortcuts}),a.shortcuts)

    def test_modified_dispatch(self):
        from unittest.mock import patch
        a=Mock()
        a.shortcuts=dict(DEFAULTS,next='Cmd + Pfeil rechts')
        a.shortcut_buttons={}
        root=a.r
        root.winfo_toplevel.return_value=root
        root.grab_current.return_value=None
        root.bindtags.return_value=('.', 'all')
        root.winfo_children.return_value=[]
        install_shortcuts(a)
        handler=root.bind_class.call_args.args[2]
        event=Mock(keysym='Right',state=8)
        event.widget.winfo_toplevel.return_value=root
        event.widget.winfo_class.return_value='Canvas'
        with patch('shortcuts.sys.platform','darwin'):
            self.assertEqual(handler(event),'break')
            a.guarded.assert_called_once_with(a.next)
            event.state=0
            self.assertIsNone(handler(event))
            event.state=8
            event.widget.winfo_class.return_value='Text'
            self.assertIsNone(handler(event))

    def test_dispatch_and_focus_protection(self):
        a=Mock()
        a.shortcuts=dict(DEFAULTS,next='Pfeil rechts')
        a.shortcut_buttons={}
        root=a.r
        root.winfo_toplevel.return_value=root
        root.grab_current.return_value=None
        root.bindtags.return_value=('.', 'all')
        root.winfo_children.return_value=[]
        install_shortcuts(a)
        handler=root.bind_class.call_args.args[2]
        event=Mock(keysym='Right',state=0)
        event.widget.winfo_toplevel.return_value=root
        event.widget.winfo_class.return_value='Canvas'
        self.assertEqual(handler(event),'break')
        a.guarded.assert_called_once_with(a.next)
        a.guarded.reset_mock()
        for widget_class in ('Entry','TNotebook','Treeview','TTreeview'):
            event.widget.winfo_class.return_value=widget_class
            self.assertIsNone(handler(event))
        event.widget.winfo_class.return_value='Canvas'
        event.state=4
        self.assertIsNone(handler(event))
        event.state=0
        event.widget.winfo_toplevel.return_value=Mock()
        self.assertIsNone(handler(event))
        event.widget.winfo_toplevel.return_value=root
        event.keysym='F6'
        self.assertIsNone(handler(event))
        a.guarded.assert_not_called()

    def test_single_click_horizontal_shortcuts_after_checkbox_or_tab_focus(self):
        from unittest.mock import patch
        a=Mock(cfg={'single_click_live':True})
        a.shortcuts=dict(DEFAULTS,next='Pfeil rechts',previous='Pfeil links')
        a.shortcut_buttons={}
        root=a.r
        root.state.return_value='normal'
        root.winfo_toplevel.return_value=root
        root.grab_current.return_value=None
        root.bindtags.return_value=('.', 'all')
        root.winfo_children.return_value=[]
        install_shortcuts(a)
        handler=root.bind_class.call_args.args[2]
        e=Mock(keysym='Right',state=0)
        e.widget.winfo_toplevel.return_value=root
        with patch('shortcuts.sys.platform','win32'):
            for kind in ('Canvas','Listbox','TCheckbutton','Checkbutton','TButton','TNotebook'):
                for key,action in (('Right','next'),('Left','previous')):
                    with self.subTest(kind=kind,key=key):
                        a.guarded.reset_mock()
                        e.widget.winfo_class.return_value=kind;e.keysym=key
                        self.assertEqual(handler(e),'break')
                        a.guarded.assert_called_once_with(getattr(a,action))
            a.guarded.reset_mock();e.keysym='Right'
            for kind in ('Entry','TEntry','Text','TCombobox','TSpinbox','TScale','Treeview'):
                e.widget.winfo_class.return_value=kind
                self.assertIsNone(handler(e))
            e.widget.winfo_class.return_value='TCheckbutton'
            for key in ('space','Return','Up','Down'):
                e.keysym=key;self.assertIsNone(handler(e))
            e.keysym='Right';e.state=4
            self.assertIsNone(handler(e))
            e.state=0;a.cfg['single_click_live']=False
            self.assertIsNone(handler(e))
            a.cfg['single_click_live']=True
            for state in ('iconic','withdrawn'):
                root.state.return_value=state;self.assertIsNone(handler(e))
            root.state.return_value='normal';root.grab_current.return_value=Mock()
            self.assertIsNone(handler(e))
            a.guarded.assert_not_called()

    def test_single_click_shortcut_advances_live_once(self):
        from app import App
        a=Mock(cfg={'single_click_live':True})
        a.shortcuts=dict(DEFAULTS,next='Pfeil rechts',previous='Pfeil links')
        a.shortcut_buttons={}
        a.slides=[('Vers 1','A'),('Vers 2','B'),('Vers 3','C')]
        selected=[0]
        live=[]
        a.parts.curselection.side_effect=lambda:tuple(selected)
        a.parts.selection_clear.side_effect=lambda *args:selected.clear()
        a.parts.selection_set.side_effect=lambda i:selected.append(i)
        a.go.side_effect=lambda:live.append(selected[0])
        a.guarded.side_effect=lambda fn:fn()
        a.next=lambda:App.next(a);a.previous=lambda:App.previous(a)
        a.step_live=lambda index:App.step_live(a,index)
        a.native_session=None;a.native_held_row=None;a._live_preview_job=None
        root=a.r;root.state.return_value='normal';root.grab_current.return_value=None
        root.winfo_toplevel.return_value=root;root.bindtags.return_value=('.', 'all');root.winfo_children.return_value=[]
        install_shortcuts(a)
        handler=root.bind_class.call_args.args[2]
        e=Mock(keysym='Right',state=0);e.widget.winfo_toplevel.return_value=root
        e.widget.winfo_class.return_value='TCheckbutton'
        # The initial click has already gone live on slide 0.
        a.go()
        for _ in range(3):self.assertEqual(handler(e),'break')
        self.assertEqual(live,[0,1,2])  # no duplicate, no wrap after final slide
        e.keysym='Left';e.widget.winfo_class.return_value='Canvas'
        self.assertEqual(handler(e),'break');self.assertEqual(live,[0,1,2,1])

    def test_tk_single_click_shortcut_precedes_widget_key_navigation(self):
        import tkinter as tk
        from tkinter import ttk
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            a=Mock(r=root,cfg={'single_click_live':True})
            a.shortcuts=dict(DEFAULTS,next='Pfeil rechts',previous='Pfeil links')
            a.shortcut_buttons={}
            toggle=ttk.Checkbutton(root,text='Ein Klick schaltet Folien live')
            toggle.pack()
            canvas=tk.Canvas(root,takefocus=True);canvas.pack()
            native_arrow=Mock(return_value='break')
            canvas.bind('<Right>',native_arrow)
            install_shortcuts(a)
            root.update()
            for widget in (toggle,canvas):
                widget.focus_force();root.update()
                if root.focus_get()!=widget:self.skipTest('GUI-Fokus nicht verfügbar')
                a.guarded.reset_mock()
                widget.event_generate('<KeyPress-Right>');root.update()
                a.guarded.assert_called_once_with(a.next)
            native_arrow.assert_not_called()
        finally:root.destroy()
