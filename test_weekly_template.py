import copy
import datetime as dt
import json
import unittest
from unittest.mock import Mock,patch

from weekly_template import DAYS,UPCOMING,WEEKLY_COLORS,LEGACY_WEEKLY_COLORS,next_service_week,weekly_dates,weekly_range,weekly_entry,weekly_chunks,sample_weekly_entries,weekly_heading,weekly_slots
from template_tools import default_template,template_row,template_pages,template_slides,validate_template,artwork,builtin_image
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
        self.assertEqual(d['entries'],[e for e in sample_weekly_entries() if e['day']!=UPCOMING])
        self.assertTrue(d['logo'])
        self.assertEqual(artwork(d['logo']).size,(1918,1078))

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
        self.assertEqual([len([e for e in p['entries'] if e['day']==UPCOMING]) for p in pages],[4,1,0])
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
        self.assertEqual(len(d['entries']),15)
        row=template_row(d);row['title']='Mein Wochenplan';row['outputs']=['Beamer']
        edited=copy.deepcopy(d);edited['entries'].pop()
        new=template_row(edited,row)
        self.assertEqual(new['outputs'],['Beamer']);self.assertEqual(new['title'],'Mein Wochenplan')
        self.assertEqual(len(row['template']['entries']),15)
        self.assertEqual(len(new['template']['entries']),14)
        self.assertEqual(default_template('weekly')['entries'],[e for e in sample_weekly_entries() if e['day']!=UPCOMING])

    def test_reference_heading_slots_and_style(self):
        d=self.data();d['entries']=sample_weekly_entries()
        page=template_pages(template_row(d))[0]
        self.assertEqual(weekly_heading(page),'Wochenübersicht KW 45, 02.11. – 09.11.2025')
        expected={'Heute':[],'Montag':[2],'Dienstag':[0,1],'Mittwoch':[2],
                  'Donnerstag':[0,1,2],'Freitag':[1,2],'Samstag':[0],'Sonntag':[0]}
        for day in DAYS:
            self.assertEqual([i for i,e in weekly_slots([e for e in page['entries'] if e['day']==day])],expected[day])
        self.assertEqual([e['text'] for e in page['entries'] if e['day']=='Samstag'],['Probe Kindermusical'])
        self.assertEqual(len([e for e in page['entries'] if e['day']==UPCOMING]),4)
        same_time=[weekly_entry('Montag','20:00',str(i)) for i in range(3)]
        self.assertEqual([slot for slot,e in weekly_slots(same_time)],[0,1,2])

    def test_legacy_defaults_migrate_without_changing_custom_colors(self):
        d=self.data();d.pop('weekly_design_version');d['colors']=dict(LEGACY_WEEKLY_COLORS,highlight='#123456')
        d['logo']=builtin_image('template-weekly-logo.png')
        updated=validate_template(d)
        self.assertEqual(updated['colors'],dict(WEEKLY_COLORS,highlight='#123456'))
        self.assertEqual(artwork(updated['logo']).size,(1918,1078))
        d['logo']=''
        self.assertEqual(validate_template(d)['logo'],'')
        updated['colors']['sidebar']=LEGACY_WEEKLY_COLORS['sidebar']
        self.assertEqual(validate_template(updated)['colors']['sidebar'],LEGACY_WEEKLY_COLORS['sidebar'])

    def test_reference_render_and_long_appointments(self):
        from weekly_render import render_weekly,appointment_lines,ROWS,COL_WIDTH,measure,px
        d=self.data();d['entries']=sample_weekly_entries()
        page=template_pages(template_row(d))[0]
        im=render_weekly(page,artwork(page['logo']))
        self.assertEqual(im.size,(1920,1080))
        def pixel(x,y):return im.getpixel((px(x),px(y)))
        # KW 50 two-column card colours, gutters and upcoming area.
        self.assertEqual(pixel(50,350),(240,228,209))
        self.assertEqual(pixel(50,490),(240,228,209))
        self.assertEqual(pixel(5,5),(255,255,255))
        self.assertEqual(pixel(24,397),(255,255,255))  # rounded corner
        self.assertEqual(pixel(490,166.96),(255,255,255))
        self.assertEqual(pixel(700,500),(255,255,250))
        self.assertNotEqual(render_weekly(page,None).tobytes(),im.tobytes())
        for row in range(3):
            entry=weekly_entry('Montag','08:00','W'*100,rhythm='odd')
            lines=appointment_lines(entry,ROWS[row],ROWS[row+1],COL_WIDTH-14)
            self.assertTrue(all(measure(t,size)<=COL_WIDTH-14 for t,size,b in lines))
            self.assertLessEqual(lines[-1][2]+lines[-1][1]*.25,ROWS[row+1]-2)
            self.assertEqual(''.join(t for t,size,b in lines[1:-2]),entry['text'])
        page['entries'].append(weekly_entry(UPCOMING,'19:00','Gemeindeabend','21.11.2025'))
        self.assertNotEqual(render_weekly(page,artwork(page['logo'])).tobytes(),im.tobytes())

    def test_safe_margins_and_configured_font_sizes(self):
        from PIL import Image,ImageChops
        from weekly_render import render_weekly,px,bounded_lines,font,measure
        from weekly_template import WEEKLY_FONT_SIZES
        d=self.data();d['entries']=sample_weekly_entries()
        d.pop('font_sizes')
        self.assertEqual(validate_template(d)['font_sizes'],WEEKLY_FONT_SIZES)
        page=template_pages(template_row(d))[0]
        logo=artwork(page['logo'])
        im=render_weekly(page,logo)
        d['font_sizes']=dict(WEEKLY_FONT_SIZES,appointment='24',title=42,day=24,rhythm=16)
        stored=template_row(d)
        restored=default_template('weekly',saved=json.loads(json.dumps(stored['template'])))
        self.assertEqual(restored['font_sizes']['appointment'],24)
        self.assertEqual(restored['font_sizes']['title'],42)
        bigger=render_weekly(template_pages(stored)[0],logo)
        self.assertNotEqual(im.tobytes(),bigger.tobytes())
        for image in (im,bigger):
            bbox=ImageChops.difference(image,Image.new('RGB',image.size,page['colors']['background'])).getbbox()
            self.assertGreaterEqual(bbox[0],px(30))
            self.assertGreaterEqual(bbox[1],px(20))
            self.assertLessEqual(bbox[2],px(930))
            self.assertLessEqual(bbox[3],px(520))
        self.assertEqual(bounded_lines('Termin',24,401,48)[0][1],24)
        for width,height in ((268,15),(401,15),(255,19)):
            lines=bounded_lines('W'*100,48,width,height)
            self.assertEqual(''.join(line for line,_,_ in lines),'W'*100)
            for line,size,y in lines:
                self.assertLessEqual(measure(line,size),width)
                self.assertLessEqual(y+font(size).getbbox(line,anchor='lt')[3]/2,height)
        with self.assertRaises(ValueError):validate_template(dict(d,font_sizes={'title':49}))

    def test_shared_sunday_card_paginates_without_losing_entries(self):
        d=self.data();d['entries']=[weekly_entry(day,'10:00',f'{day} {i}') for day in ('Heute','Sonntag') for i in range(3)]
        pages=template_pages(template_row(d))
        self.assertEqual([len(p['entries']) for p in pages],[3,3])
        self.assertCountEqual([e for p in pages for e in p['entries']],d['entries'])

    def test_native_weekly_canvas_and_live_snapshot(self):
        import tkinter as tk
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            from gui_test_tools import mapped_surface
            from template_tools import draw_template
            d=self.data();d['entries']=sample_weekly_entries()+[weekly_entry(UPCOMING,'19:00','Gemeindeabend','21.11.2025')]
            page=next(p for p in template_pages(template_row(d)) if any(e['text']=='Gemeindeabend' for e in p['entries']))
            surface=mapped_surface(root);surface.template_slide(page)
            live=copy.deepcopy(surface.template_page)
            self.assertEqual(live,page)
            self.assertTrue(any(e['text']=='Gemeindeabend' for e in live['entries']))
            self.assertEqual(sum(surface.type(i)=='image' for i in surface.find_all()),1)
            tile=tk.Canvas(root,width=960,height=540)
            refs=draw_template(tile,page,(0,0,960,540))
            self.assertEqual(len(refs),1)
            self.assertEqual(sum(tile.type(i)=='image' for i in tile.find_all()),1)
            for i in tile.find_all():
                bbox=tile.bbox(i)
                if bbox:self.assertTrue(bbox[0]>=-2 and bbox[1]>=-2 and bbox[2]<=962 and bbox[3]<=542,(tile.type(i),bbox))
            page['entries'].clear();surface.draw()
            self.assertEqual(surface.template_page,live)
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
            from font_size_controls import font_size_options
            TemplateDialogs.template_dialog(a,kind='weekly',manage=True);w=dialogs[-1];root.update()
            notebook=next(x for x in walk(w) if isinstance(x,ttk.Notebook))
            self.assertEqual([notebook.tab(t,'text') for t in notebook.tabs()],['Inhalte','Gestaltung','Schriftgrößen'])
            notebook.select(notebook.tabs()[2]);root.update()
            size_selector=next(x for x in walk(w) if isinstance(x,ttk.Combobox) and tuple(map(str,x.cget('values')))==tuple(map(str,font_size_options(8,48))))
            size_selector.set('40');root.update()
            with patch('template_dialogs.mb.askyesno',return_value=True):button(w,'Standard speichern').invoke()
            TemplateDialogs.template_dialog(a,kind='weekly');w=dialogs[-1];root.update()
            self.assertFalse(any(isinstance(x,ttk.Notebook) for x in walk(w)))
            tree=next(x for x in walk(w) if isinstance(x,ttk.Treeview))
            self.assertEqual(len(tree.get_children()),len([e for e in sample_weekly_entries() if e['day']!=UPCOMING]))
            with patch('template_dialogs.mb.askyesno',return_value=True):button(w,'Termine aus Muster übernehmen …').invoke()
            self.assertEqual(len(tree.get_children()),15)
            button(w,'Hinzufügen …').invoke();child=dialogs[-1];root.update()
            day=next(x for x in walk(child) if isinstance(x,ttk.Combobox));day.set(UPCOMING)
            fields=[x for x in walk(child) if type(x) is ttk.Entry]
            for field,value in zip(fields,['18:30','30.12.2026','Gemeindeabend']):
                field.delete(0,'end');field.insert(0,value)
            button(child,'Übernehmen').invoke()
            self.assertEqual(len(tree.get_children()),16)
            button(w,'Zum Ablauf hinzufügen').invoke()
            row=a.append.call_args.args[0]
            self.assertEqual(row['template']['type'],'weekly')
            self.assertEqual(row['template']['font_sizes']['title'],40)
            self.assertTrue(any(e['day']==UPCOMING and e['date']=='30.12.2026' and e['text']=='Gemeindeabend' for e in row['template']['entries']))
        finally:root.destroy()
