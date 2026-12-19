"""Reproduce the supplied EFK PowerPoint weekly table on a 960×540 slide.

The positions and colours are measured from the reference slide. Rendering
at twice that size with the bundled metric-compatible Carlito Bold font
keeps wrapping and alignment identical on macOS and Windows.
"""
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from weekly_template import DAYS,UPCOMING,weekly_heading,weekly_slots

SCALE=2
WIDTH,HEIGHT=960,540
TABLE_LEFT=28.09
TABLE_RIGHT=931.78
COL_WIDTH=(TABLE_RIGHT-TABLE_LEFT)/8
TITLE_TOP=21.54
HEADER_TOP=67.35
ROWS=(99.69,166.96,251.04,366.97)
FOOTER=(24.07,397.62,927.95,529.06)
FONT=Path(__file__).resolve().parent/'assets'/'template-weekly-font.ttf'

def px(value):
    return round(value*SCALE)

@lru_cache(maxsize=64)
def font(size):
    return ImageFont.truetype(str(FONT),px(size))

def measure(value,size):
    return font(size).getlength(value)/SCALE

def wrap(value,size,width):
    """Canonical width calculation, also handles a single very long word."""
    lines=[];line=''
    for word in value.split():
        candidate=(line+' '+word).strip()
        if measure(candidate,size)<=width:
            line=candidate;continue
        if line:lines.append(line);line=''
        for ch in word:
            if line and measure(line+ch,size)>width:
                lines.append(line);line=''
            line+=ch
    if line:lines.append(line)
    return lines

def appointment_lines(entry,top,bottom,width):
    """Return text, size, baseline triples; shrink only when content needs it."""
    style=entry.get('render_style',{})
    time=entry['time']
    if style.get('short_hour') and time:time=f'{int(time[:2])}{time[2:]}'
    rhythm=entry['rhythm']
    time_size=16
    detail=style.get('text_size',14)
    rhythm_size=style.get('rhythm_size',10)
    for reduction in range(12):
        sizes=(max(5,time_size-max(0,reduction-3)),max(5,detail-reduction),max(5,rhythm_size-max(0,reduction-3)))
        ts,ds,rs=sizes
        spans=([(time,ts)] if time else [])+[(line,ds) for line in wrap(entry['text'],ds,width)]
        if rhythm!='all':
            spans.extend([('(14 Tägig',rs),('gerade KW)' if rhythm=='even' else 'ungerade KW)',rs)])
        if not spans:return []
        prior=spans[0][1];baseline=top+4.4+prior*.95;result=[]
        for i,(line,size) in enumerate(spans):
            if i:baseline+=prior*.23+size*.96
            result.append((line,size,baseline));prior=size
        if baseline+prior*.25<=bottom-2 and all(measure(line,size)<=width for line,size,_ in result):
            return result
    return result

def render_weekly(page,logo=None):
    """Two-column KW50 layout measured from the PowerPoint master."""
    from weekly_template import weekly_dates
    c=page['colors']
    image=Image.new('RGBA',(px(WIDTH),px(HEIGHT)),c['background'])
    draw=ImageDraw.Draw(image)
    def text(value,x,y,size,color,anchor='lt'):
        if value:draw.text((px(x),px(y)),value,font=font(size),fill=color,anchor=anchor)
    def card(x,y,w,h,fill,outline):
        draw.rounded_rectangle(tuple(px(v) for v in (x,y,x+w,y+h)),radius=px(15),fill=fill,outline=outline,width=px(1))
    def fit(value,size,width):
        while size>6 and measure(value,size)>width:size-=1
        return size
    dates=weekly_dates(page['year'],page['week'])
    title=page['heading']+f" KW {page['week']:02d}"
    date=dates[DAYS[0]].strftime('%d.%m.%Y')+' – '+dates[DAYS[-1]].strftime('%d.%m.%Y')
    text(title,713,23,fit(title,32,410),c['foreground'],'mt')
    text(date,713,62,fit(date,28,410),c['foreground'],'mt')
    for i,day in enumerate(DAYS[1:]):
        x=34 if i<5 else 501
        y=(14,119,224,328,433)[i] if i<5 else (119,224)[i-5]
        card(x,y,425,91,c['sidebar'],'#FFFFFF')
        text(day,x+212.5,y+9,18,c['highlight'],'mt')
        entries=[e for e in page['entries'] if e['day']==day]
        if day=='Sonntag':
            entries += [e for e in page['entries'] if e['day']=='Heute']
        step=min(17,57/max(1,len(entries)))
        for j,e in enumerate(entries):
            value=' '.join(v for v in (e['time'],e['text']) if v)
            rhythm={'even':'gerade KW 14 tägig','odd':'ungerade KW 14 tägig'}.get(e['rhythm'],'')
            size=fit(value,11,270 if rhythm else 397)
            text(value,x+12,y+36+j*step,size,c['highlight'])
            text(rhythm,x+413,y+36+j*step,fit(rhythm,11,125),c['highlight'],'rt')
    card(501,328,425,196,c['accent'],'#C8C8C8')
    text(page['upcoming_heading'].rstrip(':'),519,340,20,c['highlight'])
    for j,e in enumerate(e for e in page['entries'] if e['day']==UPCOMING):
        y=379+j*17
        text(e['date'],519,y,11,c['highlight'])
        text(e['time'],602,y,11,c['highlight'])
        text(e['text'],652,y,fit(e['text'],11,260),c['highlight'])
    if logo is not None:
        mark=logo.convert('RGBA').copy()
        mark.thumbnail((px(155),px(70)),Image.Resampling.LANCZOS)
        image.alpha_composite(mark,(px(751),px(444)))
    if page.get('total',1)>1:text(f"{page['page']} / {page['total']}",918,530,10,c['highlight'],'rt')
    return image.convert('RGB')
