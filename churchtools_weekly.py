"""Read-only ChurchTools calendar import for the existing weekly template."""
import datetime as dt
from auto_scrollbar import auto_hide_scrollbar, can_scroll
from font_size_controls import wheel_step
from weekly_template import DAYS, weekly_dates, weekly_entry, weekly_sort, next_service_week

DEFAULT_CALENDARS=(
    ('Bibel- und Gebetstunde','Bibel- und Gebetsstunde'),
    ('Scout / Pre-Teen',),
    ('Gottesdienst',),
    ('Jugend',),
    ('Sonstige Veranstaltung',),
    ('Chor',),
    ('Frauskreis','Frauenkreis'),
)
SETTINGS_KEY='churchtools_weekly_calendars'

def normalized(name):
    return ' '.join(str(name or '').split()).casefold()

def birthday_name(name):
    key=normalized(name)
    return 'geburtstag' in key or 'birthday' in key

def identifier(value):
    # The API accepts numeric calendar identifiers only.
    if isinstance(value,bool):return None
    raw=str(value)
    return raw if raw.isascii() and raw.isdecimal() and int(raw)>0 else None

def calendar_catalog(raw):
    if not isinstance(raw,list):raise ValueError('Ungültige ChurchTools-Kalenderliste.')
    result={}
    for item in raw:
        if not isinstance(item,dict):continue
        key=identifier(item.get('id'))
        name=str(item.get('nameTranslated') or item.get('name') or '').strip()
        names=(name,item.get('name'))
        if not key or not name or any(birthday_name(n) for n in names):continue
        # Personal calendars are not part of the weekly plan.
        if flagged(item.get('isPersonal')) or normalized(item.get('type')) in ('personal','birthday'):continue
        if normalized(name) in ('meine dienste','meine abwesenheiten','abwesenheiten aus meinen gruppen'):continue
        result[key]=name
    return result

def calendar_selection(catalog,settings,base):
    saved=settings if isinstance(settings,dict) and settings.get('base')==base else None
    if saved is not None and isinstance(saved.get('ids'),list):
        requested=list(dict.fromkeys(k for n in saved['ids'] if (k:=identifier(n))))
        missing=[k for k in requested if k not in catalog]
        return [k for k in requested if k in catalog], (['Einige gespeicherte Kalender sind nicht mehr sichtbar. Bitte die Auswahl prüfen.'] if missing else [])
    chosen=[];warnings=[]
    for aliases in DEFAULT_CALENDARS:
        matches=[]
        for name in aliases:
            matches=[k for k,v in catalog.items() if normalized(v)==normalized(name)]
            if matches:break
        if len(matches)==1:
            if matches[0] not in chosen:chosen.append(matches[0])
        else:warnings.append('Kalender nicht eindeutig verfügbar: '+aliases[0])
    return chosen,warnings

def event_local_date(raw):
    return local_datetime(raw).date()

def local_datetime(raw,timezone=None):
    value=dt.datetime.fromisoformat(str(raw).replace('Z','+00:00'))
    if value.tzinfo is not None:return value.astimezone(timezone)
    return value

def flagged(value):
    return value is True or (isinstance(value,(int,str)) and str(value).casefold() in ('1','true'))

def occurrence_entries(appointments,ids,year,week,timezone=None):
    dates=weekly_dates(year,week)
    by_date={date:day for day,date in dates.items()}
    allowed=set(ids);items=[];seen=set();invalid=0
    for occurrence in appointments:
        if not isinstance(occurrence,dict):
            invalid+=1;continue
        # Older API responses are {base, calculated}; some use an appointment wrapper.
        appointment=occurrence.get('appointment',occurrence)
        if not isinstance(appointment,dict):invalid+=1;continue
        base=appointment.get('base',appointment)
        calc=appointment.get('calculated',{})
        if not isinstance(base,dict) or not isinstance(calc,dict):invalid+=1;continue
        calendar=base.get('calendar')
        key=identifier(calendar.get('id') if isinstance(calendar,dict) else base.get('calendarId',calendar))
        if key is None:invalid+=1;continue
        if key not in allowed:continue  # fail closed even if the server ignores filters
        if isinstance(calendar,dict) and any(birthday_name(calendar.get(k)) for k in ('name','nameTranslated')):continue
        if any(flagged(obj.get(k)) for obj in (base,calc) for k in ('isCancelled','isCanceled','cancelled','canceled')):continue
        name=' '.join(str(calc.get('caption') or calc.get('title') or base.get('caption') or base.get('title') or '').split())
        if birthday_name(name):continue
        raw=calc.get('startDate') or (base.get('startDate') if not calc and str(base.get('repeatId') or '0')=='0' else None)
        try:
            if not name or not raw:raise ValueError()
            value=local_datetime(raw,timezone)
            day=by_date.get(value.date())
            if not day:continue
            all_day=flagged(calc.get('allDay',base.get('allDay',base.get('isAllDay')))) or len(str(raw))==10
            clock='' if all_day else value.strftime('%H:%M')
            # The existing editable template has a 100-character limit.
            if len(name)>100:name=name[:99].rstrip()+'…';invalid+=1
            identity=(day,clock,name.casefold())
            if identity in seen:continue
            seen.add(identity);items.append(weekly_entry(day,clock,name))
        except (ValueError,TypeError,OverflowError):invalid+=1
    if len(items)>500:raise ValueError('Mehr als 500 Kalendertermine für diese Woche.')
    return sorted(items,key=weekly_sort),([f'{invalid} Kalendereinträge waren unvollständig oder zu lang. Bitte Wochenplan prüfen.'] if invalid else [])

