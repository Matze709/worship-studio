import copy
import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
from template_tools import default_template, template_entry, template_row, template_pages, template_slides, validate_template,artwork,builtin_image,BIRTHDAY_COLORS
from app import App, section_key
from studio_ui import check_plan

class TemplateTests(unittest.TestCase):
    def new(self,kind):
        return default_template(kind,dt.date(2026,12,18))

    def test_style_and_font_controls_only_in_settings_and_saved_defaults_used(self):
        from template_dialogs import TemplateDialogs
        from workspace_style import palette
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kw):self.value=value;self.traces=[]
            def get(self):return self.value
            def set(self,value):
                self.value=value
                for trace in self.traces:trace()
            def trace_add(self,mode,fn):self.traces.append(fn)
        def widget(*args,**kw):
            obj=Mock();obj.options=kw;obj.get_children.return_value=[]
            obj.winfo_width.return_value=480;obj.winfo_height.return_value=270
            widgets.append(obj);return obj
        def button(label):return next(x for x in widgets if x.options.get('text')==label and 'command' in x.options)
        a=Mock(cfg={},rows=[],ui_palette=palette('light'))
        from contextlib import ExitStack
        with ExitStack() as stack:
            stack.enter_context(patch.multiple('template_dialogs.ttk',**{name:widget for name in ('Frame','Panedwindow','Notebook','Label','Button','Entry','Combobox','Treeview','Scrollbar','Checkbutton')}))
            stack.enter_context(patch.multiple('template_dialogs.tk',StringVar=Var,BooleanVar=Var,Canvas=widget,Label=widget))
            stack.enter_context(patch('template_dialogs.draw_template',return_value=[]))
            stack.enter_context(patch('template_dialogs.mb.askyesno',return_value=True))
            stack.enter_context(patch('template_dialogs.colorchooser.askcolor',return_value=((18,52,86),'#123456')))
            for kind in ('weekly','birthday','prayer'):
                widgets.clear();TemplateDialogs.template_dialog(a,kind=kind,manage=True)
                notebook=next(x for x in widgets if x.options.get('style')=='Workspace.TNotebook')
                self.assertEqual([call.kwargs['text'] for call in notebook.add.call_args_list],['Inhalte','Gestaltung']+(['Schriftgrößen'] if kind=='weekly' else []))
                button('Farbe …').options['command']()
                if kind=='weekly':
                    title=next(x for x in widgets if x.options.get('width')==6 and 'textvariable' in x.options)
                    title.options['textvariable'].set('40')
                button('Standard speichern').options['command']()
                saved=copy.deepcopy(a.cfg['templates'][kind]);self.assertEqual(saved['colors']['background'],'#123456')
                if kind=='weekly':self.assertEqual(saved['font_sizes']['title'],40)
                widgets.clear();TemplateDialogs.template_dialog(a,kind=kind)
                self.assertFalse(any(x.options.get('style')=='Workspace.TNotebook' for x in widgets))
                self.assertFalse(any(x.options.get('text') in ('Farbe …','Als Standardvorlage speichern …','Schriftgrößen zurücksetzen') for x in widgets))
                if kind!='weekly':self.assertTrue(any(x.options.get('text')=='Bibelvers' for x in widgets))
                button('Zum Ablauf hinzufügen').options['command']()
                row=a.append.call_args.args[0];self.assertEqual(row['template']['colors'],saved['colors'])
                self.assertEqual(a.cfg['templates'][kind],saved)
                if kind=='weekly':self.assertEqual(row['template']['font_sizes']['title'],40)
                # Existing rows retain their stored design even after defaults change.
                a.cfg['templates'][kind]['colors']['background']='#654321';a.rows=[row]
                widgets.clear();TemplateDialogs.template_dialog(a,row=row)
                button('Speichern').options['command']()
                self.assertEqual(row['template']['colors']['background'],'#123456')
                # Factory reset is in the editor only; until saved it is a
                # draft, with the previously customized template untouched.
                widgets.clear();TemplateDialogs.template_dialog(a,kind=kind,manage=True)
                previous=copy.deepcopy(a.cfg['templates'][kind])
                button('Standard zurücksetzen').options['command']()
                self.assertEqual(a.cfg['templates'][kind],previous)
                self.assertEqual(row['template']['colors']['background'],'#123456')
                swatch=next(x for x in widgets if x.options.get('bg')=='#654321')
                factory=default_template(kind)
                swatch.configure.assert_called_with(bg=factory['colors']['background'])
                if kind=='weekly':
                    font=next(x for x in widgets if x.options.get('width')==6 and 'textvariable' in x.options)
                    self.assertEqual(int(font.options['textvariable'].get()),factory['font_sizes']['title'])
                # Closing/cancel without save preserves the old default.
                button('Abbrechen').options['command']()
                self.assertEqual(a.cfg['templates'][kind],previous)
                widgets.clear();TemplateDialogs.template_dialog(a,kind=kind,manage=True)
                button('Standard zurücksetzen').options['command']()
                button('Standard speichern').options['command']()
                self.assertNotIn(kind,a.cfg['templates'])
                self.assertEqual(row['template']['colors']['background'],'#123456')

    def test_template_gallery_draws_current_first_page_and_reveals_edit_on_hover(self):
        from template_dialogs import TemplateDialogs
        from workspace_style import palette
        from types import SimpleNamespace
        a=Mock(cfg={'templates':{'birthday':self.new('birthday')}},ui_palette=palette('light'))
        a.cfg['templates']['birthday']['colors']['background']='#123456'
        widgets=[]
        def widget(*args,**kw):
            obj=Mock();obj.options=kw;obj.winfo_width.return_value=172;obj.winfo_height.return_value=100
            obj.winfo_exists.return_value=True;obj.winfo_pointerxy.return_value=(-5,-5)
            obj.winfo_rootx.return_value=0;obj.winfo_rooty.return_value=0;obj.focus_get.return_value=None
            obj.after_idle.side_effect=lambda callback:callback()
            widgets.append(obj);return obj
        with patch.multiple('template_dialogs.tk',Frame=widget,Canvas=widget,Label=widget),\
             patch.multiple('template_dialogs.ttk',Frame=widget,Button=widget),\
             patch('template_dialogs.draw_template',return_value=[]) as draw:
            TemplateDialogs.manage_templates(a)
            previews=[x for x in widgets if x.options.get('takefocus') is True]
            edits=[x for x in widgets if x.options.get('text')=='Bearbeiten']
            self.assertEqual(len(previews),3);self.assertEqual(len(edits),3)
            self.assertFalse(any(x.options.get('text') in ('Zurücksetzen','Standard zurücksetzen') for x in widgets))
            for preview in previews:
                handler=next(x.args[1] for x in preview.bind.call_args_list if x.args[0]=='<Configure>')
                handler()
            self.assertEqual([x.args[1]['type'] for x in draw.call_args_list],['birthday','prayer','weekly'])
            self.assertEqual(draw.call_args_list[0].args[1]['colors']['background'],'#123456')
            edits[0].place.assert_not_called()
            hover=next(x.args[1] for x in previews[0].bind.call_args_list if x.args[0]=='<Enter>')
            hover();edits[0].place.assert_called_once()
            leave=next(x.args[1] for x in previews[0].bind.call_args_list if x.args[0]=='<Leave>')
            leave();edits[0].place_forget.assert_called_once()
            edits[0].options['command']()
            a.template_dialog.assert_called_once_with(kind='birthday',manage=True,parent=a.dialog_window.return_value)

    def test_birthday_dates_sort_and_paginate(self):
        data=self.new('birthday')
        self.assertEqual((data['month'],data['week']),('Dezember',51))
        self.assertEqual(data['entries'],[])
        self.assertTrue(data['logo']);self.assertTrue(data['illustration'])
        self.assertEqual(artwork(data['logo']).size,(815,373))
        self.assertEqual(artwork(data['illustration']).size,(649,671))
        data['entries']=[template_entry('birthday',f'{d}.12',f'Person {d}') for d in [9,1,7,3,5,2]]
        row=template_row(data)
        pages=template_pages(row)
        self.assertEqual([len(p['entries']) for p in pages],[5,1])
        self.assertEqual([e['date'] for p in pages for e in p['entries']],['01.12.','02.12.','03.12.','05.12.','07.12.','09.12.'])
        self.assertEqual(pages[1]['total'],2)
        self.assertEqual(len(template_slides(row)),2)
        self.assertEqual(template_entry('birthday','29.2','Name')['date'],'29.02.')
        for date in ['31.2','31.4','12.13','x']:
            with self.assertRaises(ValueError):template_entry('birthday',date,'Name')

    def test_birthday_original_layout_and_asset_migration(self):
        data=self.new('birthday')
        self.assertEqual(data['colors'],BIRTHDAY_COLORS)
        data.pop('birthday_design_version')
        data['logo']=builtin_image('template-efk-logo.png')
        data['illustration']=builtin_image('template-birthday.png')
        data['colors']['background']='#123456'
        data['colors'].pop('muted');data['colors'].pop('separator')
        migrated=validate_template(data)
        self.assertEqual(migrated['colors']['background'],'#123456')
        self.assertEqual(migrated['colors']['muted'],'#B5C2CF')
        self.assertEqual(migrated['colors']['separator'],'#33465A')
        self.assertEqual(artwork(migrated['logo']).size,(815,373))
        self.assertEqual(artwork(migrated['illustration']).size,(649,671))
        data['logo']='';data['illustration']=builtin_image('template-weekly-logo.png')
        migrated=validate_template(data)
        self.assertEqual(migrated['logo'],'')
        self.assertEqual(migrated['illustration'],data['illustration'])
        # A custom image selected after migration is never replaced again.
        migrated['logo']=builtin_image('template-efk-logo.png')
        self.assertEqual(validate_template(migrated)['logo'],migrated['logo'])

    def test_birthday_raster_matches_reference_regions_and_fits_long_content(self):
        from birthday_render import render_birthday,verse_layout,name_layout,NAME_X,NAME_RIGHT,NAME_BASELINE,ROW_STEP,measure,px
        data=self.new('birthday')
        data['entries']=[template_entry('birthday',f'{d}.12',f'Beispiel {d}') for d in range(1,7)]
        pages=template_pages(template_row(data))
        im=render_birthday(pages[0],artwork(data['logo']),artwork(data['illustration']))
        self.assertEqual(im.size,(1920,1080))
        def pixel(x,y):return im.getpixel((px(x),px(y)))
        self.assertEqual(pixel(20,20),(13,25,43))
        self.assertEqual(pixel(950,20),(20,43,66))
        self.assertEqual(pixel(52,100),(211,27,47))
        self.assertEqual(pixel(90,230),(211,27,47))
        self.assertNotEqual(pixel(78,215),(211,27,47)) # rounded corner
        self.assertEqual(pixel(400,258),(51,70,90))
        self.assertEqual(pixel(90,230+ROW_STEP*4),(211,27,47))
        last=render_birthday(pages[1],artwork(data['logo']),artwork(data['illustration']))
        self.assertNotEqual(last.getpixel((px(90),px(230+ROW_STEP*4))),(211,27,47))
        self.assertNotEqual(render_birthday(pages[0]).tobytes(),im.tobytes())
        size,lines,ref=verse_layout(data['verse'],data['reference'])
        self.assertEqual(size,20)
        self.assertEqual([line for line,_ in lines],['„Dies ist der Tag, den der','HERR gemacht hat; lasst','uns freuen und fröhlich an','ihm sein.“'])
        self.assertAlmostEqual(ref,399.53)
        size,lines,ref=verse_layout('W'*300,'Bibelstelle')
        self.assertTrue(all(measure(t,size,True)*1.04<=228.96 for t,_ in lines))
        self.assertEqual(''.join(t for t,_ in lines),'W'*300)
        self.assertLessEqual(ref,402)
        size,lines=name_layout('W'*100,NAME_BASELINE)
        self.assertLessEqual(len(lines),2)
        self.assertEqual(''.join(t for t,_ in lines),'W'*100)
        self.assertTrue(all(measure(t,size)<=NAME_RIGHT-NAME_X for t,_ in lines))

    def test_prayers_reorder_single_and_roundtrip(self):
        data=self.new('prayer');data['entries']=[template_entry('prayer','',s) for s in ['Drittes','Erstes','Zweites','Viertes']]
        row=template_row(data);row['outputs']=['Stage'];row['title']='Freitag'
        original=copy.deepcopy(row)
        new_data=copy.deepcopy(data);new_data['single']=True;new_data['entries'].reverse()
        edited=template_row(new_data,row)
        self.assertEqual(row,original)
        self.assertEqual(edited['outputs'],['Stage']);self.assertEqual(edited['title'],'Freitag')
        pages=template_pages(json.loads(json.dumps(edited)))
        self.assertEqual([p['entries'][0]['text'] for p in pages],['Viertes','Zweites','Erstes','Drittes'])
        self.assertEqual([len(p['entries']) for p in template_pages(row)],[3,1])
        saved=default_template('prayer',saved=edited['template'])
        saved['entries'].clear()
        self.assertEqual(len(edited['template']['entries']),4)

    def test_empty_invalid_preflight(self):
        row=template_row(self.new('prayer'))
        self.assertIn('keine Einträge',check_plan([row],lambda x:[],section_key)[0][1])
        data=self.new('birthday');data['week']=54
        with self.assertRaises(ValueError):validate_template(data)
        data=self.new('prayer');data['entries']=[{'text':'Eine Bitte'}]
        self.assertEqual(check_plan([template_row(data)],lambda x:[],section_key),[])
        data['logo']='not an image'
        with self.assertRaises(ValueError):validate_template(data)

    def test_live_and_preview_use_identical_page_and_routing(self):
        data=self.new('prayer');data['single']=True;data['entries']=[{'text':'Erstes'},{'text':'Zweites'}]
        row=template_row(data);a=Mock();a.close_pending=False
        a.rows=[row];a.idx.return_value=0;a.parts.curselection.return_value=(1,);a.slides=template_slides(row)
        a.colors.return_value=('#111111','#FFFFFF')
        a.monitor_output='Beamer';a.row_outputs.return_value=['Beamer','Stage']
        from output_profiles import load_outputs
        a.output_profiles=load_outputs({})
        a.targets={k:Mock() for k in ['Beamer','Stage','Zusatz']}
        a.windows={k:(Mock(),Mock()) for k in ['Beamer','Stage','Zusatz']}
        a.window.side_effect=lambda n,*args,**kw:a.windows[n]
        a.output_screens.return_value={};a.behavior.get.return_value='Beibehalten'
        App.preview_slide(a);App.go(a)
        page=template_pages(row)[1]
        a.preview.template_slide.assert_called_once_with(page)
        a.live.template_slide.assert_called_once_with(page)
        for n in ('Beamer','Stage'):a.windows[n][1].template_slide.assert_called_once_with(page)
        a.windows['Zusatz'][1].template_slide.assert_not_called()
        a.windows['Zusatz'][1].clear.assert_called_once()
        a.combo_image.assert_not_called()
        self.assertEqual(a.parts.mark_live.call_args.args,(row,1))

    def test_native_canvas_rendering_and_snapshot(self):
        import tkinter as tk
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            from template_tools import draw_template
            surface=mapped_surface(root)
            data=self.new('birthday');data['entries']=[{'date':'01.12.','text':'Beispielname'}]
            row=template_row(data);page=template_pages(row)[0]
            surface.template_slide(page)
            self.assertEqual(surface.template_page['entries'][0]['text'],'Beispielname')
            self.assertEqual(sum(surface.type(i)=='image' for i in surface.find_all()),1)
            page['entries'][0]['text']='Bearbeitet';surface.draw()
            self.assertEqual(surface.template_page['entries'][0]['text'],'Beispielname')
            tile=tk.Canvas(root,width=192,height=108)
            refs=draw_template(tile,surface.template_page,(0,0,192,108))
            self.assertEqual(len(refs),1)
            self.assertEqual(sum(tile.type(i)=='image' for i in tile.find_all()),1)
            surface.clear();self.assertEqual(surface.mode,'text')
            self.assertFalse(any(surface.type(i)=='image' for i in surface.find_all()))
        finally:root.destroy()

    def test_native_editor_saves_default_adds_and_edits(self):
        import tkinter as tk
        from tkinter import ttk
        from workspace_style import palette
        from template_dialogs import TemplateDialogs
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            a=Mock();a.r=root;a.ui_palette=palette('light');a.cfg={};a.rows=[];a.idx.return_value=0
            dialogs=[]
            def dialog(*args,**kwargs):
                w=tk.Toplevel(kwargs.get('parent',root));dialogs.append(w);return w
            a.dialog_window.side_effect=dialog
            def walk(parent):
                for child in parent.winfo_children():
                    yield child;yield from walk(child)
            def button(w,label):
                return next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')==label)
            def enter(w,values):
                fields=[x for x in walk(w) if isinstance(x,ttk.Entry)]
                for field,value in zip(fields,values):field.delete(0,'end');field.insert(0,value)
            TemplateDialogs.template_dialog(a,kind='birthday',manage=True);w=dialogs[-1];root.update()
            notebook=next(x for x in walk(w) if isinstance(x,ttk.Notebook));notebook.select(notebook.tabs()[0]);root.update()
            button(w,'Hinzufügen …').invoke();child=dialogs[-1]
            enter(child,['9.12.','Beispielperson']);button(child,'Übernehmen').invoke()
            tree=next(x for x in walk(w) if isinstance(x,ttk.Treeview))
            self.assertEqual(tree.item(tree.get_children()[0],'values'),('09.12.','Beispielperson'))
            with patch('template_dialogs.mb.askyesno',return_value=True):button(w,'Standard speichern').invoke()
            self.assertEqual(a.cfg['templates']['birthday']['entries'][0]['text'],'Beispielperson');a.prefs.assert_called_once()
            TemplateDialogs.template_dialog(a,kind='birthday');w=dialogs[-1];root.update()
            self.assertFalse(any(isinstance(x,ttk.Notebook) for x in walk(w)))
            self.assertFalse(any(isinstance(x,ttk.Button) and x.cget('text')=='Als Standardvorlage speichern …' for x in walk(w)))
            button(w,'Zum Ablauf hinzufügen').invoke()
            row=a.append.call_args.args[0];self.assertEqual(row['template']['entries'][0]['text'],'Beispielperson')
            a.rows=[row];original=copy.deepcopy(row)
            TemplateDialogs.template_dialog(a,row=row);w=dialogs[-1];root.update()
            tree=next(x for x in walk(w) if isinstance(x,ttk.Treeview));tree.selection_set(tree.get_children()[0])
            button(w,'Bearbeiten …').invoke();child=dialogs[-1]
            enter(child,['7.12.','Geändert']);button(child,'Übernehmen').invoke()
            self.assertEqual(row,original)
            button(w,'Speichern').invoke()
            a.record_undo.assert_called_once();a.refresh.assert_called_once_with(0)
            self.assertEqual(row['template']['entries'][0],{'date':'07.12.','text':'Geändert'})
            self.assertEqual(a.cfg['templates']['birthday']['entries'][0]['text'],'Beispielperson')
        finally:root.destroy()
