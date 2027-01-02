import datetime
import queue
import threading
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from churchtools_agenda_info import AgendaInfoLoader, agenda_modified_label, read_agenda_label


class AgendaInfoTests(unittest.TestCase):
    def test_timezone_and_agenda_metadata_only(self):
        tz=datetime.timezone(datetime.timedelta(hours=1))
        agenda={'meta':{'modifiedDate':'2026-12-22T23:15:00Z'},
                'items':[{'meta':{'modifiedDate':'2026-12-25T10:00:00Z'}}]}
        self.assertEqual(agenda_modified_label(agenda,tz),
                         'Zuletzt geändert: 23.12.2026 · 00:15 Uhr · Bearbeiter nicht verfügbar')
        for data in ({},None,{'meta':None},{'meta':{'createdDate':'2026-12-22T10:00:00Z'}},
                     {'meta':{'modifiedDate':'invalid'}},{'meta':{'modifiedDate':'2026-12-22'}},
                     {'event':{'meta':{'modifiedDate':'2026-12-22T10:00:00Z'}}}):
            self.assertEqual(agenda_modified_label(data,tz),'Letzte Änderung: nicht verfügbar')

    def test_editor_from_own_agenda_metadata_or_person_lookup(self):
        tz=datetime.timezone.utc
        base='Zuletzt geändert: 22.12.2026 · 23:15 Uhr'
        agenda={'meta':{'modifiedDate':'2026-12-22T23:15:00Z',
                        'modifiedPerson':{'id':42,'firstName':'Max','lastName':'Muster'}},
                'items':[{'meta':{'modifiedPerson':{'name':'Falsche Person'}}}]}
        resolve=Mock(return_value='Nicht verwenden')
        self.assertEqual(agenda_modified_label(agenda,tz,resolve),base+' · von Max Muster')
        resolve.assert_not_called()
        agenda['meta']['modifiedPerson']={'id':42}
        resolve.return_value='Max Muster'
        self.assertEqual(agenda_modified_label(agenda,tz,resolve),base+' · von Max Muster')
        resolve.assert_called_once_with(42)
        del agenda['meta']['modifiedPerson']
        agenda['meta']['modifiedPersonId']='42'
        self.assertEqual(agenda_modified_label(agenda,tz,resolve),base+' · von Max Muster')
        del agenda['meta']['modifiedPersonId']
        self.assertEqual(agenda_modified_label(agenda,tz,resolve),base+' · Bearbeiter nicht verfügbar')

    def test_person_denied_still_shows_agenda_date(self):
        client=Mock()
        client.agenda_preview.return_value={'meta':{'modifiedDate':'2026-12-22T10:00:00Z','modifiedPerson':{'id':42}}}
        client.get.side_effect=HTTPError('https://example.invalid',403,'',{},None)
        label=read_agenda_label(client,1)
        self.assertIn('Zuletzt geändert:',label)
        self.assertTrue(label.endswith(' · Bearbeiter nicht verfügbar'))
        client.get.assert_called_once_with('/persons/42')

    def test_shared_last_editor_is_only_looked_up_once_per_refresh(self):
        client=Mock()
        client.agenda_preview.return_value={'meta':{'modifiedDate':'2026-12-22T10:00:00Z','modifiedPerson':{'id':42}}}
        client.get.return_value={'firstName':'Max','lastName':'Muster'}
        loader=AgendaInfoLoader(client,[{'id':1},{'id':2},{'id':3}])
        results=dict(loader.results.get(timeout=2) for _ in range(3))
        self.assertTrue(all(label.endswith(' · von Max Muster') for label in results.values()))
        client.get.assert_called_once_with('/persons/42')

    def test_missing_and_forbidden_distinguished(self):
        client=Mock()
        for code,expected in [(404,'Kein Ablaufplan verfügbar'),
                              (403,'Letzte Änderung: keine Leseberechtigung'),
                              (500,'Letzte Änderung: nicht abrufbar')]:
            client.agenda_preview.side_effect=HTTPError('https://example.invalid',code,'',{},None)
            self.assertEqual(read_agenda_label(client,1),expected)
        client.agenda_preview.side_effect=TimeoutError()
        self.assertEqual(read_agenda_label(client,1),'Letzte Änderung: nicht abrufbar')

    def test_background_results_keep_event_identity(self):
        client=Mock()
        client.agenda_preview.side_effect=lambda i: {'meta':{'modifiedDate':f'2026-12-{i:02}T10:00:00Z'}}
        loader=AgendaInfoLoader(client,[{'id':21},{'id':22},{'id':23}])
        results=dict(loader.results.get(timeout=2) for _ in range(3))
        self.assertEqual(set(results),{0,1,2})
        for i,event_id in enumerate((21,22,23)):
            self.assertEqual(results[i],agenda_modified_label({'meta':{'modifiedDate':f'2026-12-{event_id:02}T10:00:00Z'}}))
        self.assertEqual(client.agenda_preview.call_count,3)
        client.download_file.assert_not_called()

    def test_cancellation_stops_new_metadata_requests(self):
        client=Mock()
        started=threading.Event();release=threading.Event()
        def blocked(i):
            started.set();release.wait(2)
            return {}
        client.agenda_preview.side_effect=blocked
        loader=AgendaInfoLoader(client,[{'id':1},{'id':2}],workers=1)
        try:
            self.assertTrue(started.wait(2))
            loader.cancel();release.set()
            with self.assertRaises(queue.Empty):loader.results.get(timeout=.1)
            client.agenda_preview.assert_called_once_with(1)
        finally:release.set()

    def test_refresh_icon_has_transparent_background_and_visible_strokes(self):
        from workspace_style import refresh_icon_image,palette
        for mode in ('light','dark'):
            icon=refresh_icon_image(palette(mode)['ink'])
            self.assertEqual(icon.size,(22,22))
            alpha=icon.getchannel('A')
            self.assertEqual(alpha.getpixel((0,0)),0)
            self.assertEqual(alpha.getextrema(),(0,255))

    def test_refresh_icon_resolves_native_tk_foreground_color(self):
        from workspace_style import refresh_icon_image
        widget=Mock();widget.winfo_rgb.return_value=(65535,0,25700)
        icon=refresh_icon_image('systemTextColor',tk_widget=widget)
        widget.winfo_rgb.assert_called_once_with('systemTextColor')
        self.assertEqual(icon.tobytes(),refresh_icon_image('#FF0064').tobytes())

    def test_event_picker_shows_metadata_in_correct_row(self):
        import time
        import tkinter as tk
        from app import App
        from dialog_tools import DialogTools
        from workspace_style import palette
        from unittest.mock import patch
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            # A transient of a withdrawn root may remain unmapped on Windows.
            # Map the owner so the canvas receives its real width before measuring rows.
            root.geometry('1000x800');root.update()
            owner=DialogTools();owner.r=root;owner.ui_palette=palette('light')
            owner.churchtools_url='https://example.church.tools';owner.churchtools_token='test'
            import sqlite3
            owner.db=sqlite3.connect(':memory:')
            self.addCleanup(owner.db.close)
            owner.db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            owner.db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(v,43,3,16,v) for v in ('Schlachter 2000','Luther 1912')])
            owner.cfg={'churchtools_bible_version':'Schlachter 2000'}
            owner.version=tk.StringVar(master=root,value='Luther 1912')
            owner.guarded=lambda fn:fn()
            client=Mock()
            client.events.return_value=[{'id':1,'name':'Gottesdienst','startDate':'2026-12-27T09:00:00Z'},
                                        {'id':2,'name':'Gebetsabend','startDate':'2026-12-30T18:00:00Z'}]
            agenda={'meta':{'modifiedDate':'2026-12-22T13:30:00Z','modifiedPerson':{'firstName':'Max','lastName':'Muster'}}}
            client.agenda_preview.side_effect=lambda i: agenda if i==1 else {}
            with patch('churchtools_client.ChurchTools',return_value=client):
                App.churchtools_dialog(owner)
                dialog=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                def descendants(w):
                    for child in w.winfo_children():
                        yield child
                        yield from descendants(child)
                from tkinter import ttk
                self.assertFalse(any(isinstance(w,(ttk.Combobox,ttk.Checkbutton)) for w in descendants(dialog)))
                self.assertEqual(owner.cfg['churchtools_bible_version'],'Schlachter 2000')
                refresh=next(w for w in descendants(dialog) if isinstance(w,ttk.Button) and w.cget('text')=='Aktualisieren')
                search=next(w for w in descendants(dialog) if isinstance(w,ttk.Entry))
                self.assertIs(refresh.master,search.master)
                self.assertEqual(str(refresh.cget('compound')),'image')
                self.assertTrue(refresh.cget('image'))
                canvas=next(w for w in descendants(dialog) if isinstance(w,tk.Canvas))
                def labels():
                    return [(canvas.itemcget(i,'text'),canvas.coords(i)[1])
                            for i in canvas.find_all() if canvas.type(i)=='text']
                expected=agenda_modified_label(agenda)
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    root.update()
                    if canvas.winfo_width()>400 and {expected,'Letzte Änderung: nicht verfügbar','Gottesdienst','Gebetsabend'}<=set(dict(labels())):break
                    time.sleep(.02)
                texts=dict(labels())
                self.assertGreater(canvas.winfo_width(),400)
                self.assertIn('Gottesdienst',texts)
                self.assertIn('Gebetsabend',texts)
                self.assertIn(expected,texts)
                self.assertIn('Letzte Änderung: nicht verfügbar',texts)
                self.assertLess(texts['Gottesdienst'],texts[expected])
                self.assertLess(texts[expected],texts['Gebetsabend'])
                self.assertGreater(texts['Letzte Änderung: nicht verfügbar'],texts['Gebetsabend'])
                self.assertLess(refresh.winfo_rooty(),canvas.winfo_rooty())
                self.assertGreater(refresh.winfo_rootx(),search.winfo_rootx())
                self.assertFalse(refresh.instate(['disabled']))
                refresh.invoke()
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    root.update()
                    if client.events.call_count>=2 and not refresh.instate(['disabled']):break
                    time.sleep(.02)
                self.assertEqual(client.events.call_count,2)
                self.assertFalse(refresh.instate(['disabled']))
                client.download_file.assert_not_called()
        finally:root.destroy()


if __name__=='__main__':unittest.main()