def fetch_weekly_entries(client,year,week,settings):
    dates=weekly_dates(year,week)
    catalog=calendar_catalog(client.calendars())
    ids,warnings=calendar_selection(catalog,settings,client.base)
    if not ids:raise ValueError('Keine ausgewählten Kalender verfügbar. Bitte ChurchTools-Kalenderauswahl prüfen.')
    # Query an extra day, then enforce the exact Sunday-to-Sunday range locally.
    appointments=client.calendar_appointments(ids,dates[DAYS[0]],dates[DAYS[-1]]+dt.timedelta(days=1))
    entries,issues=occurrence_entries(appointments,ids,year,week)
    return entries,warnings+issues

def imported_weekly_row(client,service_date,settings,saved=None):
    from template_tools import default_template,template_row
    year,week=next_service_week(service_date)
    entries,warnings=fetch_weekly_entries(client,year,week,settings)
    data=default_template('weekly',today=service_date,saved=saved)
    data['entries']=entries
    row=template_row(data)
    row['churchtools_attachment']=True
    return row,warnings

def connected_client(app):
    from churchtools_client import ChurchTools
    from churchtools_connection import load_connection
    address=getattr(app,'churchtools_url','')
    token=getattr(app,'churchtools_token','')
    if not address or not token:
        address,token=load_connection(app.data_home,app.cfg.get('churchtools_url',''))
    if not address or not token:raise ValueError('Bitte zuerst unter Einstellungen → Verbindungen → ChurchTools verbinden.')
    return ChurchTools(address,token)

def calendar_settings_dialog(app,parent):
    """Show the available non-personal calendars with the saved/default selection."""
    import queue,threading,tkinter as tk
    from tkinter import ttk
    w=app.dialog_window('Wochenplan – ChurchTools-Kalender',
        'Nur angekreuzte Kalender werden übernommen. Geburtstage sind ausgeschlossen.',(620,590),parent=parent)
    body=ttk.Frame(w,padding=14);body.pack(fill='both',expand=True)
    status=tk.StringVar(master=w,value='Kalender werden geladen …')
    ttk.Label(body,textvariable=status,wraplength=550,style='DialogMuted.TLabel').pack(fill='x',pady=(0,8))
    footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(8,0))
    holder=ttk.Frame(body);holder.pack(fill='both',expand=True)
    canvas=tk.Canvas(holder,bg=app.ui_palette['panel'],highlightthickness=0)
    bar=ttk.Scrollbar(holder,command=canvas.yview)
    canvas.pack(side='left',fill='both',expand=True);auto_hide_scrollbar(canvas,bar)
    panel=ttk.Frame(canvas);window=canvas.create_window(0,0,anchor='nw',window=panel)
    panel.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
    def wheel(e):
        step=wheel_step(e)
        if step and can_scroll(canvas):canvas.yview_scroll(step*2,'units')
        return 'break'
    for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):w.bind(sequence,wheel)
    choices={};client=None
    def save():
        ids=[key for key,var in choices.items() if var.get()]
        if not ids:status.set('Bitte mindestens einen Kalender auswählen.');return
        old=dict(app.cfg)
        app.cfg[SETTINGS_KEY]={'base':client.base,'ids':ids}
        try:app.prefs()
        except Exception as exc:
            app.cfg.clear();app.cfg.update(old)
            status.set('Auswahl konnte nicht gespeichert werden: '+str(exc));return
        app.status.set('ChurchTools-Kalenderauswahl gespeichert');w.destroy()
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    save_button=ttk.Button(footer,text='Speichern',command=save,style='Accent.TButton',state='disabled')
    save_button.pack(side='right')
    try:client=connected_client(app)
    except Exception as exc:status.set(str(exc));return
    q=queue.Queue()
    def worker():
        try:q.put((True,calendar_catalog(client.calendars())))
        except Exception as exc:q.put((False,str(exc)))
    def poll():
        if not w.winfo_exists():return
        try:ok,value=q.get_nowait()
        except queue.Empty:w.after(100,poll);return
        if not ok:status.set('Kalender konnten nicht geladen werden: '+value);return
        ids,warnings=calendar_selection(value,app.cfg.get(SETTINGS_KEY),client.base)
        status.set(f'{len(value)} Kalender verfügbar. '+(' '.join(warnings) if warnings else 'Auswahl anpassen und speichern.'))
        for key,name in value.items():
            var=tk.BooleanVar(master=w,value=key in ids);choices[key]=var
            ttk.Checkbutton(panel,text=name,variable=var).pack(anchor='w',fill='x',pady=3,padx=6)
        if choices:save_button.configure(state='normal')
    threading.Thread(target=worker,daemon=True,name='worship-ct-calendars').start();w.after(100,poll)
