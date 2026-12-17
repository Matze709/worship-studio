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
        event.widget.winfo_class.return_value='Entry'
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
