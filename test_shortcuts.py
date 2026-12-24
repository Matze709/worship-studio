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
