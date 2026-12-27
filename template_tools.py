"""Portable, editable announcement templates, independent of PowerPoint."""
import base64
import copy
import datetime as dt
import io
import json
import re
from functools import lru_cache
from pathlib import Path
from weekly_template import WEEKLY_COLORS, LEGACY_WEEKLY_COLORS, next_service_week, weekly_dates, weekly_entry, weekly_sort, weekly_chunks, sample_weekly_entries, UPCOMING, weekly_font_sizes

TEMPLATE_NAMES={'birthday':'Geburtstage','prayer':'Gebetsanliegen','weekly':'Wochenplan'}
MONTHS=('Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember')
COLORS={'background':'#0D192B','sidebar':'#142B42','accent':'#D31B2F','highlight':'#F7BB49','foreground':'#F8FAFC'}
BIRTHDAY_COLORS=dict(COLORS,muted='#B5C2CF',separator='#33465A')
ASSETS=Path(__file__).resolve().parent/'assets'
MAX_IMAGE=600_000

def image_data(path,max_size=(800,600)):
    """Resize and embed user-selected artwork; no external file dependency."""
    from PIL import Image,ImageOps
    with Image.open(path) as source:
        im=ImageOps.exif_transpose(source).convert('RGBA')
        im.thumbnail(max_size,Image.Resampling.LANCZOS)
        while True:
            out=io.BytesIO();im.save(out,format='PNG',optimize=True)
            data=out.getvalue()
            if len(data)<=MAX_IMAGE:break
            im.thumbnail((max(1,int(im.width*.75)),max(1,int(im.height*.75))),Image.Resampling.LANCZOS)
    return base64.b64encode(data).decode('ascii')

@lru_cache(maxsize=12)
def artwork(data):
    from PIL import Image
    if not data:return None
    if not isinstance(data,str) or len(data)>MAX_IMAGE*4//3+8:raise ValueError('Vorlagenbild zu groß.')
    try:
        raw=base64.b64decode(data,validate=True)
        with Image.open(io.BytesIO(raw)) as im:
            if im.width>1920 or im.height>1080:raise ValueError('Vorlagenbild zu groß.')
            return im.convert('RGBA')
    except Exception as exc:raise ValueError('Vorlagenbild ungültig.') from exc

@lru_cache(maxsize=8)
def builtin_image(filename):
    path=ASSETS/filename
    return image_data(path,(1920,1080) if filename.endswith('-original.png') else (800,600)) if path.is_file() else ''

def default_template(kind, today=None, saved=None):
    if kind not in TEMPLATE_NAMES:raise ValueError('Unbekannte Vorlage.')
    today=today or dt.date.today()
    data=dict(type=kind,heading='Unsere Geburtstagskinder' if kind=='birthday' else 'Unsere Gebetsanliegen',
              subtitle='Gemeinsam im Gebet' if kind=='prayer' else '',
              intro='WIR GRATULIEREN HERZLICH' if kind=='birthday' else '',
              month=MONTHS[today.month-1],week=today.isocalendar().week,
              entries=[],single=False,verse='„Dies ist der Tag, den der HERR gemacht hat; lasst uns freuen und fröhlich an ihm sein.“' if kind=='birthday' else '',reference='Psalm 118,24' if kind=='birthday' else '',
              colors=dict(COLORS),logo=builtin_image('template-efk-logo.png'),
              illustration=builtin_image('template-birthday.png') if kind=='birthday' else '')
    if kind=='weekly':
        year,week=next_service_week(today)
        data.update(heading='Wochenübersicht',year=year,week=week,upcoming_heading='Bevorstehende Termine:',filter_rhythm=False,
                    entries=[e for e in sample_weekly_entries() if e['day']!=UPCOMING],
                    colors=dict(WEEKLY_COLORS),logo=builtin_image('template-weekly-logo-original.png'),illustration='')
    elif kind=='birthday':
        data.update(colors=dict(BIRTHDAY_COLORS),logo=builtin_image('template-birthday-logo-original.png'),
                    illustration=builtin_image('template-birthday-cake-original.png'))
    if isinstance(saved,dict):
        previous=copy.deepcopy(saved)
        previous.pop('type',None)
        data.update(previous)
        if kind=='birthday':data.update(month=MONTHS[today.month-1],week=today.isocalendar().week)
        elif kind=='weekly':
            year,week=next_service_week(today);data.update(year=year,week=week)
    return validate_template(data)

def template_entry(kind,date,text):
    text=str(text).strip()
    if not text or len(text)>(100 if kind=='birthday' else 240):
        raise ValueError('Bitte einen Namen (max. 100 Zeichen).' if kind=='birthday' else 'Bitte ein Gebetsanliegen (max. 240 Zeichen).')
    if kind=='birthday':
        m=re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.?',str(date).strip())
        if not m:raise ValueError('Geburtsdatum bitte als TT.MM. eingeben.')
        day,month=map(int,m.groups())
        try:dt.date(2000,month,day)
        except ValueError:raise ValueError('Ungültiges Geburtsdatum.') from None
        return {'date':f'{day:02d}.{month:02d}.','text':text}
    return {'text':text}

