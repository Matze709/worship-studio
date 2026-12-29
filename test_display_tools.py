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

    def test_output_settings_no_heading_control_and_preserve_legacy_fallback(self):
        from unittest.mock import Mock,patch
        from display_tools import DisplayTools
        from output_profiles import load_outputs
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        widgets=[]
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs
            item.current.return_value=0
            widgets.append(item)
            return item
        a=Mock();a.cfg={'display_assignments':{},'song_settings':{'outputs':{'Stage':{'section':'on'}}}}
        a.output_profiles=load_outputs({})
        a.headers={'Beamer':Var(value=False),'Stage':Var(value=True),'Zusatz':Var(value=False)}
        a.geometry={n:Var(value='960x540+0+0') for n in a.headers}
        a.behavior=Var(value='Schwarz');a.windows={};a.guarded.side_effect=lambda fn:fn()
        with patch.multiple('display_tools.tk',StringVar=Var,BooleanVar=Var), \
             patch.multiple('display_tools.ttk',Frame=widget,Label=widget,Button=widget,Treeview=widget,Entry=widget,Combobox=widget,Checkbutton=widget), \
             patch('display_tools.list_displays',return_value=[]):
            DisplayTools.display_settings(a)
            labels=[item.options.get('text') for item in widgets]
            self.assertNotIn('Abschnittsüberschriften anzeigen',labels)
            self.assertIn('Standardmäßig für neue Positionen verwenden',labels)
            save=next(item for item in widgets if item.options.get('text')=='Speichern')
            save.options['command']()
            self.assertEqual(a.configure_outputs.call_args.args[1],{'Beamer':False,'Stage':True,'Zusatz':False})
            self.assertEqual(a.cfg['song_settings'],{'outputs':{'Stage':{'section':'on'}}})
            a.prefs.assert_called_once()
