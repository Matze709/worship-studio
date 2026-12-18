import copy
import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
from template_tools import default_template, template_entry, template_row, template_pages, template_slides, validate_template
from app import App, section_key
from studio_ui import check_plan

class TemplateTests(unittest.TestCase):
    def new(self,kind):
        return default_template(kind,dt.date(2026,12,18))

    def test_birthday_dates_sort_and_paginate(self):
        data=self.new('birthday')
        self.assertEqual((data['month'],data['week']),('Dezember',51))
        self.assertEqual(data['entries'],[])
        self.assertTrue(data['logo']);self.assertTrue(data['illustration'])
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
        row=template_row(data);a=Mock()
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
            labels=lambda c:[c.itemcget(i,'text') for i in c.find_all() if c.type(i)=='text']
            self.assertIn('Beispielname',labels(surface))
            self.assertEqual(sum(surface.type(i)=='image' for i in surface.find_all()),2)
            page['entries'][0]['text']='Bearbeitet';surface.draw()
            self.assertIn('Beispielname',labels(surface));self.assertNotIn('Bearbeitet',labels(surface))
            tile=tk.Canvas(root,width=192,height=108)
            refs=draw_template(tile,surface.template_page,(0,0,192,108))
            self.assertEqual(labels(tile),labels(surface))
            surface.clear();self.assertNotIn('Beispielname',labels(surface))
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
            TemplateDialogs.template_dialog(a,kind='birthday');w=dialogs[-1];root.update()
            button(w,'Hinzufügen …').invoke();child=dialogs[-1]
            enter(child,['9.12.','Beispielperson']);button(child,'Übernehmen').invoke()
            tree=next(x for x in walk(w) if isinstance(x,ttk.Treeview))
            self.assertEqual(tree.item(tree.get_children()[0],'values'),('09.12.','Beispielperson'))
            with patch('template_dialogs.mb.askyesno',return_value=True):button(w,'Als Standardvorlage speichern …').invoke()
            self.assertEqual(a.cfg['templates']['birthday']['entries'][0]['text'],'Beispielperson');a.prefs.assert_called_once()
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