def validate_template(raw):
    """Normalize a detached copy; never change the selected row on edit."""
    if not isinstance(raw,dict) or raw.get('type') not in TEMPLATE_NAMES:raise ValueError('Unbekannte Vorlage.')
    d=copy.deepcopy(raw);kind=d['type']
    for key,limit in [('heading',100),('subtitle',100),('intro',120),('verse',300),('reference',100)]:
        value=str(d.get(key,'')).strip()
        if len(value)>limit:raise ValueError(f'Text ist zu lang (max. {limit} Zeichen).')
        d[key]=value
    if not d['heading']:raise ValueError('Bitte eine Überschrift eingeben.')
    if kind=='birthday':
        if d.get('month') not in MONTHS:raise ValueError('Bitte einen Monat wählen.')
        try:d['week']=int(d.get('week',0))
        except (ValueError,TypeError):raise ValueError('Bitte eine gültige Kalenderwoche eingeben.') from None
        if not 1<=d['week']<=53:raise ValueError('Kalenderwoche muss zwischen 1 und 53 liegen.')
    if kind=='weekly':
        weekly_dates(d.get('year'),d.get('week'))
        d['year']=int(d['year']);d['week']=int(d['week']);d['filter_rhythm']=bool(d.get('filter_rhythm'))
        d['font_sizes']=weekly_font_sizes(d.get('font_sizes'))
        d['upcoming_heading']=str(d.get('upcoming_heading','Bevorstehende Termine:')).strip()
        if len(d['upcoming_heading'])>100:raise ValueError('Überschrift der bevorstehenden Termine ist zu lang.')
    entries=d.get('entries',[])
    if not isinstance(entries,list) or len(entries)>500:raise ValueError('Maximal 500 Einträge je Vorlage.')
    if kind=='weekly':
        d['entries']=sorted((weekly_entry(x.get('day'),x.get('time',''),x.get('text',''),x.get('date',''),x.get('rhythm','all'),x.get('render_style')) for x in entries),key=weekly_sort)
    else:d['entries']=[template_entry(kind,x.get('date',''),x.get('text','')) for x in entries]
    if kind=='birthday':
        d['entries'].sort(key=lambda e:(int(e['date'][3:5]),int(e['date'][:2]),e['text'].casefold()))
    d['single']=bool(d.get('single'))
    raw_colors=d.get('colors',{})
    if not isinstance(raw_colors,dict):raise ValueError('Ungültige Farben.')
    if kind=='weekly':
        if d.get('weekly_design_version')!=2:
            # Migrate only old built-in colours; preserve individual choices.
            raw_colors={k:WEEKLY_COLORS.get(k,v) if v==LEGACY_WEEKLY_COLORS.get(k) else v for k,v in raw_colors.items()}
            # Replace the earlier resized default watermark with its original
            # PowerPoint image. Other user-selected logos remain untouched.
            if d.get('logo'):
                saved_logo=artwork(d['logo'])
                old_logo=artwork(builtin_image('template-weekly-logo.png'))
                if old_logo is not None and saved_logo.size==old_logo.size and saved_logo.tobytes()==old_logo.tobytes():
                    d['logo']=builtin_image('template-weekly-logo-original.png')
        d['weekly_design_version']=2
    if kind=='birthday':
        if d.get('birthday_design_version')!=2:
            # Only replace the previous built-in (resized, uncropped) images.
            # Preserve custom artwork, including deliberately removed images.
            for key,old_name,new_name in (
                ('logo','template-efk-logo.png','template-birthday-logo-original.png'),
                ('illustration','template-birthday.png','template-birthday-cake-original.png')):
                if d.get(key):
                    saved_image=artwork(d[key]);old_image=artwork(builtin_image(old_name))
                    if old_image is not None and saved_image.size==old_image.size and saved_image.tobytes()==old_image.tobytes():
                        d[key]=builtin_image(new_name)
        d['birthday_design_version']=2
    defaults=WEEKLY_COLORS if kind=='weekly' else BIRTHDAY_COLORS if kind=='birthday' else COLORS
    d['colors']={k:raw_colors.get(k,v) for k,v in defaults.items()}
    for value in d['colors'].values():
        if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):raise ValueError('Ungültige Farbe.')
    for key in ('logo','illustration'):
        d[key]=d.get(key,'')
        if not isinstance(d[key],str):raise ValueError('Vorlagenbild ungültig.')
        artwork(d[key])
    return d

def template_row(data,original=None):
    d=validate_template(data)
    row=copy.deepcopy(original or {})
    row.update(kind='template',template=d)
    row.setdefault('title',TEMPLATE_NAMES[d['type']])
    return row

