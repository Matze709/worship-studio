import unittest
from display_tools import resolve_outputs, screen_geometry, display_label

class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.main=dict(id='main',name='Laptop',x=0,y=0,width=1920,height=1080,primary=True)
        self.projector=dict(id='projector',name='Beamer',x=-1280,y=-100,width=1280,height=720,primary=False)
    def test_assignment(self):
        screens=[self.main,self.projector]
        self.assertEqual(resolve_outputs({'Beamer':'projector'},['Beamer','Stage'],screens),{'Beamer':self.projector})
        self.assertEqual(resolve_outputs({'Beamer':'projector'},['Stage'],[]),{})
        self.assertEqual(resolve_outputs({'Beamer':''},['Beamer'],[]),{})
        self.assertEqual(resolve_outputs({'Beamer':'projector'},['Beamer'],list(reversed(screens)))['Beamer'],self.projector)
        with self.assertRaises(ValueError):resolve_outputs({'Beamer':'projector'},['Beamer'],[self.main])
        with self.assertRaises(ValueError):resolve_outputs({'Beamer':'projector','Stage':'projector'},['Beamer','Stage'],screens)
    def test_geometry(self):
        self.assertEqual(screen_geometry(self.main),'1920x1080+0+0')
        self.assertEqual(screen_geometry(self.projector),'1280x720+-1280+-100')
        self.assertIn('Hauptbildschirm',display_label(self.main))
        self.assertIn('1280 × 720',display_label(self.projector))
    def test_macos_imports(self):
        import sys
        if sys.platform=='darwin':
            from AppKit import NSScreen
            from Quartz import CGDisplayCreateUUIDFromDisplayID
            from CoreFoundation import CFUUIDCreateString
            self.assertTrue(callable(NSScreen.screens))
            self.assertTrue(callable(CGDisplayCreateUUIDFromDisplayID))
            self.assertTrue(callable(CFUUIDCreateString))
