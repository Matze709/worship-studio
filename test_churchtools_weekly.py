import datetime as dt
import unittest
from unittest.mock import Mock,patch
from urllib.parse import urlsplit,parse_qs

from churchtools_client import ChurchTools
from churchtools_weekly import (DEFAULT_CALENDARS,calendar_catalog,calendar_selection,
    occurrence_entries,fetch_weekly_entries,imported_weekly_row)
from template_tools import default_template
from weekly_template import weekly_entry

BASE='https://example.church.tools/api'

def catalog_data():
    names=[pair[0] for pair in DEFAULT_CALENDARS]+['Private Veranstaltungen','Bandproben','Mobiler Beamer','Gemeindeleitung','Geburtstage · Alle','Birthday','Meine Dienste']
    return [{'id':i,'name':name} for i,name in enumerate(names,1)]

def occurrence(calendar,title,start,**kwargs):
    return {'base':dict(id=24,calendar={'id':calendar},caption=title,
                        startDate='2025-01-01T10:00:00Z',repeatId=7,**kwargs),
            'calculated':{'startDate':start}}

class CalendarImportTests(unittest.TestCase):
    def test_connection_token_placeholder_reuses_secret_and_accepts_replacement(self):
        from app import App
        from types import SimpleNamespace
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs;widgets.append(item);return item
        a=Mock(cfg={'churchtools_url':BASE},churchtools_url='',churchtools_token='')
        w=a.dialog_window.return_value
        w.after.side_effect=lambda delay,fn:fn()
        w.winfo_exists.return_value=True
        secret='old-test-token-with-many-characters'
        def client(address,token,**kwargs):
            return SimpleNamespace(base=address+'/api',token=token,events=lambda:[])
        def thread(*args,target,**kwargs):
            return SimpleNamespace(start=target)
        with patch.multiple('app.ttk',Frame=widget,Button=widget,Label=widget,Entry=widget),\
             patch('app.tk.StringVar',side_effect=Var),\
             patch('churchtools_connection.load_connection',return_value=(BASE,secret)),\
             patch('churchtools_connection.save_connection') as persist,\
             patch('churchtools_client.ChurchTools',side_effect=client) as connect,\
             patch('download_confirmation.approval_for'),patch('threading.Thread',side_effect=thread):
            App.churchtools_settings(a)
            token_field=next(x for x in widgets if x.options.get('show')=='*')
            token=token_field.options['textvariable']
            url=next(x.options['textvariable'] for x in widgets if 'textvariable' in x.options and x.options['textvariable'].get()=='example')
            save=next(x.options['command'] for x in widgets if x.options.get('text')=='Verbindung testen & speichern')
            self.assertEqual(token.get(),'*')
            focus=next(c.args[1] for c in token_field.bind.call_args_list if c.args[0]=='<FocusIn>')
            blur=next(c.args[1] for c in token_field.bind.call_args_list if c.args[0]=='<FocusOut>')
            focus();self.assertEqual(token.get(),'')
            blur();self.assertEqual(token.get(),'*')
            save()
            self.assertEqual(connect.call_args.args,('https://example.church.tools',secret))
            self.assertEqual(persist.call_args.args[1:],(BASE,secret))
            self.assertEqual(token.get(),'*')
            url.set('different')
            save()
            self.assertEqual(connect.call_count,1) # Never send the saved secret to a different tenant.
            focus();token.set('replacement-secret');blur()
            save()
            self.assertEqual(connect.call_args.args,('https://different.church.tools','replacement-secret'))
            self.assertEqual(persist.call_args.args[1:],('https://different.church.tools/api','replacement-secret'))
            self.assertEqual(token.get(),'*')
            save();self.assertEqual(connect.call_args.args[1],'replacement-secret')

    def test_exact_default_selection_and_birthdays_excluded_even_if_saved(self):
        catalog=calendar_catalog(catalog_data())
        self.assertNotIn('12',catalog);self.assertNotIn('13',catalog);self.assertNotIn('14',catalog)
        ids,warnings=calendar_selection(catalog,None,BASE)
        self.assertEqual(ids,list(map(str,range(1,8))));self.assertFalse(warnings)
        ids,warnings=calendar_selection(catalog,{'base':BASE,'ids':[1,6,12,13]},BASE)
        self.assertEqual(ids,['1','6']);self.assertTrue(warnings)
        self.assertEqual(calendar_selection(catalog,{'base':'https://other.invalid/api','ids':[8]},BASE)[0],list(map(str,range(1,8))))
        self.assertEqual(calendar_selection(catalog,{'base':BASE,'ids':[]},BASE)[0],[])

    def test_missing_and_ambiguous_defaults_never_include_unchecked_calendar(self):
        catalog=calendar_catalog([{'id':1,'name':'Bibel- und Gebetsstunde'},{'id':2,'name':'Chor'},
                                  {'id':3,'name':'Chor'},{'id':4,'name':'Frauenkreis'},{'id':5,'name':'Andere'}])
        ids,warnings=calendar_selection(catalog,None,BASE)
        self.assertEqual(ids,['1','4']);self.assertTrue(any('Chor' in w for w in warnings))

    def test_api_query_only_selected_ids_and_paginated(self):
        client=ChurchTools(BASE,'test')
        client.get_response=Mock(side_effect=[
            {'data':[{'id':1}],'meta':{'pagination':{'lastPage':2}}},
            {'data':[{'id':2}],'meta':{'pagination':{'lastPage':2}}}])
        self.assertEqual(client.calendar_appointments(['1','6','1'],dt.date(2026,12,27),dt.date(2027,1,4)),[{'id':1},{'id':2}])
        q=[parse_qs(urlsplit(call.args[0]).query) for call in client.get_response.call_args_list]
        self.assertEqual(q[0],{'calendar_ids[]':['1','6'],'from':['2026-12-27'],'to':['2027-01-04']})
        self.assertEqual(q[1]['page'],['2'])
        client.get_response.reset_mock()
        with self.assertRaises(ValueError):client.calendar_appointments([],dt.date.today(),dt.date.today())
        client.get_response.assert_not_called()

    def test_week_dates_recurrence_timezone_filters_and_all_day(self):
        tz=dt.timezone(dt.timedelta(hours=1))
        rows=[
            occurrence(1,'Heute','2026-12-27T09:00:00Z'),
            occurrence(6,'Chor','2026-12-28T18:00:00Z'),
            occurrence(6,'Chor','2026-12-28T18:00:00Z'),
            occurrence(7,'Verschoben','2026-12-31T23:30:00Z'),
            occurrence(3,'Gottesdienst','2027-01-03T09:00:00Z'),
            occurrence(2,'Freizeit','2026-12-30T00:00:00Z',allDay=True),
            occurrence(2,'Entfällt','2026-12-30T00:00:00Z',isCancelled=True),
            occurrence(8,'Privat','2026-12-28T18:00:00Z'),
            occurrence(12,'Geburtstag','2026-12-28T18:00:00Z'),
            occurrence(1,'Geburtstage','2026-12-28T18:00:00Z'),
            occurrence(1,'Vorher','2026-12-26T09:00:00Z'),
            occurrence(1,'Nachher','2027-01-04T09:00:00Z'),
        ]
        rows[1]['base']['information']='Vertraulicher Anhang'
        entries,warnings=occurrence_entries(rows,list(map(str,range(1,8))),2026,53,tz)
        self.assertFalse(warnings)
        self.assertEqual([(e['day'],e['time'],e['text']) for e in entries],[
            ('Heute','10:00','Heute'),('Montag','19:00','Chor'),('Mittwoch','','Freizeit'),
            ('Freitag','00:30','Verschoben'),('Sonntag','10:00','Gottesdienst')])
        self.assertTrue(all(e['rhythm']=='all' for e in entries))

    def test_automatic_template_preserves_style_and_replaces_old_appointments(self):
        client=Mock(base=BASE);client.calendars.return_value=catalog_data()
        client.calendar_appointments.return_value=[occurrence(6,'Chorprobe','2026-12-28T19:00:00Z'),
                                                    occurrence(8,'Privat','2026-12-28T19:00:00Z')]
        saved=default_template('weekly',today=dt.date(2026,12,13))
        saved['font_sizes']['appointment']=23;saved['colors']['highlight']='#123456'
        saved['entries']=[weekly_entry('Montag','11:00','Alter Mustertermin')]
        row,warnings=imported_weekly_row(client,dt.date(2026,12,27),None,saved)
        data=row['template']
        self.assertTrue(row['churchtools_attachment']);self.assertEqual((data['year'],data['week']),(2026,53))
        self.assertEqual(data['font_sizes']['appointment'],23)
        self.assertEqual(data['colors']['highlight'],'#123456')
        self.assertEqual([e['text'] for e in data['entries']],['Chorprobe']);self.assertFalse(warnings)
        client.calendar_appointments.assert_called_once_with(list(map(str,range(1,8))),dt.date(2026,12,27),dt.date(2027,1,4))

    def test_no_visible_calendar_or_failed_api_never_creates_fake_entries(self):
        client=Mock(base=BASE);client.calendars.return_value=[{'id':50,'name':'Geburtstage'}]
        with self.assertRaises(ValueError):fetch_weekly_entries(client,2026,53,None)
        client.calendar_appointments.assert_not_called()
        client.calendars.return_value=catalog_data()
        client.calendar_appointments.side_effect=OSError('offline')
        with self.assertRaises(OSError):imported_weekly_row(client,dt.date(2026,12,27),None)