def template_pages(row):
    d=validate_template(row['template'])
    if d['type']=='weekly':
        chunks=weekly_chunks(d)
        return [dict(d,entries=chunk,page=i+1,total=len(chunks)) for i,chunk in enumerate(chunks)]
    n=1 if d['single'] and d['type']=='prayer' else 5 if d['type']=='birthday' else 3
    entries=d['entries']
    chunks=[entries[i:i+n] for i in range(0,len(entries),n)] or [[]]
    return [dict(d,entries=chunk,page=i+1,total=len(chunks)) for i,chunk in enumerate(chunks)]

def template_slides(row):
    return [(f"Folie {page['page']}",' · '.join(e.get('date','')+' '+e['text'] if e.get('date') else e['text'] for e in page['entries']) or page['heading'])
            for page in template_pages(row)]

@lru_cache(maxsize=8)
def weekly_image(encoded_page):
    from weekly_render import render_weekly
    page=json.loads(encoded_page)
    return render_weekly(page,artwork(page.get('logo','')))

@lru_cache(maxsize=8)
def birthday_image(encoded_page):
    from birthday_render import render_birthday
    page=json.loads(encoded_page)
    return render_birthday(page,artwork(page.get('logo','')),artwork(page.get('illustration','')))

def draw_template(canvas,page,rect,tags=()):
    """One canonical 960×540 layout used by editor, tiles and live surfaces."""
    from tkinter import font as tkfont
    from PIL import ImageTk, Image
    from slide_layout import wrap_lines
    x,y,w,h=rect
    if w<2 or h<2:return []
    if page['type'] in ('weekly','birthday'):
        renderer=weekly_image if page['type']=='weekly' else birthday_image
        im=renderer(json.dumps(page,sort_keys=True,ensure_ascii=False))
        im=im.resize((max(1,round(w)),max(1,round(h))),Image.Resampling.LANCZOS)
        photo=ImageTk.PhotoImage(im,master=canvas)
        canvas.create_image(x+w/2,y+h/2,image=photo,tags=tags)
        return [photo]
    s=w/960
    c=page['colors'];refs=[]
    def box(a,b,d,e,color):
        canvas.create_rectangle(x+a*s,y+b*s,x+d*s,y+e*s,fill=color,outline='',tags=tags)
    def text(value,a,b,width,height,size,color,bold=False,center=False):
        if not value:return
        f=tkfont.Font(root=canvas,family='Arial',size=-size,weight='bold' if bold else 'normal')
        for px in range(size,6,-1):
            f.configure(size=-px);lines=wrap_lines(str(value),f,width-6);lineheight=f.metrics('linespace')
            if lineheight*len(lines)<=height and all(f.measure(line)<=width for line in lines):break
        scaled=tkfont.Font(root=canvas,family='Arial',size=-max(1,round(px*s)),weight='bold' if bold else 'normal')
        refs.append(scaled)
        # Explicit canonical line breaks prevent thumbnail-specific reflow.
        for i,line in enumerate(lines):
            canvas.create_text(x+(a+width/2 if center else a)*s,y+(b+i*lineheight)*s,
                text=line,anchor='n' if center else 'nw',font=scaled,fill=color,tags=tags)
    def picture(key,a,b,width,height,opacity=1):
        source=artwork(page.get(key,''))
        if source is None:return
        im=source.copy();im.thumbnail((max(1,round(width*s)),max(1,round(height*s))),Image.Resampling.LANCZOS)
        if opacity<1:im.putalpha(im.getchannel('A').point(lambda alpha:round(alpha*opacity)))
        photo=ImageTk.PhotoImage(im,master=canvas);refs.append(photo)
        canvas.create_image(x+(a+width/2)*s,y+(b+height/2)*s,image=photo,tags=tags)
    box(0,0,960,540,c['background']);box(644,0,960,540,c['sidebar']);box(49,68,56,488,c['accent'])
    text(page['heading'],75,62,545,54,38,c['foreground'],True)
    text(page['subtitle'],78,117,538,35,25,c['highlight'],True)
    text(page['intro'],78,162,538,34,19,c['foreground'],True)
    entries=page['entries']
    single=page['single'];step=92
    for i,entry in enumerate(entries):
        yy=211+i*step
        if not single:box(79,yy+12,86,yy+19,c['accent'])
        text(entry['text'],78 if single else 101,yy,534 if single else 510,236 if single else 81,
             36 if single else 27,c['foreground'],True)
    if not entries:text('Noch keine Einträge',78,240,535,75,27,c['foreground'])
    picture('illustration',690,60,220,207)
    if page['verse'] or page['reference']:
        text(page['verse'],679,286,246,116,22,c['foreground'],center=True)
        text(page['reference'],679,405,246,32,17,c['highlight'],True,True)
    picture('logo',685,448 if page['illustration'] or page['verse'] or page['reference'] else 232,234,75)
    if page['total']>1:text(f"{page['page']} / {page['total']}",78,501,200,25,15,c['highlight'])
    return refs
