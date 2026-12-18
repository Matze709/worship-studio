"""Calendar helpers for the editable Sunday-to-Sunday weekly overview."""
import datetime as dt
import re

DAYS=('Heute','Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag')
UPCOMING='Bevorstehend'
LEGACY_WEEKLY_COLORS={'background':'#FFFFFF','sidebar':'#F6E2D6','accent':'#C58B5B','highlight':'#2F5597','foreground':'#202020'}
WEEKLY_COLORS={'background':'#FFFFFF','sidebar':'#F8CBAD','accent':'#F3E7DE','highlight':'#2F5597','foreground':'#000000'}
RHYTHMS={'all':'Keine Einschränkung','even':'Gerade KW','odd':'Ungerade KW'}

def next_service_week(today):
    """The opening Sunday precedes the displayed ISO week."""
    sunday=today+dt.timedelta(days=(6-today.weekday())%7)
    week=(sunday+dt.timedelta(days=1)).isocalendar()
    return week.year,week.week

def weekly_dates(year,week):
    try:
        # Keep the entire Sunday-to-Sunday range representable.
        monday=dt.date.fromisocalendar(int(year),int(week),1)
        return dict(zip(DAYS,(monday+dt.timedelta(days=i) for i in range(-1,7))))
    except (ValueError,TypeError,OverflowError):
        raise ValueError('Bitte ein gültiges Jahr und eine vorhandene ISO-Kalenderwoche eingeben.') from None

def weekly_range(year,week):
    dates=weekly_dates(year,week)
    start,end=dates[DAYS[0]],dates[DAYS[-1]]
    first=start.strftime('%d.%m.%Y' if start.year!=end.year else '%d.%m.')
    return f'KW {int(week):02d} · {first} – {end.strftime("%d.%m.%Y")}'

def weekly_heading(data):
    """Single merged title cell, with the original PowerPoint punctuation."""
    return data['heading']+' '+weekly_range(data['year'],data['week']).replace(' · ',', ',1)

def weekly_entry(day,time,text,date='',rhythm='all',render_style=None):
    if day not in (*DAYS,UPCOMING):raise ValueError('Bitte einen Wochentag oder „Bevorstehend“ auswählen.')
    text=str(text).strip()
    if not text or len(text)>100 or '\n' in text or '\r' in text:raise ValueError('Bitte einen einzeiligen Termin (max. 100 Zeichen) eingeben.')
    time=str(time).strip()
    if time:
        m=re.fullmatch(r'(\d{1,2}):(\d{2})',time)
        if not m or int(m[1])>23 or int(m[2])>59:raise ValueError('Bitte eine gültige Uhrzeit (HH:MM) eingeben.')
        time=f'{int(m[1]):02d}:{int(m[2]):02d}'
    date=str(date).strip()
    if day==UPCOMING and date:
        try:date=dt.datetime.strptime(date,'%d.%m.%Y').strftime('%d.%m.%Y')
        except ValueError:raise ValueError('Datum bitte als TT.MM.JJJJ eingeben.') from None
    elif day!=UPCOMING:date=''
    if rhythm not in RHYTHMS:raise ValueError('Bitte einen gültigen Rhythmus wählen.')
    result={'day':day,'time':time,'text':text,'date':date,'rhythm':rhythm if day!=UPCOMING else 'all'}
    # A few cells in the historical PowerPoint use deliberately different
    # font sizes or a single-digit hour. Preserve these source details.
    if day!=UPCOMING and isinstance(render_style,dict):
        style={k:render_style[k] for k,allowed in (('text_size',(12,14,16)),('rhythm_size',(8,10)))
               if render_style.get(k) in allowed}
        if render_style.get('short_hour'):style['short_hour']=True
        if style:result['render_style']=style
    return result

def weekly_sort(entry):
    day=entry['day']
    if day==UPCOMING:
        date=dt.datetime.strptime(entry['date'],'%d.%m.%Y').date() if entry['date'] else dt.date.max
        return (8,date,entry['time'] or '99:99',entry['text'].casefold())
    return (DAYS.index(day),dt.date.min,entry['time'] or '99:99',entry['text'].casefold())

def visible_weekly_entries(data):
    dates=weekly_dates(data['year'],data['week'])
    def shown(e):
        if not data.get('filter_rhythm') or e['rhythm']=='all' or e['day']==UPCOMING:return True
        even=dates[e['day']].isocalendar().week%2==0
        return even==(e['rhythm']=='even')
    return sorted((e for e in data['entries'] if shown(e)),key=weekly_sort)

def weekly_chunks(data):
    """Keep the original eight columns on all pages; paginate each day separately."""
    visible=visible_weekly_entries(data)
    days={day:[e for e in visible if e['day']==day] for day in (*DAYS,UPCOMING)}
    n=max(1,max((len(days[day])+2)//3 for day in DAYS),(len(days[UPCOMING])+1)//2)
    return [[e for day in DAYS for e in days[day][i*3:i*3+3]]+days[UPCOMING][i*2:i*2+2] for i in range(n)]

def weekly_slots(entries):
    """Assign each day's three entries to the original morning/middle/evening rows.

    The next free row is used if several appointments share the same time
    band. Reserve space for later appointments so none is overwritten.
    """
    entries=sorted(entries,key=weekly_sort)
    if len(entries)>3:raise ValueError('Maximal drei Termine pro Tag und Folie.')
    result=[];previous=-1
    for i,entry in enumerate(entries):
        time=entry['time']
        preferred=0 if not time or time<'12:00' else 1 if time<'18:30' else 2
        slot=max(previous+1,min(preferred,3-len(entries)+i))
        result.append((slot,entry));previous=slot
    return result

def sample_weekly_entries():
    """Historical sample from the supplied 2025 schedule; never auto-insert."""
    styles={('Montag','20:00'):{'rhythm_size':8},
            ('Donnerstag','08:30'):{'short_hour':True},
            ('Samstag','09:00'):{'short_hour':True,'text_size':12},
            ('Samstag','10:00'):{'text_size':16}}
    return [weekly_entry(day,time,title,rhythm=repeat,render_style=styles.get((day,time))) for day,time,title,repeat in (
        ('Heute','10:00','Gottesdienst','all'),
        ('Montag','20:00','Jüngerer Frauenkreis','odd'),
        ('Dienstag','09:00','Frühgebet','all'),
        ('Dienstag','17:30','Älterer Frauenkreis','odd'),
        ('Mittwoch','19:00','Bibel- und Gebetsstunde','all'),
        ('Donnerstag','08:30','Seniorenkreis','even'),
        ('Donnerstag','18:00','Glaubenskurs Deutsch','even'),
        ('Donnerstag','18:30','Chor','even'),
        ('Freitag','18:00','Scout-Gruppen','all'),
        ('Freitag','19:00','Teeny und Jugendkreis','all'),
        ('Samstag','09:00','Männerfrühstück','all'),
        ('Samstag','10:00','Kindermusical Probe','all'),
        ('Sonntag','10:00','Gottesdienst','all'),
    )]
