import tempfile, unittest, tkinter as tk
from pathlib import Path
from unittest.mock import patch, Mock
import app
from studio_ui import check_plan, format_timer, slide_heading
from slide_browser import grid_metrics, section_color
from workspace_style import palette, PlanBrowser
from font_size_controls import font_size_options
from plan_groups import group_start, group_end, insertion_index, move_entry, drag_entry, drag_boundary
from dialog_tools import passage_reference
from editing_tools import validate_song, section_category, section_color, contrast

class StudioFeatures(unittest.TestCase):
    def test_appearance_switch_syncs_selection_and_saves_without_live_changes(self):
        from studio_ui import StudioUI
        a=Mock(appearance='light',cfg={},ui_palette=palette('light'))
        a.r.winfo_children.return_value=[]
        a.apply_appearance_style.side_effect=lambda:a.ui_palette.update(palette(a.appearance))
        for expected,label in (('dark','Dunkel'),('light','Hell')):
            StudioUI.switch_appearance(a)
            self.assertEqual(a.cfg['appearance'],expected)
            self.assertEqual(a.appearance,expected)
            a.appearance_selection.set.assert_called_with(label)
            self.assertEqual(a.ui_palette['bg'],palette(expected)['bg'])
        self.assertEqual(a.prefs.call_count,2)
        a.go.assert_not_called();a.black.assert_not_called()

    def test_presentation_design_custom_colors_only_and_legacy_theme(self):
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value;self.traces=[]
            def get(self):return self.value
            def set(self,value):
                self.value=value
                for fn in self.traces:fn()
            def trace_add(self,mode,fn):self.traces.append(fn)
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs
            item.configure.side_effect=lambda **kw:item.options.update(kw)
            widgets.append(item);return item
        a=Mock();a.cfg={'presentation_theme':'Studio'}
        a.theme_names=tuple(app.THEMES);a.ui_palette=palette('light')
        a.bg=Var(value='#123456');a.fg=Var(value='#FEDCBA');a.font=Var(value='Arial');a.size=Var(value=48)
        a.guarded.side_effect=lambda fn:fn()
        with patch.multiple('app.tk',StringVar=Var,Label=widget), \
             patch.multiple('app.ttk',Frame=widget,Label=widget,Button=widget,Combobox=widget,Spinbox=widget,Style=Mock()), \
             patch('tkinter.font.families',return_value=('Arial',)),patch('tkinter.font.Font'), \
             patch('tkinter.colorchooser.askcolor',return_value=(None,'#334455')) as picker:
            app.App.design(a)
            combo=next(x for x in widgets if 'Benutzerdefiniert' in x.options.get('values',[]))
            theme=combo.options['textvariable']
            self.assertNotIn('Eigenes',combo.options['values'])
            fonts=next(x for x in widgets if x.options.get('values')==['Arial'])
            size=next(x for x in widgets if x.options.get('values')==font_size_options(18,90))
            for control in (combo,fonts,size):
                self.assertEqual(control.options['width'],20)
                control.pack.assert_called_once_with(side='right')
            buttons=[x for x in widgets if x.options.get('text')=='Farbe wählen']
            labels=[x for x in widgets if x.options.get('text') in ('Hintergrund','Textfarbe')]
            swatches=[x for x in widgets if x.options.get('width')==12]
            self.assertEqual(len(buttons),2)
            self.assertTrue(all(x.options['state']=='disabled' for x in buttons))
            self.assertTrue(all(x.options['style']=='DialogMuted.TLabel' for x in labels))
            self.assertTrue(all(x.options['bg']==a.ui_palette['well'] for x in swatches))
            buttons[0].options['command']();picker.assert_not_called()
            theme.set('Benutzerdefiniert')
            self.assertTrue(all(x.options['state']=='normal' for x in buttons))
            self.assertEqual(swatches[0].options['bg'],'#123456')
            buttons[0].options['command']();picker.assert_called_once()
            self.assertEqual(swatches[0].options['bg'],'#334455')
            theme.set('Blau')
            self.assertTrue(all(x.options['state']=='disabled' for x in buttons))
            theme.set('Benutzerdefiniert')
            self.assertEqual(swatches[0].options['bg'],'#334455')
            next(x for x in widgets if x.options.get('text')=='Anwenden').options['command']()
            self.assertEqual(a.cfg['presentation_theme'],'Eigenes')
            self.assertEqual(a.bg.get(),'#334455')
            widgets.clear();app.App.design(a)
            combo=next(x for x in widgets if 'Benutzerdefiniert' in x.options.get('values',[]))
            self.assertEqual(combo.options['textvariable'].get(),'Benutzerdefiniert')
            self.assertTrue(all(x.options['state']=='normal' for x in widgets if x.options.get('text')=='Farbe wählen'))

    def test_song_context_menu_only_contains_text_and_image_direction(self):
        from editing_tools import EditingTools
        a=Mock();a.idx.return_value=0;event=Mock();widget=Mock()
        for row in ({'kind':'song','title':'Lied','song':{'metadata':{}}},
                    {'kind':'combination','title':'Kombination','content':{'kind':'song','song':{}}},
                    {'kind':'song','title':'Fehlt','song':None}):
            a.rows=[row]
            EditingTools.context_selected(a,event,widget)
            items=a.modern_menu.call_args.args[2];labels=[label for _,label,_ in items]
            self.assertNotIn('Lied-Einstellungen …',labels)
            if row.get('song'):
                self.assertIn('Liedtext und Reihenfolge bearbeiten …',labels)
                self.assertIn('Bildregie konfigurieren …',labels)
                self.assertIn('Hintergrundbild auswählen …',labels)
            if row['kind']=='song' and not row.get('song'):
                self.assertNotIn('Fehlende .sng-Datei zuordnen …',labels)
                self.assertNotIn('Im Liederordner suchen',labels)
                self.assertNotIn('Lied aus Bibliothek zuordnen …',labels)
                next(fn for _,label,fn in items if label=='Lied zuordnen / neu erstellen …')()
                a.assign_song.assert_called_once_with(row)

    def test_assignment_save_choice_local_or_cancel_preserves_original_target(self):
        from editing_tools import EditingTools
        row={'kind':'song','song':None,'title':'Fehlt','churchtools_origin':{'base':'https://example.church.tools/api','song_id':1,'arrangement_id':2}}
        item={'metadata':{'Title':'Richtig'},'sections':[{'label':'Vers 1','text':'Text'}],'order':['Vers 1']}
        a=Mock();a.rows=[row];a.db.execute.return_value.fetchone.return_value=None
        done=Mock()
        with patch('editing_tools.mb.askyesnocancel',return_value=None):
            EditingTools.save_assigned_choice(a,row,item,a.r,done)
        a.store.assert_not_called();a.replace_assigned_song.assert_not_called();done.assert_not_called()
        with patch('editing_tools.mb.askyesnocancel',return_value=False):
            EditingTools.save_assigned_choice(a,row,item,a.r,done)
        saved=a.replace_assigned_song.call_args.args[2]
        self.assertEqual(saved['churchtools_origin'],row['churchtools_origin'])
        self.assertTrue(saved['churchtools_pending']);done.assert_called_once()
        a.store.assert_called_once()
        with patch('editing_tools.mb.showwarning') as warning:
            EditingTools.assign_song(a,dict(row))
        warning.assert_called_once()
    def test_native_assignment_dialog_local_or_new(self):
        from editing_tools import EditingTools
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            row={'kind':'song','song':None,'title':'Fehlt'}
            a=Mock();a.r=root;a.rows=[row];a.cfg={};a.dialog_window.side_effect=lambda *args,**kw:tk.Toplevel(root)
            EditingTools.assign_song(a,row)
            w=root.winfo_children()[-1];frame=w.winfo_children()[0]
            buttons={x.cget('text'):x for x in frame.winfo_children() if isinstance(x,app.ttk.Button)}
            with patch('tkinter.filedialog.askopenfilename',return_value='') as picker:
                buttons['Lokal suchen …'].invoke();picker.assert_called_once()
            a.save_assigned_choice.assert_not_called()
            buttons['Neues Lied anlegen …'].invoke();a.new.assert_called_once_with(assign_row=row)
        finally:root.destroy()

    def test_local_sng_assignment_uses_database_not_export(self):
        import json,sqlite3
        from importer import song
        from editing_tools import EditingTools
        raw=('#Title=Lokales Lied\n#(c)=Copyright\n#CCLI-Lizenz=123\n'
             '#VerseOrder=Vers 1,Refrain,Vers 1\n---\nVers 1\nText A\n---\nRefrain\nText B\n').encode('utf-8-sig')
        parsed=song(raw)
        origin={'base':'https://example.church.tools/api','song_id':7,'arrangement_id':9}
        for target in (None,origin):
            with self.subTest(target=target),sqlite3.connect(':memory:') as db:
                db.execute('CREATE TABLE songs(title TEXT PRIMARY KEY,data TEXT)')
                row={'kind':'song','title':'Fehlt','song':None,'warning':'SNG fehlt','outputs':['Stage']}
                if target:row['churchtools_origin']=target
                a=Mock();a.rows=[row];a.db=db
                a.store.side_effect=lambda *args,**kwargs:app.App.store(a,*args,**kwargs)
                a.replace_assigned_song.side_effect=lambda *args:EditingTools.replace_assigned_song(a,*args)
                done=Mock()
                with patch('churchtools_writeback.sng_bytes',side_effect=ValueError('Export nicht möglich')) as export, \
                        patch('churchtools_client.ChurchTools') as client, \
                        patch('editing_tools.mb.askyesnocancel',return_value=False), \
                        patch('editing_tools.mb.askyesno',return_value=True):
                    EditingTools.save_assigned_choice(a,row,parsed,a.r,done,filename='Lokal.sng')
                export.assert_not_called();client.assert_not_called();done.assert_called_once()
                saved=json.loads(db.execute('SELECT data FROM songs WHERE title=?',('Lokales Lied',)).fetchone()[0])
                self.assertEqual(saved['metadata'],parsed['metadata'])
                self.assertEqual(saved['order'],parsed['order'])
                self.assertEqual(a.rows[0]['song'],saved)
                self.assertEqual(a.rows[0]['outputs'],['Stage'])
                self.assertNotIn('warning',a.rows[0])
                if target:
                    self.assertEqual(saved['churchtools_origin'],target)
                    self.assertTrue(saved['churchtools_pending'])
                else:self.assertNotIn('churchtools_origin',saved)

    def test_remote_assignment_validates_only_after_remote_choice(self):
        from editing_tools import EditingTools
        row={'kind':'song','song':None,'title':'Fehlt','churchtools_origin':{'base':'https://example.church.tools/api','song_id':7,'arrangement_id':9}}
        item={'metadata':{'Title':'Test','Notiz':'Zeile 1\nZeile 2'},'sections':[{'label':'Vers 1','text':'Text'}],'order':['Vers 1']}
        a=Mock();a.rows=[row];done=Mock()
        with patch('churchtools_client.ChurchTools') as client,patch('editing_tools.mb.askyesnocancel',return_value=True) as choice:
            with self.assertRaisesRegex(ValueError,'Notiz.*Lokal speichern'):
                EditingTools.save_assigned_choice(a,row,item,a.r,done)
        choice.assert_called_once();client.assert_not_called()
        a.store.assert_not_called();a.replace_assigned_song.assert_not_called();done.assert_not_called()

    def test_assignment_replaces_exact_row_keeps_routing_and_correct_origin(self):
        from editing_tools import EditingTools
        original={'kind':'song','title':'Import-Titel','song':None,'warning':'Fehlt',
                  'outputs':['Stage'],'properties':{'FileName':'old.sng'},'resolved_file':'old.sng',
                  'churchtools_origin':{'song_id':1,'arrangement_id':2}}
        parsed={'metadata':{'Title':'Richtig'},'sections':[{'label':'Vers 1','text':'Testtext'}],'order':['Vers 1']}
        prior=dict(original);a=Mock();a.rows=[prior,original,{'kind':'note','title':'Weiter'}]
        EditingTools.replace_assigned_song(a,original,'Richtig',parsed,'Intern')
        self.assertIs(a.rows[0],prior);self.assertEqual(len(a.rows),3)
        assigned=a.rows[1];self.assertEqual(assigned['title'],'Import-Titel')
        self.assertEqual(assigned['outputs'],['Stage']);self.assertEqual(assigned['properties'],original['properties'])
        self.assertNotIn('warning',assigned);self.assertNotIn('resolved_file',assigned);self.assertNotIn('churchtools_origin',assigned)
        self.assertEqual(assigned['song'],parsed);self.assertIsNot(assigned['song'],parsed)
        a.append.assert_not_called();a.go.assert_not_called();a.refresh.assert_called_once_with(1)
        a.record_undo.assert_called_once();a.store.assert_not_called()
        a.rows=[original];ct=dict(parsed,churchtools_origin={'base':'https://example.church.tools','song_id':3,'arrangement_id':4})
        EditingTools.replace_assigned_song(a,original,'Richtig',ct,'ChurchTools')
        self.assertEqual(a.rows[0]['churchtools_origin'],ct['churchtools_origin'])
        self.assertNotEqual(a.rows[0]['churchtools_origin'],original['churchtools_origin'])
        a.rows=[original]
        EditingTools.replace_assigned_song(a,original,'Richtig',parsed,'Unterordner/Lied.sng','/Lieder')
        self.assertEqual(a.rows[0]['resolved_source'],'song_folder')
        self.assertEqual(a.rows[0]['resolved_file'],str(Path('/Lieder')/'Unterordner/Lied.sng'))

    def test_assignment_rejects_stale_or_invalid_selection(self):
        from editing_tools import EditingTools
        row={'kind':'song','song':None,'title':'Fehlt','warning':'Fehlt'}
        a=Mock();a.rows=[row]
        with self.assertRaises(ValueError):EditingTools.replace_assigned_song(a,row,'Ungültig',{'metadata':{},'sections':[],'order':[]},'Intern')
        a.record_undo.assert_not_called();a.refresh.assert_not_called();self.assertIs(a.rows[0],row)
        a.rows=[dict(row)]
        with self.assertRaises(ValueError):EditingTools.replace_assigned_song(a,row,'Ungültig',{},'Intern')
        a.record_undo.assert_not_called()

    def test_native_library_assignment_and_cancel(self):
        import json,sqlite3
        from editing_tools import EditingTools
        from song_folder import init_folder_index
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE songs(title TEXT PRIMARY KEY,data TEXT)');init_folder_index(db)
        item={'metadata':{'Title':'Richtig'},'sections':[{'label':'Vers 1','text':'Testtext'}],'order':['Vers 1']}
        db.execute('INSERT INTO songs VALUES(?,?)',('Richtig',json.dumps(item)))
        row={'kind':'song','title':'Fehlt','song':None,'warning':'Fehlt'}
        a=Mock();a.r=root;a.db=db;a.cfg={};a.ui_palette=palette('light');a.rows=[row]
        a.churchtools_url='';a.churchtools_token=''
        a.dialog_window.side_effect=lambda *args,**kwargs:tk.Toplevel(root)
        a.guarded.side_effect=lambda fn:fn();a.replace_assigned_song.side_effect=lambda *args:EditingTools.replace_assigned_song(a,*args)
        def widgets(w):
            for child in w.winfo_children():
                yield child;yield from widgets(child)
        try:
            with patch('churchtools_connection.load_connection',return_value=('','')):
                app.App.library(a,assign_row=row)
            w=root.winfo_children()[-1];root.update()
            buttons={x.cget('text'):x for x in widgets(w) if isinstance(x,app.ttk.Button)}
            self.assertIn('Lied zuordnen',buttons);self.assertNotIn('Zum Ablauf hinzufügen',buttons)
            buttons['Abbrechen'].invoke();self.assertIs(a.rows[0],row);a.replace_assigned_song.assert_not_called()
            with patch('churchtools_connection.load_connection',return_value=('','')):
                app.App.library(a,assign_row=row)
            w=root.winfo_children()[-1];root.update()
            from workspace_style import SourceSwitch
            source=next(x for x in widgets(w) if isinstance(x,SourceSwitch))
            self.assertEqual(source.variable.get(),'ChurchTools')
            source.choose(1);root.update()
            self.assertEqual(source.variable.get(),'Lokale Lieder')
            table=next(x for x in widgets(w) if isinstance(x,app.ttk.Treeview));table.selection_set(table.get_children()[0]);root.update()
            next(x for x in widgets(w) if isinstance(x,app.ttk.Button) and x.cget('text')=='Lied zuordnen').invoke()
            self.assertEqual(a.rows[0]['song'],item);self.assertEqual(len(a.rows),1);a.append.assert_not_called();a.go.assert_not_called()
        finally:db.close();root.destroy()

    def test_rename_plan_title_preserves_content(self):
        from types import SimpleNamespace
        from editing_tools import EditingTools
        row={'kind':'image','title':'341','path':'/images/341.jpg'}
        a=SimpleNamespace(rows=[row],record_undo=Mock(),refresh=Mock(),status=Mock())
        self.assertTrue(EditingTools.rename_plan_title(a,row,' Weihnachtsbild '))
        self.assertEqual(row,{'kind':'image','title':'Weihnachtsbild','path':'/images/341.jpg'})
        a.record_undo.assert_called_once_with('Titel geändert: 341 → Weihnachtsbild')
        a.refresh.assert_called_once_with(0)
        self.assertFalse(EditingTools.rename_plan_title(a,row,'Weihnachtsbild'))
        for value in ('','   ','x'*201):
            with self.assertRaises(ValueError):EditingTools.rename_plan_title(a,row,value)
        with self.assertRaises(ValueError):EditingTools.rename_plan_title(a,dict(row),'Andere Position')
        note={'kind':'note','title':'Ursprünglicher Text'}
        a.rows=[note]
        EditingTools.rename_plan_title(a,note,'Neuer Name')
        self.assertEqual(note['body'],'Ursprünglicher Text')
        self.assertEqual(note['title'],'Neuer Name')
        bible={'kind':'bible_reference','title':'Johannes 3,16','reference':'Johannes 3,16'}
        a.rows=[bible]
        EditingTools.rename_plan_title(a,bible,'Lesung')
        self.assertEqual(bible['reference'],'Johannes 3,16')

    def test_named_undo_confirmation(self):
        from types import SimpleNamespace
        a=SimpleNamespace(rows=[{'title':'Lied A'}],idx=lambda:0,undo_button=Mock(),r=Mock(),refresh=Mock(),status=Mock())
        a.clear_undo=lambda:app.App.clear_undo(a)
        app.App.record_undo(a,'Position entfernt: Lied A')
        a.undo_button.configure.assert_called_with(state='normal')
        a.rows.clear()
        with patch.object(app.mb,'askyesno',return_value=False) as confirm:
            app.App.undo(a)
            self.assertIn('Position entfernt: Lied A',confirm.call_args.args[1])
            self.assertEqual(confirm.call_args.kwargs['default'],app.mb.NO)
        self.assertEqual(a.rows,[])
        a.refresh.assert_not_called()
        with patch.object(app.mb,'askyesno',return_value=True):
            app.App.undo(a)
        self.assertEqual(a.rows,[{'title':'Lied A'}])
        self.assertIsNone(a.undo_rows)
        a.undo_button.configure.assert_called_with(state='disabled')
        a.refresh.assert_called_once_with(0)
        with patch.object(app.mb,'askyesno') as confirm:
            app.App.undo(a)
            confirm.assert_not_called()

    def test_song_live_monitor_layout(self):
        from types import SimpleNamespace
        a=Mock()
        a.monitor_output='Beamer'
        a.output_name.side_effect=lambda n:n
        a.same_live_content=app.App.same_live_content
        a.copy_song_surface=app.App.copy_song_surface
        a.show_monitor_choices=lambda *args:app.App.show_monitor_choices(a,*args)
        a.direction_secondary={}
        a.direction_monitor_choices={}
        a.direction_selectors={'live':Mock()}
        payload=('', 'Liedtext','#101820','#ffffff','Arial',48,'song','')
        beamer=SimpleNamespace(mode='text',payload=payload,rich_runs=None)
        stage=SimpleNamespace(mode='text',payload=payload,rich_runs=None)
        prepared={'Beamer':(Mock(),beamer),'Stage':(Mock(),stage)}
        app.App.sync_song_live_monitors(a,prepared,['Beamer','Stage'])
        a.direction_monitor_layout.assert_called_with('live',False)
        a.live_monitor_title.set.assert_called_with('Live · Beamer / Stage')
        a.live.text_slide.assert_called_with(*payload,rich_runs=None)
        stage.payload=payload[:-1]+('ALS NÄCHSTES · Vers 2',)
        app.App.sync_song_live_monitors(a,prepared,['Beamer','Stage'])
        a.direction_monitor_layout.assert_called_with('live',True)
        a.live_monitor_title.set.assert_called_with('Live · Beamer / Stage')
        a.direction_monitor_layout.return_value.text_slide.assert_called_with(*stage.payload,rich_runs=None)
        stage.payload=payload
        beamer.mode='image';beamer.original=object()
        app.App.sync_song_live_monitors(a,prepared,['Beamer','Stage'])
        a.direction_monitor_layout.assert_called_with('live',True)
        a.live.image_slide.assert_called_with(beamer.original)
        beamer.mode='text'
        app.App.sync_song_live_monitors(a,prepared,['Beamer','Stage'])
        a.direction_monitor_layout.assert_called_with('live',False)
        app.App.sync_song_live_monitors(a,{'Stage':prepared['Stage']},['Stage'])
        a.direction_monitor_layout.assert_called_with('live',False)
        a.live_monitor_title.set.assert_called_with('Live · Stage')
        extra=SimpleNamespace(mode='text',payload=payload[:-1]+('Foyer',),rich_runs=None)
        stage.payload=payload[:-1]+('Stage',)
        prepared['output-extra']=(Mock(),extra)
        app.App.sync_song_live_monitors(a,prepared,list(prepared))
        self.assertEqual(a.direction_monitor_choices['live'][0],['Stage','output-extra'])
        a.direction_panels={'live':(Mock(),Mock())}
        app.App.change_secondary_monitor(a,'live',1)
        self.assertEqual(a.direction_secondary['live'],'output-extra')
        a.direction_panels['live'][1].text_slide.assert_called_with(*extra.payload,rich_runs=None)
    def test_live_heading_uses_actual_routes_even_with_one_preview_panel(self):
        a=Mock();a.close_pending=False;a.monitor_output='Beamer'
        a.output_profiles=[{'id':'Beamer','name':'Beamer'},{'id':'Stage','name':'Stagemonitor (Samsung)'},{'id':'foyer','name':'Foyer'}]
        a.output_name.side_effect=lambda n:app.App.output_name(a,n)
        a.direction_panels={'live':(Mock(),Mock())}
        a.direction_secondary={};a.direction_monitor_choices={}
        a.direction_monitor_layout.side_effect=lambda *args:app.App.direction_monitor_layout(a,*args)
        a.targets={p['id']:Mock() for p in a.output_profiles}
        a.windows={n:(Mock(),Mock()) for n in a.targets}
        a.window.side_effect=lambda n,*args,**kwargs:a.windows[n]
        a.idx.return_value=0;a.parts.curselection.return_value=(0,)
        a.rows=[{'kind':'bible','title':'Lukas 1,38'}];a.slides=[('Lukas 1,38','Beispieltext')]
        a.colors.return_value=('#000000','#FFFFFF');a.slide_payload.return_value=()
        a.output_screens.return_value={};a.behavior.get.return_value='Schwarz'
        a.row_outputs.return_value=['Beamer','Stage']
        app.App.go(a)
        a.live_monitor_title.set.assert_called_with('Live · Beamer / Stagemonitor (Samsung)')
        a.direction_monitor_layout.assert_called_with('live',False)
        # Reflow or previewing a different position must not overwrite live routing.
        a.row_outputs.return_value=['foyer']
        app.App.direction_monitor_layout(a,'live',False)
        a.live_monitor_title.set.assert_called_with('Live · Beamer / Stagemonitor (Samsung)')
        a.output_profiles[1]['name']='Bühne'
        app.App.update_live_monitor_title(a)
        a.live_monitor_title.set.assert_called_with('Live · Beamer / Bühne')
        app.App.go(a)
        a.live_monitor_title.set.assert_called_with('Live · Foyer')

    def test_plan_content_colors(self):
        from workspace_style import plan_row_colors
        for mode in ('light','dark'):
            p=palette(mode)
            kinds=('song','image','presentation','bible_reference','countdown')
            normal=[plan_row_colors(p,k) for k in kinds]
            self.assertEqual(len({colors[0] for colors in normal}),len(kinds))
            selected_colors=[plan_row_colors(p,k,selected=True) for k in kinds]
            self.assertEqual(len({colors[0] for colors in selected_colors}),len(kinds))
            self.assertTrue(all(active[0] not in {other[0] for other in normal} for active in selected_colors))
            for k,colors in zip(kinds,normal):
                active=plan_row_colors(p,k,selected=True)
                self.assertNotEqual(active[0],colors[0])
                self.assertEqual(active[1:3],colors[1:3])
                self.assertEqual(active[3],p['accent'])
            for selected in (False,True):
                self.assertEqual(plan_row_colors(p,'song',selected=selected,error=True),(p['danger'],p['red'],p['red'],p['red']))
            self.assertEqual(plan_row_colors(p,'song',selected=False,error=False)[3],'')
            self.assertEqual(plan_row_colors(p,'combination')[0],p['combo'])
            self.assertIsNotNone(plan_row_colors(p,'bible_reference')[0])
            self.assertIsNotNone(plan_row_colors(p,'countdown')[0])
            self.assertEqual(plan_row_colors(p,'note',selected=True)[0],p['raised'])
    def test_missing_song_error_label_has_red_background_and_white_text(self):
        from workspace_style import draw_song_error_label
        canvas=Mock()
        font=Mock();font.measure.side_effect=lambda text:len(text)*7
        draw_song_error_label(canvas,40,37,240,font)
        self.assertEqual(canvas.create_polygon.call_args.kwargs['fill'],'#AE344B')
        self.assertEqual(canvas.create_text.call_args.kwargs['fill'],'#FFFFFF')
        self.assertEqual(canvas.create_text.call_args.kwargs['text'],'Lied · .sng fehlt / ungültig')
        canvas.reset_mock()
        draw_song_error_label(canvas,40,37,75,font)
        self.assertLessEqual(max(canvas.create_polygon.call_args.args[::2]),115)
        self.assertTrue(canvas.create_text.call_args.kwargs['text'].endswith('…'))
        canvas.reset_mock()
        draw_song_error_label(canvas,40,37,5,font)
        canvas.create_polygon.assert_not_called();canvas.create_text.assert_not_called()
    def test_playback_badge_priority_and_width(self):
        from workspace_style import draw_playback_label
        c=Mock();font=Mock();font.measure.side_effect=lambda text:len(text)*7
        track={'title':'Sehr langer Name der Playback-Datei.wav'}
        draw_playback_label(c,40,59,160,font,track,'#204A74')
        self.assertEqual(c.create_polygon.call_args_list[0].kwargs['fill'],'#694596')
        self.assertEqual(c.create_text.call_args_list[0].kwargs['text'],'Playback')
        self.assertTrue(c.create_text.call_args_list[1].kwargs['text'].endswith('…'))
        c.reset_mock();draw_playback_label(c,40,59,84,font,track,'#204A74')
        self.assertEqual(c.create_text.call_count,1)
        self.assertEqual(c.create_text.call_args.kwargs['text'],'Playback')
        c.reset_mock();draw_playback_label(c,40,59,5,font,track,'#204A74')
        c.create_text.assert_not_called();c.create_polygon.assert_not_called()

    def test_plan_playback_badge_preserves_image_direction_output_hint_and_offsets(self):
        from types import SimpleNamespace
        from audio_playback_tools import detach_playback
        track={'kind':'media','media_type':'audio','title':'Instrumental.wav','path':'/test.wav'}
        song={'kind':'song','title':'Lied','song':{'metadata':{}},'playback':track,
              'image_direction':{'0':'/image.jpg'},'outputs':['Stage']}
        ordinary={'kind':'song','title':'Anderes Lied','song':{'metadata':{}}}
        a=SimpleNamespace(rows=[song,ordinary],row_output_hint=lambda row:'Nur Stagemonitor' if row.get('outputs') else '')
        class Browser:
            base_height=PlanBrowser.base_height
            row_offsets=PlanBrowser.row_offsets
            row_at=PlanBrowser.row_at
            render=PlanBrowser.render
        b=Browser();b.app=a;b.items=['Lied','Anderes Lied'];b.selected=0;b.row_height=56;b.child_height=44
        b.p=palette('light');b.canvas=Mock();b.canvas.winfo_width.return_value=300;b.canvas.winfo_height.return_value=300
        b.title_font=Mock();b.title_font.measure.side_effect=lambda text:len(text)*7
        b.meta_font=b.title_font;b.cancel_render=Mock();b.dragging=False
        for theme in ('light','dark'):
            b.p=palette(theme);b.canvas.reset_mock();b.render()
            self.assertEqual(b.row_offsets(),[0,104,160])
            self.assertEqual(b.row_at(90),0);self.assertEqual(b.row_at(105),1)
            labels={call.kwargs['text']:call.args[1] for call in b.canvas.create_text.call_args_list}
            self.assertEqual(labels['Bildregie aktiv'],37)
            self.assertEqual(labels['Playback'],59)
            self.assertEqual(labels['Instrumental.wav'],59)
            self.assertEqual(labels['Nur Stagemonitor'],83)
        detach_playback(a.rows,song);b.items.insert(1,'Audio');b.canvas.reset_mock();b.render()
        self.assertEqual(b.row_offsets(),[0,80,136,192])
        labels=[call.kwargs['text'] for call in b.canvas.create_text.call_args_list]
        self.assertNotIn('Playback',labels);self.assertIn('Audio',labels)

    def test_event_attachment_heading_colors(self):
        from workspace_style import heading_colors
        for mode in ('light','dark'):
            p=palette(mode)
            ordinary={'kind':'heading','title':'Lieder'}
            imported={'kind':'heading','title':'Event-Anhänge'}
            renamed={'kind':'heading','title':'Anhänge','churchtools_attachment_group':True}
            self.assertNotEqual(heading_colors(p,ordinary),heading_colors(p,imported))
            self.assertEqual(heading_colors(p,imported),heading_colors(p,renamed))
            self.assertEqual(heading_colors(p,ordinary),('#E7D1B9','#51352A'))

    def test_output_preview_aspect_and_coordinates(self):
        from slide_layout import output_preview_rects,geometry_size,same_output_aspect
        self.assertEqual(geometry_size('1280x1024-100+0'),(1280,1024))
        self.assertIsNone(geometry_size('0x540+0+0'))
        self.assertTrue(same_output_aspect((1920,1080),(1280,720)))
        self.assertFalse(same_output_aspect((1920,1080),(1280,1024)))
        for size in ((1920,1080),(1280,1024),(1920,1200),(1080,1920)):
            actual,actual_slide=output_preview_rects(*size)
            for box in ((500,500),(300,150),(150,300)):
                screen,slide=output_preview_rects(*box,size)
                scale=screen[2]/actual[2]
                self.assertAlmostEqual(screen[3],actual[3]*scale)
                self.assertAlmostEqual(slide[0]-screen[0],actual_slide[0]*scale)
                self.assertAlmostEqual(slide[1]-screen[1],actual_slide[1]*scale)
                self.assertAlmostEqual(slide[2],actual_slide[2]*scale)
                self.assertAlmostEqual(slide[3],actual_slide[3]*scale)
    def test_shared_slide_geometry(self):
        from slide_layout import slide_rect
        self.assertEqual(slide_rect(0,0,960,540),(0,0,960,540))
        self.assertEqual(slide_rect(0,0,800,600),(0,75,800,450))
        self.assertEqual(slide_rect(0,0,1920,1080),(0,0,1920,1080))
    def test_shared_text_rendering(self):
        from slide_layout import draw_text_region, slide_rect
        from tkinter import font as tkfont
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No display: '+str(e))
        root.withdraw()
        try:
            canvas=tk.Canvas(root)
            payload=('Vers 1','Eine lange Zeile, die bei kleinen Kacheln nicht anders umbrechen darf.\nZweite  Zeile.\nDritte Zeile.','#123456','#ffffff','Arial',48,'song','')
            def render(w,h):
                canvas.delete('all')
                x,y,vw,vh=slide_rect(0,0,w,h);scale=vw/960
                fonts=draw_text_region(canvas,payload,x,y,vw,vh,scale)
                items=[i for i in canvas.find_all() if canvas.type(i)=='text']
                return [(canvas.itemcget(i,'text'),tuple(round((v-o)/scale,5) for v,o in zip(canvas.coords(i),(x,y))),abs(int(tkfont.nametofont(canvas.itemcget(i,'font'),root=root).cget('size')))) for i in items]
            ref=render(960,540)
            for w,h in ((140,90),(320,180),(720,405),(1920,1080),(800,600)):
                result=render(w,h)
                self.assertEqual([x[:2] for x in result],[x[:2] for x in ref])
                scale=slide_rect(0,0,w,h)[2]/960
                self.assertEqual([x[2] for x in result],[max(1,round(x[2]*scale)) for x in ref])
            self.assertIn('Zweite  Zeile.',[x[0] for x in ref])
            # Rich-note wrapping must also be independent of thumbnail scale.
            note=('', 'Notiz','#123456','#ffffff','Arial',48,'note','')
            runs=[{'text':'Eine formatierte Zeile mit mehreren Worten.','size':48,'bold':True}]
            def rich(w,h):
                canvas.delete('all')
                fonts=draw_text_region(canvas,note,0,0,w,h,w/960,rich_runs=runs)
                return [canvas.itemcget(i,'text') for i in canvas.find_all() if canvas.type(i)=='text']
            self.assertEqual(rich(240,135),rich(960,540))
        finally:root.destroy()
    def test_bible_passage_reference(self):
        self.assertEqual(passage_reference('Johannes',3,[18,17,16],'TEST'),'Johannes 3,16-18 (TEST)')
        self.assertEqual(passage_reference('1. Mose',1,[1],'TEST'),'1. Mose 1,1 (TEST)')
        self.assertEqual(len(app.BOOKS),66)
        with self.assertRaises(ValueError):passage_reference('Johannes',3,[],'TEST')
        with self.assertRaises(ValueError):passage_reference('Johannes',3,[16,18],'TEST')
        with self.assertRaises(ValueError):passage_reference('Johannes',3,[16],'')
        import sqlite3
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[('TEST',43,3,n,str(n)) for n in range(16,19)])
            self.assertEqual(len(app.bible(db,passage_reference('Johannes',3,[16,17,18],'TEST'),'OTHER')),3)
    def test_native_bible_browser_compact_translation_width(self):
        import sqlite3
        from tkinter import ttk
        from dialog_tools import DialogTools
        from gui_test_tools import wait_for_surface
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        db=sqlite3.connect(':memory:')
        try:
            short='Beispielübersetzung 1905 Unrevidiert'
            long='Sehr lange Übersetzungsbezeichnung ' * 14
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(short,1,1,1,'Erster Testvers'),(long,1,1,1,'Zweiter Testvers')])
            a=DialogTools();a.r=root;a.db=db;a.ui_palette=palette('light');a.version=tk.StringVar(root,value=short)
            a.bible_browser(app.BOOKS)
            w=next(child for child in root.winfo_children() if isinstance(child,tk.Toplevel))
            def walk(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from walk(child)
            trans=next(x for x in walk(w) if isinstance(x,ttk.Combobox) and short in x.cget('values'))
            view=next(x for x in walk(w) if isinstance(x,tk.Text))
            full_name=next(x for x in trans.master.winfo_children() if isinstance(x,ttk.Label) and str(x.cget('textvariable'))==str(trans.cget('textvariable')))
            wait_for_surface(root,view)
            self.assertEqual(trans.get(),short)
            self.assertGreaterEqual(int(trans.cget('width')),28)
            self.assertLessEqual(int(trans.cget('width')),42)
            self.assertLess(trans.winfo_width(),trans.master.winfo_width()-60)
            self.assertEqual(trans.grid_info()['sticky'],'w')
            self.assertIn('Erster Testvers',view.get('1.0','end'))
            trans.set(long);trans.event_generate('<<ComboboxSelected>>');root.update()
            self.assertEqual(trans.get(),long)
            self.assertTrue(full_name.winfo_ismapped())
            self.assertEqual(w.getvar(full_name.cget('textvariable')),long)
            self.assertIn('Zweiter Testvers',view.get('1.0','end'))
            trans.set(short);trans.event_generate('<<ComboboxSelected>>');root.update()
            self.assertIn('Erster Testvers',view.get('1.0','end'))
        finally:
            db.close();root.destroy()
    def test_embedded_bible_browser_navigation_and_verse_layout(self):
        import sqlite3
        from tkinter import ttk
        from dialog_tools import DialogTools
        from gui_test_tools import wait_for_surface
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        db=sqlite3.connect(':memory:')
        try:
            root.geometry('840x540')
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[
                ('TEST',43,3,n,f'Testvers {n}') for n in range(1,21)]+[
                ('TEST',43,4,1,'Anderes Kapitel'),('TEST',1,1,1,'Anderes Buch')])
            a=DialogTools();a.r=root;a.db=db;a.ui_palette=palette('light');a.version=tk.StringVar(root,value='TEST')
            a.bible_editor_initial=lambda ref:(43,3,16,16,'TEST')
            parent=ttk.Frame(root);parent.pack(fill='both',expand=True)
            a.bible_browser(app.BOOKS,row={'reference':'Johannes 3,16 (TEST)'},parent=parent)
            def walk(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from walk(child)
            widgets=list(walk(parent))
            chapters=next(x for x in widgets if isinstance(x,ttk.Combobox) and x.get()=='3')
            books=next(x for x in widgets if isinstance(x,tk.Listbox))
            search=next(x for x in widgets if isinstance(x,ttk.Entry) and not isinstance(x,ttk.Combobox))
            verses=next(x for x in widgets if isinstance(x,tk.Text))
            wait_for_surface(root,verses)
            self.assertLess(chapters.winfo_rootx(),verses.winfo_rootx())
            self.assertLess(books.winfo_rootx(),verses.winfo_rootx())
            self.assertLess(chapters.winfo_rooty(),search.winfo_rooty())
            self.assertLess(search.winfo_rooty(),books.winfo_rooty())
            self.assertGreater(verses.winfo_width(),books.winfo_width())
            self.assertLess(verses.winfo_rooty(),books.winfo_rooty())
            self.assertTrue(verses.tag_ranges('chosen'))
            self.assertEqual(books.get(books.curselection()[0]),'Johannes')
            mark=next(x for x in widgets if isinstance(x,ttk.Button) and x.cget('text')=='Ganzes Kapitel markieren')
            mark.invoke();root.update()
            chosen=verses.tag_ranges('chosen')
            self.assertIn('Testvers 1\n',verses.get(*chosen))
            self.assertIn('Testvers 20\n',verses.get(*chosen))
            chapters.set('4');chapters.event_generate('<<ComboboxSelected>>');root.update()
            self.assertIn('Anderes Kapitel',verses.get('1.0','end'))
            search.insert(0,'Johannes');root.update()
            self.assertIn('Johannes',books.get(0,'end'))
            root.geometry('620x420');root.update()
            self.assertTrue(verses.winfo_ismapped())
            self.assertGreater(verses.winfo_width(),books.winfo_width())
            self.assertTrue(next(x for x in widgets if isinstance(x,ttk.Button) and x.cget('text')=='Übernehmen').winfo_ismapped())
            self.assertTrue(mark.winfo_ismapped())
        finally:
            db.close();root.destroy()
    def test_close_confirmation(self):
        a=Mock()
        a.close_pending=False
        a.native_session=None
        a.finish_close=lambda error=None:app.App.finish_close(a,error)
        a.display_watch_job=None
        a.countdown_preview_job='countdown-id';a.reopen_job='reopen-id'
        a.startup_jobs=['startup-id'];a.r.after.return_value='watch-id'
        window=Mock()
        a.windows={'Beamer':(window,Mock())}
        with patch.object(app.mb,'askokcancel',return_value=False) as confirm:
            self.assertFalse(app.App.close(a))
            self.assertEqual(confirm.call_args.kwargs['default'],app.mb.CANCEL)
        a.autosave.assert_not_called()
        a.remember_manual_output_geometry.assert_not_called()
        a.stop_camera.assert_not_called()
        a.stop_timer.assert_not_called()
        a.r.destroy.assert_not_called()
        a.r.after_cancel.assert_not_called()
        self.assertEqual(a.display_watch_job,'watch-id')
        self.assertFalse(a.close_pending)
        with patch.object(app.mb,'askokcancel',return_value=True):
            self.assertTrue(app.App.close(a))
        a.autosave.assert_called_once()
        a.prefs.assert_called_once()
        a.remember_manual_output_geometry.assert_called_once_with('Beamer',window)
        a.stop_camera.assert_called_once()
        a.stop_timer.assert_called_once()
        a.db.close.assert_called_once()
        a.r.destroy.assert_called_once()
        self.assertEqual([c.args[0] for c in a.r.after_cancel.call_args_list],['watch-id','countdown-id','reopen-id','startup-id'])
        self.assertEqual(a.startup_jobs,[])
    def test_confirmed_close_waits_asynchronously_and_closes_even_if_office_fails(self):
        a=Mock();a.close_pending=False;a.native_session=Mock()
        a.windows={};a.startup_jobs=[]
        a.display_watch_job=None;a.countdown_preview_job=None;a.reopen_job=None
        a.finish_close=lambda error=None:app.App.finish_close(a,error)
        with patch.object(app.mb,'askokcancel',return_value=True) as confirm,patch.object(app.mb,'showwarning') as warning:
            self.assertTrue(app.App.close(a))
            self.assertTrue(a.close_pending)
            a.autosave.assert_called_once();a.prefs.assert_called_once()
            a.r.destroy.assert_not_called()
            self.assertFalse(app.App.close(a))
            confirm.assert_called_once()
            a.shutdown_native.call_args.args[0]('Office antwortet nicht')
            warning.assert_called_once()
            self.assertIn('Office antwortet nicht',warning.call_args.args[1])
            a.r.destroy.assert_called_once()
            a.db.close.assert_called_once()

    def test_cleanup_error_does_not_prevent_quitting(self):
        a=Mock();a.close_pending=False;a.native_session=None
        a.windows={};a.startup_jobs=[]
        a.display_watch_job=None;a.countdown_preview_job=None;a.reopen_job=None
        a.finish_close=lambda error=None:app.App.finish_close(a,error)
        a.stop_camera.side_effect=RuntimeError('Kamera bereits beendet')
        with patch.object(app.mb,'askokcancel',return_value=True),patch.object(app.mb,'showwarning') as warning:
            self.assertTrue(app.App.close(a))
            self.assertIn('Kamera bereits beendet',warning.call_args.args[1])
        a.stop_speech_bible.assert_called_once();a.db.close.assert_called_once();a.r.destroy.assert_called_once()

    def test_remember_manual_output_geometry(self):
        a=Mock()
        value=Mock()
        value.get.return_value='960x540+0+0'
        a.geometry={'Beamer':value}
        a.cfg={'display_assignments':{}}
        w=Mock()
        w.configured_geometry=value.get.return_value
        w.winfo_exists.return_value=True
        w.state.return_value='normal'
        w.overrideredirect.return_value=False
        w.attributes.return_value=False
        w.geometry.return_value='800x450+120+60'
        w.winfo_width.return_value=800
        w.winfo_height.return_value=450
        app.App.remember_manual_output_geometry(a,'Beamer',w)
        value.set.assert_called_once_with('800x450+120+60')
        value.set.reset_mock()
        w.configured_geometry=value.get.return_value
        a.cfg['display_assignments']['Beamer']='monitor-id'
        app.App.remember_manual_output_geometry(a,'Beamer',w)
        value.set.assert_not_called()
        a.cfg['display_assignments'].clear()
        w.attributes.return_value=True
        app.App.remember_manual_output_geometry(a,'Beamer',w)
        value.set.assert_not_called()
        w.attributes.return_value=False
        value.get.return_value='1024x768+0+0'
        app.App.remember_manual_output_geometry(a,'Beamer',w)
        value.set.assert_not_called()
    def test_close_save_failure(self):
        a=Mock()
        a.close_pending=False
        a.display_watch_job=None
        a.autosave.side_effect=OSError('disk')
        with patch.object(app.mb,'askokcancel',return_value=True),patch.object(app.mb,'showerror') as error:
            self.assertFalse(app.App.close(a))
        error.assert_called_once()
        a.stop_camera.assert_not_called()
        a.r.destroy.assert_not_called()
        self.assertFalse(a.close_pending)
    def test_grouping(self):
        rows=[{'kind':'note','title':'Vorher'},{'kind':'heading','title':'A'},{'kind':'song','title':'Lied'},{'kind':'image','title':'Bild'},{'kind':'heading','title':'B'},{'kind':'note','title':'Text'}]
        self.assertIsNone(group_start(rows,0))
        self.assertEqual(group_start(rows,3),1)
        self.assertEqual(group_end(rows,1),4)
        self.assertEqual(insertion_index(rows,1),4)
        self.assertEqual(insertion_index(rows,2),3)
        self.assertEqual(move_entry(rows,1,1),3)
        self.assertEqual([r['title'] for r in rows],['Vorher','B','Text','A','Lied','Bild'])
        self.assertEqual(move_entry(rows,3,-1),1)
        self.assertEqual([r['title'] for r in rows],['Vorher','A','Lied','Bild','B','Text'])
    def test_drag_entry(self):
        rows=[{'kind':'note','title':'Vorher'},{'kind':'heading','title':'A'},{'kind':'song','title':'Lied'},{'kind':'image','title':'Bild'},{'kind':'heading','title':'B'},{'kind':'note','title':'Text'}]
        live=rows[2]
        self.assertEqual(drag_entry(rows,2,6),5)
        self.assertIs(rows[5],live)
        self.assertEqual(group_start(rows,5),3)
        self.assertEqual(drag_entry(rows,5,2),2)
        self.assertIs(rows[2],live)
        self.assertEqual(drag_boundary(rows,1,0),1)
        self.assertEqual(drag_entry(rows,1,6),3)
        self.assertEqual([r['title'] for r in rows],['Vorher','B','Text','A','Lied','Bild'])
        self.assertIs(rows[4],live)
        self.assertEqual(drag_entry(rows,3,5),3)
        self.assertEqual(drag_entry(rows,3,1),1)
        self.assertEqual([r['title'] for r in rows],['Vorher','A','Lied','Bild','B','Text'])
        self.assertEqual(drag_entry(rows,2,3),2)
        self.assertEqual(drag_entry(rows,5,0),0)
        self.assertEqual(rows[0]['title'],'Text')
    def test_new_song_metadata_fields(self):
        metadata={'Title':' Neues Lied ','Author':'Autor','Composer':'Musik','CCLI':'1234567','Copyright':'Beispiel','Publisher':'Verlag'}
        parsed=app.parse_new_song(metadata,'Vers 1\nZeile A\n--\nRefrain\nZeile B')
        self.assertEqual(parsed['metadata'],dict(metadata,Title='Neues Lied'))
        self.assertEqual(parsed['order'],['Vers 1','Refrain'])
        self.assertEqual([x['text'] for x in parsed['sections']],['Zeile A','Zeile B'])
        inline=app.parse_new_song({'Title':'Test','CCLI':''},'CCLI: 123\nVers 1\nZeile A')
        self.assertEqual(inline['metadata']['CCLI'],'123')
        for fields,lyrics in (({'Title':''},'Text'),({'Title':'Test'},' '),({'Title':'Test'},'Vers 1')):
            with self.assertRaises(ValueError):app.parse_new_song(fields,lyrics)

    def test_edit_song(self):
        original={'metadata':{'Title':'Test','Unknown':'retain'},'sections':[{'label':'Vers 1','text':'alt'},{'label':'Chorus','text':'alt'}],'order':['Vers 1','Chorus']}
        sections=[{'label':'Vers 1','text':'neu'},{'label':'Refrain','text':'neu 2'}]
        result=validate_song(original,{'Title':'Test'},sections,['Refrain','Vers 1','Refrain'],app.section_key)
        self.assertEqual(result['order'],['Refrain','Vers 1','Refrain'])
        self.assertEqual(result['metadata']['Unknown'],'retain')
        self.assertEqual(original['sections'][0]['text'],'alt')
        with self.assertRaises(ValueError):validate_song(original,{'Title':'Test'},sections,['Fehlt'],app.section_key)
        with self.assertRaises(ValueError):validate_song(original,{'Title':'Test'},sections+[{'label':'Chorus','text':'x'}],['Refrain'],app.section_key)
    def test_section_colors(self):
        self.assertEqual(section_category('Pre-Chorus'),'prechorus')
        self.assertEqual(section_color('Chorus',{'chorus':'#123456'}),'#123456')
        self.assertEqual(section_color('Refrain',{'chorus':'invalid'}),section_color('Refrain'))
        self.assertEqual(contrast('#FFFFFF'),'#111111')
        self.assertEqual(contrast('#000000'),'#FFFFFF')
    def test_heading_preflight(self):
        self.assertEqual(check_plan([{'kind':'heading','title':'Lobpreis','project':False,'outputs':[]}],lambda x:[],app.section_key),[])
        self.assertEqual(len(check_plan([{'kind':'heading','title':'Lobpreis','project':True,'outputs':[]}],lambda x:[],app.section_key)),1)
    def test_appearance(self):
        light,dark=palette('light'),palette('dark')
        self.assertNotEqual(light['bg'],dark['bg'])
        self.assertEqual(palette('invalid'),light)
        light['bg']='changed'
        self.assertNotEqual(palette('light')['bg'],'changed')
    def test_settings_headings_have_clear_typographic_hierarchy(self):
        for mode in ('light','dark'):
            a=Mock();a.appearance=mode;a.ui_palette={}
            with patch('studio_ui.ttk.Style') as style:
                app.App.apply_appearance_style(a)
            configs={call.args[0]:call.kwargs for call in style.return_value.configure.call_args_list}
            self.assertEqual(configs['DialogSection.TLabel']['font'],('TkDefaultFont',11,'bold'))
            self.assertEqual(configs['SettingsGroup.TLabelframe.Label']['font'],('TkDefaultFont',12,'bold'))
            self.assertEqual(configs['SettingsField.TLabel']['font'],('TkDefaultFont',11,'bold'))
            self.assertEqual(configs['SettingsGroup.TLabelframe.Label']['foreground'],palette(mode)['ink'])
            self.assertEqual(configs['SettingsGroup.TLabelframe']['bordercolor'],palette(mode)['edge'])

    def test_output_tab_rows_wrap_and_keep_all_outputs_in_order(self):
        from workspace_style import output_tab_rows
        widths=[95,178,85,110,95,85]
        for available in (960,380,150,20):
            rows=output_tab_rows(widths,available)
            self.assertEqual([i for row in rows for i,w in row],list(range(6)))
            self.assertTrue(all(sum(w for i,w in row)+4*(len(row)-1)<=available for row in rows))
        self.assertEqual(len(output_tab_rows(widths,960)),1)
        self.assertGreater(len(output_tab_rows(widths,380)),1)

    def test_output_tabs_live_resize_selection_and_keyboard(self):
        from workspace_style import OutputTabs
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('350x220')
            options=[(str(i),label) for i,label in enumerate(('Beamer','Stagemonitor (Samsung)','Zusatz','Stream','Foyer','Info'))]
            selection=tk.StringVar(master=root,value='0');callback=Mock()
            tabs=OutputTabs(root,selection,options,callback,palette('light'))
            tabs.pack(fill='x');root.update()
            self.assertEqual(len(tabs.hitboxes),6)
            self.assertGreater(len({box[2] for box in tabs.hitboxes}),1)
            _,x,y,w,h=tabs.hitboxes[4]
            tabs.event_generate('<Button-1>',x=int(x+w/2),y=int(y+h/2));root.update()
            self.assertEqual(selection.get(),'4')
            callback.assert_called_once()
            tabs.step(1);self.assertEqual(selection.get(),'5')
            root.geometry('1050x220');root.update()
            self.assertEqual(len({box[2] for box in tabs.hitboxes}),1)
            self.assertEqual(selection.get(),'5')
            self.assertEqual(callback.call_count,2)
        finally:root.destroy()

    def test_typography_icons_have_distinct_geometry(self):
        from workspace_style import draw_toolbar_icon
        def lines(name):
            canvas=Mock()
            draw_toolbar_icon(canvas,name,12,12,'#FFFFFF',24)
            return canvas.create_line.call_args_list
        normal,bold=lines('text_normal'),lines('text_bold')
        self.assertEqual(len(normal),2)
        self.assertEqual(normal[0].args,bold[0].args)
        self.assertLess(normal[0].kwargs['width'],bold[0].kwargs['width'])
        for name,expected in (('align_left',(3,14)),('align_center',(6.5,17.5)),('align_right',(10,21))):
            strokes=lines(name)
            self.assertEqual(len(strokes),4)
            self.assertEqual((strokes[1].args[0],strokes[1].args[2]),expected)

    def test_workspace_tab_style_overrides_clam_selected_padding(self):
        for mode in ('light','dark'):
            a=Mock();a.appearance=mode;a.ui_palette={}
            with patch('studio_ui.ttk.Style') as style:
                app.App.apply_appearance_style(a)
            style.return_value.theme_use.assert_called_once_with('clam')
            tab=next(call.kwargs for call in style.return_value.map.call_args_list
                     if call.args==('Workspace.TNotebook.Tab',))
            padding=dict(tab['padding'])
            self.assertGreaterEqual(padding['selected'][1]+padding['selected'][3],
                                    padding['!selected'][1]+padding['!selected'][3])
            self.assertEqual(padding['selected'][::2],padding['!selected'][::2])
            self.assertEqual(dict(tab['background'])['selected'],palette(mode)['accent'])
            self.assertEqual(dict(tab['background'])['!selected'],palette(mode)['well'])
            self.assertEqual(dict(tab['foreground'])['selected'],'white')

    def test_workspace_tabs_render_active_at_least_as_tall(self):
        from tkinter import ttk
        from types import SimpleNamespace
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('640x300')
            a=SimpleNamespace(r=root,appearance='light')
            app.App.apply_appearance_style(a)
            tabs=ttk.Notebook(root,style='Workspace.TNotebook')
            tabs.pack(fill='both',expand=True)
            tabs.add(ttk.Frame(tabs),text='Präsentation')
            tabs.add(ttk.Frame(tabs),text='Bibel-Live-Erkennung')
            for mode in ('light','dark'):
                a.appearance=mode;app.App.apply_appearance_style(a)
                for selected in (0,1):
                    tabs.select(selected);root.update()
                    # Sample the actual tab hit regions above the content pane.
                    ys=[set(),set()]
                    for y in range(tabs.winfo_children()[selected].winfo_y()):
                        for x in range(0,tabs.winfo_width(),3):
                            try:index=tabs.index(f'@{x},{y}')
                            except tk.TclError:continue
                            ys[index].add(y)
                    self.assertTrue(all(ys))
                    self.assertGreaterEqual(len(ys[selected]),len(ys[1-selected]))
        finally:root.destroy()

    def test_image_direction_tile_modes_and_inheritance(self):
        from slide_browser import direction_tile_info
        row={'kind':'song','image_direction':{'0':'/images/first.jpg','2':':black:','4':':lyrics:','6':'/images/second.jpg'}}
        for index,expected in enumerate([
            ('image','/images/first.jpg',False),
            ('image','/images/first.jpg',True),
            ('black',':black:',False),
            ('black',':black:',True),
            ('lyrics',':lyrics:',False),
            ('lyrics',':lyrics:',True),
            ('image','/images/second.jpg',False),
        ]):
            self.assertEqual(direction_tile_info(row,index),expected)
        self.assertEqual(direction_tile_info({'image_direction':{'2':'/a.jpg'}},0),('lyrics','',False))
    def test_song_tiles_ignore_formatting_and_group_only_distinct_content(self):
        from slide_browser import song_tile_groups,song_tile_panel_count,song_tile_output
        from song_settings import multiple_song_styles
        profiles=[{'id':n,'name':n} for n in ('Stage','Beamer','Foyer')]
        selected=['Stage','Beamer','Foyer']
        row={'kind':'song','song_settings':{'outputs':{'Stage':{'size':72,'align':'left'},
                                                       'Beamer':{'size':36,'align':'center'}}}}
        self.assertTrue(multiple_song_styles({},row,profiles))
        self.assertEqual(song_tile_panel_count(row,14,profiles,selected,'Beamer'),0)
        def ids(i,selection=selected):
            return [[p['id'] for p in group] for group in song_tile_groups(row,i,profiles,selection,'Beamer')]
        self.assertEqual(ids(0),[['Beamer','Stage','Foyer']])
        self.assertEqual(song_tile_output(row,['Stage'],'Beamer'),'Stage')
        self.assertEqual(song_tile_output(row,selected,'Beamer'),'Beamer')
        row['image_direction']={'1':'/first.jpg','3':':lyrics:'}
        self.assertEqual(ids(0),[['Beamer','Stage','Foyer']])
        self.assertEqual(ids(1),[['Stage','Foyer'],['Beamer']])
        self.assertEqual(ids(2),ids(1)) # inherited image
        self.assertEqual(ids(3),ids(0))
        self.assertEqual(ids(1,['Stage','Foyer']),[['Stage','Foyer']])
        self.assertEqual(song_tile_panel_count(row,4,profiles,selected,'Beamer'),2)
        self.assertEqual(song_tile_panel_count(row,4,profiles,['Stage'],'Beamer'),1)
        row['image_direction_outputs']={'Stage':'both','Foyer':'images'}
        self.assertEqual(ids(1),[['Stage'],['Beamer','Foyer']])
        row['song_background']='/first.jpg'
        row['image_direction_outputs']['Beamer']='lyrics'
        self.assertEqual(ids(1),[['Beamer','Stage'],['Foyer']])
        row['image_direction_outputs']['Foyer']='black'
        self.assertEqual(ids(1),[['Beamer','Stage']])
        self.assertEqual(ids(1,[]),[])

    def test_song_tile_omits_inactive_and_black_panels_beside_content(self):
        from slide_browser import song_tile_groups,song_tile_panel_count
        from image_direction_tools import direction_content
        profiles=[{'id':n,'name':n} for n in ('Beamer','Stage','Foyer')]
        selected=['Beamer','Stage','Foyer']
        row={'kind':'song','image_direction':{'0':'/first.jpg','1':':black:'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics','Foyer':'none'}}
        def groups(index,selection=selected):
            return [[p['id'] for p in group] for group in song_tile_groups(row,index,profiles,selection,'Beamer')]
        self.assertEqual(groups(0),[['Beamer'],['Stage']])
        self.assertEqual(groups(1),[['Stage']])
        self.assertEqual(groups(0,['Stage']),[['Stage']])
        self.assertEqual(groups(0,['Stage','Foyer']),[['Stage']])
        self.assertEqual(song_tile_panel_count(row,2,profiles,['Stage','Foyer'],'Beamer'),1)
        self.assertEqual(song_tile_panel_count(row,2,profiles,selected,'Beamer'),2)
        row['image_direction_outputs']['Beamer']='black'
        self.assertEqual(groups(0),[['Stage']])
        self.assertEqual(song_tile_panel_count(row,2,profiles,selected,'Beamer'),1)
        self.assertEqual(groups(0,['Beamer','Foyer']),[['Beamer']])
        self.assertEqual(groups(0,['Foyer']),[['Foyer']])
        self.assertEqual(groups(0,[]),[])
        # Rendering rules must not change actual projector or stage routing.
        self.assertEqual(direction_content(row,0,'Beamer'),('black',''))
        self.assertEqual(direction_content(row,0,'Stage'),('lyrics',''))
        self.assertEqual(direction_content(row,0,'Foyer'),('none',''))

    def test_mixed_song_keeps_beamer_above_stage_even_without_picture(self):
        from slide_browser import song_tile_layout,song_tile_panel_count
        from image_direction_tools import direction_content,NO_IMAGE
        # Reversed profile order and renamed displays must not swap the slots.
        profiles=[{'id':'Stage','name':'Stagemonitor (Samsung)'},
                  {'id':'Beamer','name':'Leinwand'},{'id':'Foyer','name':'Foyer'}]
        row={'kind':'song','image_direction':{'1':'/first.jpg','2':NO_IMAGE,
             '4':':lyrics:','5':'/second.jpg'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics','Foyer':'none'}}
        def slots(selection):
            return [[g[0]['id'] for g in groups] for groups in
                    song_tile_layout(row,7,profiles,selection,'Stage')]
        self.assertEqual(slots(['Stage','Beamer','Foyer']),[['Beamer','Stage']]*7)
        self.assertEqual(song_tile_panel_count(row,7,profiles,['Stage','Beamer'],'Stage'),2)
        self.assertEqual([direction_content(row,i,'Beamer')[0] for i in range(7)],
                         ['lyrics','image','black','black','lyrics','image','image'])
        self.assertEqual(slots(['Stage','Foyer']),[['Stage']]*7)
        row['image_direction_outputs']['Beamer']='none'
        self.assertEqual(slots(['Stage','Beamer']),[['Stage']]*7)
        row['image_direction_outputs']['Beamer']='lyrics'
        self.assertEqual(slots(['Stage','Beamer']),[['Stage']]*7)

    def test_song_grid_renders_one_preview_per_content_group(self):
        from types import SimpleNamespace
        from slide_browser import SlideBrowser
        from PIL import Image
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('920x600')
            row={'kind':'song','title':'Lied','song_settings':{'outputs':{'Stage':{'size':70}}}}
            profiles=[{'id':n,'name':n} for n in ('Beamer','Stage')]
            payload=Mock(side_effect=lambda row,h,t,bg,fg,n,i:(h,t,bg,fg,'Arial',48 if n=='Beamer' else 70,'song',''))
            a=SimpleNamespace(ui_palette=palette('light'),rows=[row],idx=lambda:0,cfg={},
                slides=[('Vers 1','Erste Zeile'),('Vers 2','Zweite Zeile')],
                colors=lambda:('#000000','#FFFFFF'),monitor_output='Beamer',output_profiles=profiles,
                row_outputs=lambda row:row.get('outputs',['Beamer','Stage']),slide_payload=payload,
                media_title=lambda path:path.name,live_frame=Mock(),live_status_label=Mock(),go=Mock())
            browser=SlideBrowser(root,a);browser.pack(fill='both',expand=True)
            browser.insert('end','Vers 1');browser.insert('end','Vers 2');root.update()
            payload.reset_mock();browser.render()
            self.assertEqual([c.args[5] for c in payload.call_args_list],['Beamer','Beamer'])
            from song_follow import FollowResult
            browser.selection_set(0);browser.mark_live(row,0);browser.render()
            self.assertTrue(browser.song_line_items[0])
            payload.reset_mock();browser.set_song_tracking(row,0,FollowResult(1,2,.95,1))
            self.assertTrue(browser.canvas.find_withtag('song-follow-overlay'))
            self.assertTrue(browser.song_marked);payload.assert_not_called()
            browser.clear_song_tracking();self.assertFalse(browser.canvas.find_withtag('song-follow-overlay'))
            self.assertFalse(browser.song_marked)
            row['outputs']=['Stage'];payload.reset_mock();browser.render()
            self.assertEqual([c.args[5] for c in payload.call_args_list],['Stage','Stage'])
            with tempfile.TemporaryDirectory() as d:
                image=Path(d)/'Bild.jpg';Image.new('RGB',(16,9),'red').save(image)
                row['outputs']=['Beamer','Stage']
                row['image_direction']={'0':str(image),'1':':lyrics:'}
                payload.reset_mock();browser.render()
                def captions(i):
                    return [browser.canvas.itemcget(item,'text') for item in browser.canvas.find_withtag('slide-'+str(i))
                            if browser.canvas.type(item)=='text' and ' · ' in browser.canvas.itemcget(item,'text')]
                self.assertEqual(len(captions(0)),2)
                self.assertEqual(len(captions(1)),2)
                for i in (0,1):
                    self.assertTrue(captions(i)[0].startswith('Beamer ·'))
                    self.assertTrue(captions(i)[1].startswith('Stage ·'))
                self.assertEqual([c.args[5] for c in payload.call_args_list],['Stage','Beamer','Stage'])
                row['image_direction']['1']=':no_image:'
                payload.reset_mock();browser.render()
                self.assertTrue(captions(1)[0].startswith('Beamer · Kein Bild'))
                self.assertTrue(captions(1)[1].startswith('Stage ·'))
                self.assertEqual([c.args[5] for c in payload.call_args_list],['Stage','Stage'])
                row['image_direction_outputs']={'Beamer':'none','Stage':'lyrics'}
                payload.reset_mock();browser.render()
                self.assertEqual(browser.directed_count(),1)
                self.assertEqual((len(captions(0)),len(captions(1))),(1,1))
                self.assertEqual([c.args[5] for c in payload.call_args_list],['Stage','Stage'])
                row['image_direction_outputs']['Beamer']='black'
                browser.render()
                self.assertEqual((len(captions(0)),len(captions(1))),(1,1))
        finally:root.destroy()

    def test_direction_grid_geometry(self):
        from slide_browser import direction_tile_rects
        for width,target in ((600,200),(600,300),(150,300),(1200,200)):
            cols,tile,normal=grid_metrics(width,target)
            dcols,dtile,height=grid_metrics(width,target,True)
            self.assertEqual((cols,tile),(dcols,dtile))
            self.assertGreater(height,normal)
            stage,beamer=direction_tile_rects(12,12,tile,height)
            self.assertEqual(stage[2:],beamer[2:])
            self.assertLess(stage[1]+stage[3],beamer[1])
            self.assertLessEqual(beamer[1]+beamer[3],12+height-42)

    def test_single_click_live_is_opt_in_and_double_click_is_not_duplicated(self):
        from types import SimpleNamespace
        from slide_browser import SlideBrowser,single_click_live_enabled
        class Browser:
            _pointer_select=SlideBrowser._pointer_select
            _click=SlideBrowser._click
            _double=SlideBrowser._double
            _native_at=SlideBrowser._native_at
            _native_click=SlideBrowser._native_click
            _native_double=SlideBrowser._native_double
            _step=SlideBrowser._step
        b=Browser();b.app=SimpleNamespace(cfg={},go=Mock());b.canvas=Mock();b.native=Mock()
        b.native.size.return_value=3;b.native.nearest.return_value=1;b.native.bbox.return_value=(0,20,180,20)
        b.canvas.winfo_width.return_value=600;b.target=200;b.directed_count=lambda:0
        b._grid_layout=lambda directed:(600,2,282,200,436,False)
        b._at=Mock(return_value=1);b._select=Mock(return_value=True);b.curselection=lambda:(0,)
        e=SimpleNamespace(y=25)
        self.assertFalse(single_click_live_enabled({}));self.assertFalse(single_click_live_enabled({'single_click_live':'false'}))
        b._click(e);b._select.assert_called_once_with(1);b.app.go.assert_not_called()
        b._double(e);b.app.go.assert_called_once_with()
        b.app.go.reset_mock();b._select.reset_mock()
        b.app.cfg['single_click_live']=True
        b._click(e);b._double(e);b.app.go.assert_called_once_with();b._select.assert_called_once_with(1)
        b.app.go.reset_mock();b._at.return_value=None;b._click(e);b._double(e);b.app.go.assert_not_called()
        b._step(1,False);b.app.go.assert_not_called()  # keyboard selection remains preview-only
        b._native_click(e);b._native_double(e);b.app.go.assert_called_once_with()
        b.app.go.reset_mock();b._at.return_value=1
        b._click(SimpleNamespace(y=25,state=1));b._native_click(SimpleNamespace(y=25,state=1))
        b.app.go.assert_not_called()
        b.app.go.reset_mock();b._native_click(SimpleNamespace(y=99));b.app.go.assert_not_called()
        b.app.cfg['single_click_live']=False
        self.assertIsNone(b._native_click(e));b.app.go.assert_not_called()
        b._native_double(e);b.app.go.assert_called_once_with()

    def test_single_click_checkbox_updates_setting_and_rolls_back_on_failure(self):
        from types import SimpleNamespace
        from studio_ui import StudioUI
        a=SimpleNamespace(cfg={},prefs=Mock())
        a.prefs.side_effect=OSError('Test')
        with self.assertRaises(OSError):StudioUI.choose_single_click_live(a,True)
        self.assertNotIn('single_click_live',a.cfg)
        a.prefs.side_effect=None
        StudioUI.choose_single_click_live(a,True)
        self.assertIs(a.cfg['single_click_live'],True)
        a.prefs.side_effect=OSError('Test')
        with self.assertRaises(OSError):StudioUI.choose_single_click_live(a,False)
        self.assertIs(a.cfg['single_click_live'],True)
        a.prefs.side_effect=None
        StudioUI.choose_single_click_live(a,False)
        self.assertIs(a.cfg['single_click_live'],False)

    def test_tile_size_rolls_back_on_save_failure(self):
        from types import SimpleNamespace
        from studio_ui import StudioUI
        a=SimpleNamespace(cfg={'tile_size':'Kompakt'},tile_size=Mock(),parts=Mock(),
                          tile_sizes={'Kompakt':200,'Detailansicht':300},prefs=Mock(side_effect=OSError('Test')))
        with self.assertRaises(OSError):StudioUI.choose_tile_size(a,'Detailansicht')
        self.assertEqual(a.cfg['tile_size'],'Kompakt')
        a.tile_size.set.assert_called_with('Kompakt')
        a.parts.set_size.assert_called_with(200)

    def test_grid_metrics(self):
        cols,tile,h=grid_metrics(600,175)
        self.assertEqual(cols,3)
        self.assertGreater(tile,100)
        self.assertEqual(grid_metrics(150,280)[0],1)
        self.assertNotEqual(section_color('Vers 1'),section_color('Refrain'))
    def test_edit_countdown_settings(self):
        from datetime import datetime
        from studio_ui import countdown_settings
        now=datetime(2026,12,17,20,30,30)
        row={'kind':'countdown','title':'Countdown bis 23:00','seconds':8970,'end_time':'23:00','end_date':'2026-12-17','outputs':['Stage'],'theme':'Studio'}
        changed=countdown_settings(row,'target','','21:00',now)
        self.assertEqual(changed['title'],'Countdown bis 21:00')
        self.assertEqual(changed['seconds'],1770)
        self.assertEqual(changed['outputs'],['Stage'])
        self.assertEqual(row['end_time'],'23:00')
        duration=countdown_settings(changed,'duration','00:04:30','',now)
        self.assertEqual(duration['seconds'],270)
        self.assertEqual(duration['title'],'Countdown · 00:04:30')
        self.assertNotIn('end_time',duration)
        self.assertNotIn('end_date',duration)
        custom=countdown_settings(dict(row,title='Gottesdienstbeginn'),'duration','00:05:00','',now)
        self.assertEqual(custom['title'],'Gottesdienstbeginn')
        for mode,d,t in [('duration','00:60:00',''),('duration','00:00:00',''),('target','','20:00'),('target','','25:00')]:
            with self.assertRaises(ValueError):countdown_settings(row,mode,d,t,now)

    def test_timer(self):
        self.assertEqual(format_timer(60.1),'01:01')
        self.assertEqual(format_timer(-1),'00:00')
        self.assertEqual(format_timer(3601),'01:00:01')
    def test_headings(self):
        self.assertFalse(slide_heading('song','Aus',True))
        self.assertTrue(slide_heading('song','Standard',True))
        self.assertFalse(slide_heading('song','Standard',False))
        self.assertTrue(slide_heading('bible_reference','Aus',False))
    def test_preflight(self):
        rows=[{'kind':'song','title':'Missing'},
              {'kind':'bible_reference','reference':'Joh 3,16'},
              {'kind':'countdown','seconds':0},
              {'kind':'note','outputs':[]},
              {'kind':'note','title':'OK'}]
        def resolve(ref):raise ValueError('Bibel fehlt')
        self.assertEqual([i for i,_ in check_plan(rows,resolve,app.section_key)],[0,1,2,3])
    def test_pending_render_is_cancelled_on_direct_draw_and_destroy(self):
        from slide_browser import SlideBrowser
        from types import SimpleNamespace
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.withdraw()
            a=SimpleNamespace(ui_palette=palette('light'),rows=[],idx=lambda:None,row_output_hint=lambda row:'')
            for browser_type in (SlideBrowser,PlanBrowser):
                browser=browser_type(root,a)
                browser.schedule()
                pending=browser.pending
                self.assertIn(pending,root.tk.splitlist(root.tk.call('after','info')))
                browser.render()
                self.assertIsNone(browser.pending)
                self.assertNotIn(pending,root.tk.splitlist(root.tk.call('after','info')))
                browser.schedule()
                pending=browser.pending
                browser.destroy()
                self.assertNotIn(pending,root.tk.splitlist(root.tk.call('after','info')))
            root.update()
        finally:root.destroy()

    def test_gui_live_is_independent(self):
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No display: '+str(e))
        root.withdraw()
        a=None
        try:
            with tempfile.TemporaryDirectory() as d:
                with patch.object(app,'HOME',Path(d)),patch.object(app.App,'data_home',Path(d)):
                    a=app.App(root)
                    self.assertIsInstance(a.list,PlanBrowser)
                    toolbar=a.add_button.master
                    self.assertEqual(toolbar.pack_slaves()[0].text,'Lieder')
                    self.assertFalse(any(isinstance(w,tk.Label) and w.cget('text')=='Arbeitsbereich' for w in toolbar.winfo_children()))
                    # Preview above live (including labels, routing and controls).
                    monitor=a.preview_frame.master
                    self.assertEqual(int(a.preview_frame.grid_info()['row']),1)
                    self.assertEqual(int(a.live_frame.grid_info()['row']),4)
                    self.assertEqual(int(a.live_status_label.master.grid_info()['row']),5)
                    self.assertIs(a.audio_controls.master,a.parts.master)
                    self.assertIs(a.media_controls.master,a.live_status_label.master)
                    self.assertEqual(a.output_take_button.variant,'primary')
                    self.assertEqual(a.output_release_button.variant,'outline')
                    self.assertEqual(a.output_info_button.icon,'info')
                    with patch.object(app.mb,'showinfo') as info:
                        a.output_info_button.invoke()
                        self.assertEqual(info.call_args.args[0],'Ausgabesteuerung')
                    with patch.object(a,'take_outputs') as take,patch.object(a,'release_outputs') as release:
                        a.output_take_button.invoke()
                        a.output_release_button.invoke()
                        take.assert_called_once();release.assert_called_once()
                    for variable,grid_row in ((a.preview_format_text,0),(a.output_summary,2),(a.live_monitor_title,3)):
                        label=next(w for w in monitor.winfo_children() if isinstance(w,tk.Label) and str(w.cget('textvariable'))==str(variable))
                        self.assertEqual(int(label.grid_info()['row']),grid_row)
                    self.assertEqual(monitor.grid_rowconfigure(1)['weight'],monitor.grid_rowconfigure(4)['weight'])
                    self.assertIs(a.live_offline_banner.master,a.live_frame)
                    original=a.live.payload
                    a._display_notice_screens=[{'id':'laptop','primary':True}]
                    a.refresh_monitor_formats()
                    self.assertEqual(a.live_offline_banner.winfo_manager(),'place')
                    self.assertEqual(a.live_offline_banner.cget('bg'),'#B4233C')
                    self.assertEqual(a.live_offline_banner.cget('text'),'Kein externer Bildschirm verbunden')
                    a._display_notice_screens.append({'id':'projector','primary':False})
                    a.refresh_monitor_formats()
                    self.assertEqual(a.live_offline_banner.winfo_manager(),'')
                    self.assertEqual(a.live.payload,original)

                    self.assertEqual(a.appearance,'light')
                    self.assertEqual(a.parts.mode,'grid')
                    self.assertFalse(hasattr(a,'slide_mode'))
                    self.assertEqual(a.open_button.cget('text'),'Ablauf öffnen')
                    self.assertEqual(a.open_menu.entrycget(0,'label'),'Ablauf öffnen (automatisch)')
                    self.assertEqual(a.open_menu.entrycget(2,'label'),'Aus ChurchTools ZIP / COL')
                    self.assertEqual(a.open_menu.index('end'),2)
                    for entry,mode in ((0,None),(2,True)):
                        with patch.object(app.fd,'askopenfilename',return_value='Test.zip'),patch.object(a,'open_path') as opened:
                            a.open_menu.invoke(entry)
                            opened.assert_called_once_with('Test.zip',mode)
                    from workspace_style import SourceSwitch
                    from slide_browser import single_click_live_enabled
                    def descendants(w):
                        for child in w.winfo_children():
                            yield child
                            yield from descendants(child)
                    self.assertFalse(any(isinstance(w,app.ttk.Checkbutton) and w.cget('text')=='Ein Klick schaltet Folien live' for w in descendants(a.parts.master)))
                    self.assertFalse(single_click_live_enabled(a.cfg))
                    with patch.object(a,'go') as go:
                        for value,save in ((True,False),(True,True),(False,True)):
                            a.slide_switch_settings()
                            dialog=next(w for w in reversed(root.winfo_children()) if isinstance(w,tk.Toplevel) and w.title()=='Folienschaltung')
                            checkbox=next(w for w in descendants(dialog) if isinstance(w,app.ttk.Checkbutton))
                            self.assertEqual(bool(int(dialog.getvar(checkbox.cget('variable')))),single_click_live_enabled(a.cfg))
                            checkbox.invoke()
                            self.assertEqual(bool(int(dialog.getvar(checkbox.cget('variable')))),value)
                            label='Speichern' if save else 'Abbrechen'
                            next(w for w in descendants(dialog) if isinstance(w,app.ttk.Button) and w.cget('text')==label).invoke()
                            self.assertEqual(single_click_live_enabled(a.cfg),value if save else False)
                            if save:self.assertIs(app.load_json(Path(d)/'settings.json',{})['single_click_live'],value)
                        go.assert_not_called()
                    self.assertEqual(a.tile_size.get(),'Kompakt')
                    self.assertEqual(a.tile_sizes,{'Kompakt':200,'Detailansicht':300})
                    self.assertIsInstance(a.tile_size_switch,SourceSwitch)
                    self.assertEqual(a.tile_size_switch.options,('Kompakt','Detailansicht'))
                    self.assertEqual(a.tile_size_switch.index(),0)
                    a.tile_size_switch.choose(1)
                    self.assertEqual(a.tile_size_switch.index(),1)
                    self.assertEqual(a.parts.target,300)
                    self.assertEqual(app.load_json(Path(d)/'settings.json',{})['tile_size'],'Detailansicht')
                    a.cfg['display_assignments']={'Stage':'example-id'};a.prefs()
                    self.assertEqual(app.load_json(Path(d)/'settings.json',{})['display_assignments'],{'Stage':'example-id'})
                    a.append({'title':'First','kind':'note','outputs':['Beamer']})
                    a.go()
                    self.assertEqual(a.live.payload[1],'First')
                    self.assertEqual(a.list.curselection(),(0,))
                    self.assertIs(a.parts.live_row,a.rows[0])
                    self.assertEqual(a.live_frame.cget('bg'),a.ui_palette['red'])
                    self.assertEqual(a.live_status_label.cget('fg'),a.ui_palette['red'])
                    a.parts.render()
                    self.assertEqual(a.parts.native.itemcget(0,'foreground'),a.ui_palette['red'])
                    live,preview,parts,plan=a.live,a.preview,a.parts,a.list
                    payload=live.payload
                    selection=plan.curselection()
                    a.software_settings()
                    settings=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Einstellungen')
                    def setting_label(text):
                        return next(w for w in descendants(settings) if isinstance(w,tk.Label) and w.cget('text')==text)
                    self.assertIsInstance(a.appearance_button,SourceSwitch)
                    self.assertEqual(a.appearance_button.options,('Hell','Dunkel'))
                    for mode in ('dark','light'):
                        if mode=='dark':a.appearance_button.choose(1)
                        else:a.switch_appearance()  # Settings action stays synchronized.
                        self.assertEqual(settings.cget('bg'),palette(mode)['panel'])
                        self.assertEqual(setting_label('WORSHIP STUDIO').cget('bg'),palette(mode)['bg'])
                        self.assertEqual(setting_label('KATEGORIEN').cget('bg'),palette(mode)['well'])
                        self.assertEqual(setting_label('Oberfläche').cget('fg'),palette(mode)['ink'])
                        self.assertEqual(setting_label('Oberfläche').cget('bg'),palette(mode)['well'])
                        self.assertEqual(setting_label('Allgemein').cget('bg'),palette(mode)['active'])
                        self.assertEqual(a.appearance,mode)
                        self.assertEqual(a.r.cget('bg'),palette(mode)['bg'])
                        self.assertEqual(a.list.canvas.cget('bg'),palette(mode)['panel'])
                        self.assertEqual(a.parts.native.cget('bg'),palette(mode)['well'])
                        self.assertEqual(a.tile_size_switch.cget('bg'),palette(mode)['panel'])
                        self.assertEqual(a.tile_size_switch.p['active'],palette(mode)['active'])
                        self.assertEqual(a.live_frame.cget('bg'),palette(mode)['red'])
                        self.assertEqual(a.live_status_label.cget('fg'),palette(mode)['red'])
                        self.assertEqual(a.appearance_selection.get(),'Dunkel' if mode=='dark' else 'Hell')
                        self.assertEqual(a.appearance_button.index(),int(mode=='dark'))
                        self.assertEqual(a.appearance_button.cget('bg'),palette(mode)['bg'])
                        a.appearance_button.choose(int(mode=='dark'))
                        self.assertEqual(a.appearance,mode)  # Clicking the active segment does not toggle.
                        self.assertEqual(app.load_json(Path(d)/'settings.json',{})['appearance'],mode)
                        self.assertEqual((a.live,a.preview,a.parts,a.list),(live,preview,parts,plan))
                        self.assertEqual(live.payload,payload)
                        self.assertEqual(plan.curselection(),selection)
                    settings.destroy()

                    from slide_browser import draw_slide_footer
                    footer=tk.Canvas(root)
                    draw_slide_footer(footer,10,10,180,100,142,'01','#287DA1',True,a.ui_palette,a.parts.label_font,'test-slide')
                    self.assertEqual(footer.itemcget(footer.find_withtag('section-bar')[0],'fill'),'#287DA1')
                    self.assertEqual(footer.itemcget(footer.find_withtag('live-badge-text')[0],'text'),'LIVE')
                    self.assertEqual(footer.itemcget(footer.find_withtag('live-badge')[0],'fill'),'#B4233C')
                    self.assertEqual(footer.itemcget(footer.find_withtag('section-label')[0],'text'),'01')
                    footer.delete('all')
                    draw_slide_footer(footer,10,10,180,100,142,'01','#287DA1',False,a.ui_palette,a.parts.label_font,'test-slide')
                    self.assertFalse(footer.find_withtag('live-badge'))
                    footer.destroy()
                    profiles=[dict(p,name='Hauptbeamer') if p['id']=='Beamer' else dict(p) for p in a.output_profiles]
                    profiles.append({'id':'foyer-test','name':'Foyer-TV','default':False})
                    a.configure_outputs(profiles,{n:v.get() for n,v in a.headers.items()},{n:v.get() for n,v in a.geometry.items()})
                    self.assertEqual(a.row_output_hint(a.rows[0]),'Nur Hauptbeamer')
                    a.set_row_outputs(a.rows[0],['foyer-test'])
                    self.assertEqual(a.row_output_hint(a.rows[0]),'Nur Foyer-TV')
                    self.assertEqual(a.live.payload[1],'First')
                    self.assertEqual(a.list.row_offsets(),[0,80])
                    self.assertEqual(a.list.row_at(65),0)
                    a.prefs()
                    self.assertEqual(app.load_json(Path(d)/'settings.json',{})['output_profiles'][-1]['name'],'Foyer-TV')
                    a.go()
                    self.assertEqual(a.windows['foyer-test'][1].payload[1],'First')
                    self.assertEqual(a.live.payload[1],'')
                    a.set_row_outputs(a.rows[0],['Beamer'])
                    a.go()
                    self.assertEqual(a.live.payload[1],'First')
                    self.assertEqual(a.live_monitor_title.get(),'Live · Hauptbeamer')
                    a.parts.set_mode('list');a.parts.set_mode('grid')
                    a.append({'title':'Second','kind':'note','outputs':['Beamer']})
                    self.assertEqual(a.preview.payload[1],'Second')
                    self.assertEqual(a.list.row_offsets(),[0,80,160])
                    self.assertEqual(a.list.row_at(100),1)
                    a.drag_move(1,0)
                    self.assertEqual(a.rows[0]['title'],'Second')
                    a.drag_move(0,2)
                    self.assertEqual(a.rows[1]['title'],'Second')
                    self.assertEqual(a.live.payload[1],'First')
                    a.append({'kind':'heading','title':'Nur Ablauf','project':False,'outputs':[]})
                    self.assertEqual(a.slides,[])
                    a.go()
                    self.assertEqual(a.live.payload[1],'First')
                    a.append({'kind':'heading','title':'Titel','project':True,'outputs':['Beamer'],'heading_bg':'#123456','heading_fg':'#FFFFFF','heading_size':60})
                    self.assertEqual(a.preview.payload[1],'Titel')
                    self.assertEqual(a.preview.payload[2],'#123456')
                    self.assertEqual(a.live.payload[1],'First')
                    a.list.selection_clear(0,'end');a.list.selection_set(2);a.select()
                    a.append({'kind':'image','title':'Bild','path':str(Path(d)/'missing.png')})
                    self.assertEqual(a.rows[3]['kind'],'image')
                    self.assertEqual(a.rows[4]['title'],'Titel')
                    self.assertEqual(a.live.payload[1],'First')
                    a.cfg['section_colors']={'chorus':'#123456'}
                    a.prefs()
                    self.assertEqual(app.load_json(Path(d)/'settings.json',{})['section_colors']['chorus'],'#123456')
                    screen=dict(id='projector',name='Beamer',x=1920,y=0,width=1280,height=720,primary=False)
                    a.windows['Beamer'][0].assigned_screen=screen
                    if a.display_watch_job is not None:a.r.after_cancel(a.display_watch_job)
                    with patch.object(app,'list_displays',return_value=[]):a.watch_displays()
                    self.assertNotIn('Beamer',a.windows)
                    self.assertTrue(root.winfo_exists())
                    self.assertEqual(a.live.payload[1],'')
                    a.close_all_outputs()
                    self.assertFalse(a.windows)
                    a.black()
                    self.assertIsNone(a.parts.live_row)
                    self.assertEqual(a.live_frame.cget('bg'),a.ui_palette['edge'])
                    self.assertEqual(a.live.payload[1],'')
                    a.cfg['appearance']='dark';a.prefs()
                    self.assertEqual(app.load_json(Path(d)/'settings.json',{})['appearance'],'dark')
                    with patch.object(app.mb,'askokcancel',return_value=False):
                        self.assertFalse(a.close())
                        self.assertTrue(root.winfo_exists())
                    with patch.object(app.mb,'askokcancel',return_value=True):a.close()
                    a=None
        finally:
            if a is not None:
                with patch.object(app.mb,'askokcancel',return_value=True):a.close()
            else:
                try:root.destroy()
                except tk.TclError:pass

if __name__=='__main__':unittest.main()
