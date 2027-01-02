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
            item=Mock();item.options=kwargs;item.parent=args[0]
            item.current.return_value=0
            widgets.append(item)
            return item
        a=Mock();a.cfg={'display_assignments':{},'song_settings':{'outputs':{'Stage':{'section':'on'}}}}
        a.output_profiles=load_outputs({})
        a.headers={'Beamer':Var(value=False),'Stage':Var(value=True),'Zusatz':Var(value=False)}
        a.geometry={n:Var(value='960x540+0+0') for n in a.headers}
        a.behavior=Var(value='Schwarz');a.windows={};a.guarded.side_effect=lambda fn:fn()
        with patch.multiple('display_tools.tk',StringVar=Var,BooleanVar=Var), \
             patch.multiple('display_tools.ttk',Frame=widget,Label=widget,Button=widget,Treeview=widget,Entry=widget,Combobox=widget,Checkbutton=widget,LabelFrame=widget,Scrollbar=widget,Separator=widget), \
             patch('display_tools.list_displays',return_value=[]):
            DisplayTools.display_settings(a)
            labels=[item.options.get('text') for item in widgets]
            self.assertNotIn('Abschnittsüberschriften anzeigen',labels)
            self.assertNotIn('Nicht gewählte Ausgaben',labels)
            self.assertFalse(any('Beibehalten' in item.options.get('values',[]) for item in widgets))
            self.assertIn('Standardmäßig für neue Positionen verwenden',labels)
            tree=next(item for item in widgets if item.options.get('show')=='tree')
            self.assertEqual(tree.options['height'],3)
            self.assertEqual(tree.pack.call_args.kwargs['fill'],'x')
            self.assertEqual(a.dialog_window.call_args.args[2],(780,650))
            combos=[item for item in widgets if item.options.get('state')=='readonly']
            self.assertEqual(len(combos),2)
            self.assertTrue(all(item.options['width']==36 and item.pack.call_args.kwargs.get('anchor')=='w' for item in combos))
            add=next(item for item in widgets if item.options.get('text')=='+ Ausgabe hinzufügen')
            for index in range(4):
                a.dialog_input.return_value=f'Zusatz {index+1}'
                add.options['command']()
            tree.configure.assert_any_call(height=6)
            scroll=next(item for item in widgets if item.options.get('orient')=='vertical')
            callback=next(call.kwargs['yscrollcommand'] for call in tree.configure.call_args_list if 'yscrollcommand' in call.kwargs)
            callback('0','1');scroll.pack.assert_not_called()
            callback('0',str(6/7));scroll.pack.assert_called_once()
            remove=next(item for item in widgets if item.options.get('text')=='Ausgabe entfernen')
            with patch('display_tools.mb.askyesno',return_value=True):
                remove.options['command']()
            callback('0','1');scroll.pack_forget.assert_called_once()
            self.assertEqual(tree.delete.call_count,1)
            by_label={item.options.get('text'):item for item in widgets if item.options.get('text')}
            startup=by_label['Beim Programmstart']
            presentation=by_label['Während der Präsentation']
            self.assertEqual(startup.grid.call_args.kwargs['column'],0)
            self.assertEqual(presentation.grid.call_args.kwargs['column'],1)
            for label,group,value in (
                ('Zugeordnete Ausgaben öffnen',startup,False),
                ('Ausgaben schwarz starten',startup,True),
                ('Ausgaben im Vordergrund halten',presentation,False),
                ('Beim Minimieren sichtbar lassen',presentation,True),
            ):
                check=by_label[label]
                self.assertIs(check.parent,group)
                check.options['variable'].set(value)
            self.assertIs(by_label['Gespeicherte Ausgabe öffnen'].parent,by_label['+ Ausgabe hinzufügen'].parent)
            save=by_label['Speichern']
            cancel=by_label['Abbrechen']
            for heading in ('Ausgaben','Ausgewählte Ausgabe','Beim Programmstart','Während der Präsentation'):
                self.assertEqual(by_label[heading].options['style'],'SettingsGroup.TLabelframe')
            for heading in ('Anzeigename','Zugeordneter Bildschirm','Hintergrund für Textfolien','Manuelle Fensterposition'):
                self.assertEqual(by_label[heading].options['style'],'SettingsField.TLabel')
            footer=save.parent.parent
            self.assertEqual(footer.pack.call_args.kwargs['pady'],(22,0))
            divider=next(item for item in widgets if item.parent is footer and item is not save.parent)
            self.assertEqual(divider.pack.call_args.kwargs['pady'],(0,12))
            self.assertIs(save.parent,cancel.parent)
            self.assertLess(widgets.index(cancel),widgets.index(save))
            save.options['command']()
            self.assertEqual(a.cfg['output_control'],dict(startup_open=False,startup_black=True,topmost=False,keep_minimized=True))
            self.assertEqual(a.configure_outputs.call_args.args[1],{'Beamer':False,'Stage':True,'Zusatz':False})
            self.assertEqual(a.cfg['song_settings'],{'outputs':{'Stage':{'section':'on'}}})
            a.prefs.assert_called_once()

    def test_manual_geometry_only_for_unassigned_output_and_preserved_on_switch(self):
        from unittest.mock import Mock,patch
        from display_tools import DisplayTools
        from output_profiles import load_outputs
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        widgets=[]
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs;item.parent=args[0]
            idx=[0];selection=['Beamer']
            def current(*args):
                if args:idx[0]=args[0]
                return idx[0]
            def select(key):selection[:]=[key]
            item.current.side_effect=current;item.selection_set.side_effect=select
            item.selection.side_effect=lambda:tuple(selection)
            widgets.append(item);return item
        a=Mock();a.cfg={'display_assignments':{'Beamer':'projector','Stage':'missing'}}
        a.output_profiles=load_outputs({})
        a.headers={p['id']:Var(value=False) for p in a.output_profiles}
        a.geometry={n:Var(value='800x450+40+60') for n in a.headers}
        a.behavior=Var(value='Schwarz');a.windows={};a.guarded.side_effect=lambda fn:fn()
        with patch.multiple('display_tools.tk',StringVar=Var,BooleanVar=Var), \
             patch.multiple('display_tools.ttk',Frame=widget,Label=widget,Button=widget,Treeview=widget,Entry=widget,Combobox=widget,Checkbutton=widget,LabelFrame=widget,Scrollbar=widget,Separator=widget), \
             patch('display_tools.list_displays',return_value=[self.projector]):
            DisplayTools.display_settings(a)
            label=next(item for item in widgets if item.options.get('text')=='Manuelle Fensterposition')
            panel=label.parent
            combo=next(item for item in widgets if any(call.args[0]=='<<ComboboxSelected>>' for call in item.bind.call_args_list))
            change=next(call.args[1] for call in combo.bind.call_args_list if call.args[0]=='<<ComboboxSelected>>')
            self.assertEqual(combo.current(),1)
            panel.pack.assert_not_called();panel.pack_forget.assert_called()
            combo.current(0);change()
            panel.pack.assert_called_once()
            entry=next(item for item in widgets if item.parent is panel and 'textvariable' in item.options)
            entry.options['textvariable'].set('900x500+20+30')
            combo.current(1);change()
            panel.pack_forget.assert_called()
            tree=next(item for item in widgets if item.options.get('show')=='tree')
            choose=next(call.args[1] for call in tree.bind.call_args_list if call.args[0]=='<<TreeviewSelect>>')
            tree.selection_set('Stage');choose()
            self.assertGreater(combo.current(),0)  # missing but still assigned
            self.assertEqual(panel.pack.call_count,1)
            tree.selection_set('Zusatz');choose()
            self.assertEqual(combo.current(),0)
            self.assertEqual(panel.pack.call_count,2)
            tree.selection_set('Beamer');choose()
            self.assertEqual(combo.current(),1)
            self.assertEqual(entry.options['textvariable'].get(),'900x500+20+30')
            save=next(item for item in widgets if item.options.get('text')=='Speichern')
            save.options['command']()
            self.assertEqual(a.configure_outputs.call_args.args[2]['Beamer'],'900x500+20+30')
