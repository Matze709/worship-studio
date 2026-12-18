import copy
import datetime as dt
import json
import unittest
from unittest.mock import Mock,patch

from weekly_template import DAYS,UPCOMING,next_service_week,weekly_dates,weekly_range,weekly_entry,weekly_chunks,sample_weekly_entries
from template_tools import default_template,template_row,template_pages,template_slides,validate_template
from app import App,section_key
from studio_ui import check_plan

class WeeklyTemplateTests(unittest.TestCase):
    def data(self):
        return default_template('weekly',dt.date(2025,11,2))

    def test_calendar_matches_source_and_crosses_years(self):
        d=self.data()
        self.assertEqual((d['year'],d['week']),(2025,45))
        self.assertEqual(weekly_range(2025,45),'KW 45 · 02.11. – 09.11.2025')
        self.assertEqual(weekly_dates(2026,1)['Heute'],dt.date(2025,12,28))
        self.assertEqual(weekly_range(2026,1),'KW 01 · 28.12.2025 – 04.01.2026')
        self.assertEqual(next_service_week(dt.date(2026,12,18)),(2026,52))
        self.assertEqual(next_service_week(dt.date(2026,12,27)),(2026,53))
        self.assertEqual(next_service_week(dt.date(2027,1,1)),(2027,1))
        with self.assertRaises(ValueError):weekly_dates(2025,53)
        self.assertEqual(d['entries'],[])
        self.assertTrue(d['logo'])

    def test_entry_validation_sort_and_paging(self):
        self.assertEqual(weekly_entry('Montag','8:05','Frühgebet')['time'],'08:05')
        with self.assertRaises(ValueError):weekly_entry('Montag','24:00','Termin')
        with self.assertRaises(ValueError):weekly_entry(UPCOMING,'','Termin','31.02.2026')
        d=self.data()
        d['entries']=[weekly_entry('Montag',f'{h}:00',f'Termin {h}') for h in [13,9,10,8,11,12,14]]
        d['entries'] += [weekly_entry(UPCOMING,'19:00',f'Weitere {i}',f'{i}.12.2025') for i in [3,1,2,4,5]]
        d['entries'].append(weekly_entry('Sonntag','10:00','Gottesdienst'))
        row=template_row(d)
        pages=template_pages(json.loads(json.dumps(row)))
        self.assertEqual(len(pages),3)
        self.assertEqual([len([e for e in p['entries'] if e['day']=='Montag']) for p in pages],[3,3,1])
        self.assertEqual([len([e for e in p['entries'] if e['day']==UPCOMING]) for p in pages],[2,2,1])
        self.assertEqual(sorted(e['text'] for p in pages for e in p['entries']),sorted(e['text'] for e in d['entries']))
        self.assertEqual([e['time'] for p in pages for e in p['entries'] if e['day']=='Montag'],[f'{h:02d}:00' for h in range(8,15)])
        self.assertEqual(len(template_slides(row)),3)
        self.assertEqual(check_plan([row],lambda x:[],section_key),[])

    def test_rhythm_filter_preserves_hidden_entries_and_today_week(self):
        d=self.data() # KW45 odd; opening Sunday is KW44 even
        d['entries']=[weekly_entry('Heute','08:00','Heute gerade',rhythm='even'),
                      weekly_entry('Heute','09:00','Heute ungerade',rhythm='odd'),
                      weekly_entry('Montag','08:00','Montag gerade',rhythm='even'),
                      weekly_entry('Montag','09:00','Montag ungerade',rhythm='odd')]
        self.assertEqual(len(template_pages(template_row(d))[0]['entries']),4)
        d['filter_rhythm']=True
        row=template_row(d)
        self.assertEqual([e['text'] for e in template_pages(row)[0]['entries']],['Heute gerade','Montag ungerade'])
        self.assertEqual(len(row['template']['entries']),4)
        saved=default_template('weekly',dt.date(2026,12,18),saved=row['template'])
        self.assertEqual((saved['year'],saved['week']),(2026,52))
        self.assertEqual(len(saved['entries']),4)
        self.assertEqual([e['text'] for e in template_pages(template_row(saved))[0]['entries']],['Heute ungerade','Montag gerade'])

    def test_sample_is_explicit_and_edits_preserve_routing(self):
        d=self.data();d['entries']=sample_weekly_entries()
        self.assertEqual(len(template_pages(template_row(d))),1)
        self.assertEqual(len(d['entries']),13)
        row=template_row(d);row['title']='Mein Wochenplan';row['outputs']=['Beamer']
        edited=copy.deepcopy(d);edited['entries'].pop()
        new=template_row(edited,row)
        self.assertEqual(new['outputs'],['Beamer']);self.assertEqual(new['title'],'Mein Wochenplan')
        self.assertEqual(len(row['template']['entries']),13)
        self.assertEqual(len(new['template']['entries']),12)
        self.assertEqual(default_template('weekly')['entries'],[])

    def test_native_weekly_canvas_and_live_snapshot(self):
        import tkinter as tk
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            from template_tools import draw_template
            d=self.data();d['entries']=sample_weekly_entries()+[weekly_entry(UPCOMING,'19:00','Gemeindeabend','21.11.2025')]
            page=template_pages(template_row(d))[0]
            surface=mapped_surface(root);surface.template_slide(page)
            labels=lambda c:[c.itemcget(i,'text') for i in c.find_all() if c.type(i)=='text']
            live=labels(surface)
            self.assertIn('Heute',live);self.assertIn('Sonntag',live);self.assertIn('Bevorstehende Termine:',live)
            self.assertIn('KW 45 · 02.11. – 09.11.2025',live)
            self.assertTrue(any('Gemeindeabend' in s for s in live))
            self.assertEqual(sum(surface.type(i)=='image' for i in surface.find_all()),1)
            tile=tk.Canvas(root,width=960,height=540)
            refs=draw_template(tile,page,(0,0,960,540))
            self.assertEqual(labels(tile),live)
            for i in tile.find_all():
                bbox=tile.bbox(i)
                if bbox:self.assertTrue(bbox[0]>=-2 and bbox[1]>=-2 and bbox[2]<=962 and bbox[3]<=542,(tile.type(i),bbox))
            page['entries'].clear();surface.draw()
            self.assertEqual(labels(surface),live)
        finally:root.destroy()

    def test_native_editor_import_sample_upcoming_and_save(self):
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
            TemplateDialogs.template_dialog(a,kind='weekly');w=dialogs[-1];root.update()
            tree=next(x for x in walk(w) if isinstance(x,ttk.Treeview))
            self.assertEqual(len(tree.get_children()),0)
            with patch('template_dialogs.mb.askyesno',return_value=True):button(w,'Termine aus Muster übernehmen …').invoke()
            self.assertEqual(len(tree.get_children()),13)
            button(w,'Hinzufügen …').invoke();child=dialogs[-1];root.update()
            day=next(x for x in walk(child) if isinstance(x,ttk.Combobox));day.set(UPCOMING)
            fields=[x for x in walk(child) if type(x) is ttk.Entry]
            for field,value in zip(fields,['18:30','30.12.2026','Gemeindeabend']):
                field.delete(0,'end');field.insert(0,value)
            button(child,'Übernehmen').invoke()
            self.assertEqual(len(tree.get_children()),14)
            button(w,'Zum Ablauf hinzufügen').invoke()
            row=a.append.call_args.args[0]
            self.assertEqual(row['template']['type'],'weekly')
            self.assertTrue(any(e['day']==UPCOMING and e['date']=='30.12.2026' and e['text']=='Gemeindeabend' for e in row['template']['entries']))
        finally:root.destroy()
