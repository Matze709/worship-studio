import unittest
from display_tools import resolve_outputs, resolve_live_outputs, live_output_notice, screen_geometry, display_label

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
    def test_internal_live_when_assigned_screen_is_missing(self):
        assignments={'Beamer':'projector','Stage':'stage'}
        self.assertEqual(resolve_live_outputs(assignments,['Beamer','Stage','Zusatz'],[self.main]),
                         {'Beamer':None,'Stage':None,'Zusatz':None})
        self.assertEqual(resolve_live_outputs(assignments,['Beamer','Stage'],[self.main,self.projector]),
                         {'Beamer':self.projector,'Stage':None})
        self.assertEqual(resolve_live_outputs(assignments,['Beamer','Zusatz'],[self.main],['Zusatz']),
                         {'Beamer':None})
        self.assertEqual(resolve_live_outputs({},['Beamer'],[self.main]),{})
        with self.assertRaises(ValueError):
            resolve_live_outputs({'Beamer':'projector','Stage':'projector'},['Beamer','Stage'],[self.main,self.projector])
    def test_macos_imports(self):
        import sys
        if sys.platform=='darwin':
            from AppKit import NSScreen
            from display_tools import mac_displays
            self.assertTrue(callable(NSScreen.screens))
            screens=mac_displays()
            self.assertIsInstance(screens,list)
            self.assertTrue(all(s['id'].startswith('mac:') and s['width']>0 for s in screens))

    def test_operator_notice_for_topology_and_pending_output(self):
        assignments={'Beamer':'projector','Stage':'stage'}
        connected=[self.main,self.projector]
        self.assertEqual(live_output_notice(None,assignments,'Beamer'),'')
        self.assertEqual(live_output_notice([self.main],{},'Beamer'),'Kein externer Bildschirm verbunden')
        self.assertEqual(live_output_notice([],assignments,'Beamer'),'Kein externer Bildschirm verbunden')
        self.assertEqual(live_output_notice(connected,assignments,'Beamer'),'')
        self.assertEqual(live_output_notice(connected,assignments,'Stage'),'Zugeordneter Bildschirm nicht verbunden')
        self.assertEqual(live_output_notice(connected,assignments,'Beamer',{'Stage'}),'Weitere Bildschirmausgabe fehlt')
        self.assertEqual(live_output_notice(connected,assignments,'Stage',{'Stage'}),'Bildschirm nicht verbunden · nur intern')
        self.assertEqual(live_output_notice(connected,assignments,'Beamer',{'Beamer'}),'Ausgabe noch nicht live · erneut live schalten')
        self.assertEqual(live_output_notice(None,assignments,'Beamer',{'Beamer'}),'Bildschirmausgabe nicht verfügbar')