class CalendarSettingsNavigationTests(unittest.TestCase):
    def test_calendar_settings_are_separate_and_keep_existing_selection(self):
        from types import SimpleNamespace
        from app import App
        from display_tools import DisplayTools
        from workspace_style import palette,draw_toolbar_icon
        from churchtools_weekly import SETTINGS_KEY

        saved={'base':BASE,'ids':['1','6']}
        a=Mock();a.cfg={SETTINGS_KEY:saved};a.ui_palette=palette('light')
        a.guarded.side_effect=lambda fn:fn()
        w=a.dialog_window.return_value
        widgets=[]
        def widget(*args,**kwargs):
            item=Mock()
            item.options=kwargs
            item.winfo_children.return_value=[]
            item.yview.return_value=(0.0,1.0)
            widgets.append(item)
            return item
        def variable(*args,**kwargs):
            var=Mock();var.get.return_value=kwargs.get('value','')
            return var

        with patch.multiple('display_tools.tk',Frame=widget,Label=widget,Canvas=widget,StringVar=variable), \
             patch.multiple('display_tools.ttk',Frame=widget,Button=widget,Label=widget,Entry=widget,Scrollbar=widget,Style=Mock()), \
             patch('churchtools_weekly.calendar_settings_dialog') as calendar, \
             patch('developer_features.developer_settings_dialog') as developer, \
             patch('workspace_style.draw_toolbar_icon',wraps=draw_toolbar_icon) as icon:
            DisplayTools.software_settings(a)
            viewport=next(item for item in widgets if any('yscrollcommand' in call.kwargs for call in item.configure.call_args_list))
            scrollbar=next(item for item in widgets if item.options.get('orient')=='vertical')
            update=next(call.kwargs['yscrollcommand'] for call in viewport.configure.call_args_list if 'yscrollcommand' in call.kwargs)
            update('0','1');scrollbar.pack.assert_not_called()
            update('0','.5');scrollbar.pack.assert_called_once()
            update('0','1');scrollbar.pack_forget.assert_called_once()
            wheel=next(call.args[1] for call in viewport.bind.call_args_list if call.args[0]=='<MouseWheel>')
            wheel(SimpleNamespace(delta=-120));viewport.yview_scroll.assert_not_called()
            viewport.yview.return_value=(0,.5)
            wheel(SimpleNamespace(delta=-120));viewport.yview_scroll.assert_called_once_with(1,'units')
            self.assertEqual([call.args[1] for call in icon.call_args_list],['palette','folder'])
            for call in icon.call_args_list:
                self.assertEqual(call.kwargs['size'],24)
                call.args[0].create_line.assert_called()
            category=next(item for item in widgets if item.options.get('text')=='Präsentation')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            card=next(item for item in widgets if item.options.get('text')=='Vorlagen verwalten')
            open_templates=next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')
            open_templates(SimpleNamespace(widget=card));a.manage_templates.assert_called_once_with(parent=w)
            category=next(item for item in widgets if item.options.get('text')=='Lieder')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            section_icon=icon.call_args
            self.assertEqual(section_icon.args[1],'palette')
            self.assertEqual(section_icon.kwargs['size'],24)
            self.assertTrue(all(call.kwargs['fill']==section_icon.args[4] for call in section_icon.args[0].create_oval.call_args_list))
            card=next(item for item in widgets if item.options.get('text')=='Abschnittsfarben')
            next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')(SimpleNamespace(widget=card))
            a.section_color_settings.assert_called_once_with()
            category=next(item for item in widgets if item.options.get('text')=='Verbindungen')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            self.assertTrue(any(item.options.get('text')=='ChurchTools' for item in widgets))
            card=next(item for item in widgets if item.options.get('text')=='ChurchTools-Import')
            open_import=next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')
            open_import(SimpleNamespace(widget=card))
            a.churchtools_import_settings.assert_called_once_with(w)
            card=next(item for item in widgets if item.options.get('text')=='Wochenplan – Kalenderimport')
            open_calendar=next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')
            open_calendar(SimpleNamespace(widget=card))
            calendar.assert_called_once_with(a,w)
            self.assertTrue(any(call.args[1]=='calendar' for call in icon.call_args_list))
            category=next(item for item in widgets if item.options.get('text')=='Bibliothek')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            self.assertTrue(any(item.options.get('text')=='Bibelmodule' for item in widgets))
            self.assertTrue(any(call.args[1]=='book' for call in icon.call_args_list))
            a.churchtools_settings.assert_not_called()
            self.assertEqual(a.cfg[SETTINGS_KEY],saved)
            a.prefs.assert_not_called()
            # The presentation category keeps shortcuts, but no redundant
            # presenter dialog is exposed or starts a global key listener.
            category=next(item for item in widgets if item.options.get('text')=='Präsentation')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            self.assertTrue(any(item.options.get('text')=='Tastenkürzel' for item in widgets))
            self.assertTrue(any(call.args[1]=='keyboard' and call.kwargs.get('size')==30 for call in icon.call_args_list))
            self.assertTrue(any(call.args[1]=='screen_layout' and call.kwargs.get('size')==30 for call in icon.call_args_list))
            card=next(item for item in widgets if item.options.get('text')=='Folienschaltung')
            open_switch=next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')
            open_switch(SimpleNamespace(widget=card))
            a.slide_switch_settings.assert_called_once_with(w)
            self.assertFalse(any(item.options.get('text')=='Presenter' for item in widgets))
            category=next(item for item in widgets if item.options.get('text')=='Lizenz & Info')
            choose=next(call.args[1] for call in category.bind.call_args_list if call.args[0]=='<Button-1>')
            choose(SimpleNamespace(widget=category))
            card=next(item for item in widgets if item.options.get('text')=='Entwicklermodus')
            open_dev=next(call.args[1] for call in card.bind.call_args_list if call.args[0]=='<Button-1>')
            open_dev(SimpleNamespace(widget=card))
            developer.assert_called_once_with(a,w)

            # Repainting an already open settings page retains the selected
            # category and reads the current palette rather than captured colors.
            count=len(widgets)
            a.ui_palette.update(palette('dark'))
            w._refresh_settings_palette()
            dark_card=next(item for item in widgets[count:] if item.options.get('text')=='Entwicklermodus')
            self.assertEqual(dark_card.options['bg'],a.ui_palette['well'])
            self.assertEqual(dark_card.options['fg'],a.ui_palette['ink'])
            self.assertEqual(category.configure.call_args.kwargs['bg'],a.ui_palette['active'])
            count=len(widgets)
            a.ui_palette.update(palette('light'))
            w._refresh_settings_palette()
            light_card=next(item for item in widgets[count:] if item.options.get('text')=='Entwicklermodus')
            self.assertEqual(light_card.options['bg'],a.ui_palette['well'])

            a.global_presenter.start.assert_not_called()

        widgets.clear()
        a.cfg['churchtools_url']='https://example.church.tools/api'
        a.churchtools_url='';a.churchtools_token=''
        a.version.get.return_value='Test'
        with patch.multiple('app.ttk',Frame=widget,Button=widget,Label=widget,Entry=widget,Combobox=widget,Separator=widget), \
             patch('app.tk.StringVar',side_effect=variable), \
             patch('app.installed_versions',return_value=['Test']), \
             patch('app.churchtools_default_version',return_value='Test'), \
             patch('churchtools_connection.load_connection',return_value=(BASE,'token')):
            App.churchtools_settings(a)
        labels=[item.options.get('text') for item in widgets]
        self.assertIn('Verbindung testen & speichern',labels)
        close=next(item for item in widgets if item.options.get('text')=='Schließen')
        close.pack.assert_called_once_with(side='bottom',anchor='e',pady=(12,0))
        self.assertLess(labels.index('Schließen'),labels.index('Verbindung testen & speichern'))
        self.assertFalse(any('Standardübersetzung' in label for label in labels if isinstance(label,str)))
        self.assertFalse(any('Kalender' in label for label in labels if isinstance(label,str)))
        self.assertEqual(a.cfg[SETTINGS_KEY],saved)
