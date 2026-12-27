"""Reproduce the supplied EFK PowerPoint weekly table on a 960×540 slide.

The positions and colours are measured from the reference slide. Rendering
at twice that size with the bundled metric-compatible Carlito Bold font
keeps wrapping and alignment identical on macOS and Windows.
"""
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from weekly_template import DAYS,UPCOMING,weekly_heading,weekly_slots,weekly_font_sizes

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

def bounded_lines(value,size,width,height,multiline=True):
    """Fit actual glyph bounds into the assigned cell, not just its width."""
    if not value:return []
    for size in range(size,2,-1):
        lines=wrap(value,size,width) if multiline else [value]
        heights=[font(size).getbbox(line,anchor='lt')[3]/SCALE for line in lines]
        step=max(size*1.12,max(heights)+1)
        if all(measure(line,size)<=width-1 for line in lines) and (len(lines)-1)*step+heights[-1]<=height-1:
            return [(line,size,i*step) for i,line in enumerate(lines)]
    # Validated template lengths fit in all cells at the minimum size.
    return []

def render_weekly(page,logo=None):
    """Two-column weekly layout with a projection-safe margin on every edge."""
    from weekly_template import weekly_dates
    c=page['colors'];sizes=weekly_font_sizes(page.get('font_sizes'))
    image=Image.new('RGBA',(px(WIDTH),px(HEIGHT)),c['background'])
    draw=ImageDraw.Draw(image)
    def text(value,x,y,size,color,anchor='lt'):
        if value:draw.text((px(x),px(y)),value,font=font(size),fill=color,anchor=anchor)
    def block(value,x,y,width,height,size,color,align='left',multiline=True):
        pos=x+width/2 if align=='center' else x+width if align=='right' else x
        anchor={'left':'lt','center':'mt','right':'rt'}[align]
        for line,actual,offset in bounded_lines(value,size,width,height,multiline):
            text(line,pos,y+offset,actual,color,anchor)
    def card(x,y,w,h,fill,outline):
        draw.rounded_rectangle(tuple(px(v) for v in (x,y,x+w,y+h)),radius=px(15),fill=fill,outline=outline,width=px(1))
    dates=weekly_dates(page['year'],page['week'])
    title=page['heading']+f" KW {page['week']:02d}"
    date=dates[DAYS[0]].strftime('%d.%m.%Y')+' – '+dates[DAYS[-1]].strftime('%d.%m.%Y')
    block(title,501,24,425,42,sizes['title'],c['foreground'],'center',False)
    block(date,501,68,425,42,sizes['date'],c['foreground'],'center',False)
    for i,day in enumerate(DAYS[1:]):
        x=34 if i<5 else 501
        y=(24,124,224,324,424)[i] if i<5 else (124,224)[i-5]
        card(x,y,425,86,c['sidebar'],'#FFFFFF')
        block(day,x+12,y+6,401,25,sizes['day'],c['highlight'],'center',False)
        entries=[e for e in page['entries'] if e['day']==day]
        if day=='Sonntag':
            entries += [e for e in page['entries'] if e['day']=='Heute']
        # Reserve a separate bounded row for every appointment; use extra room
        # for longer texts rather than allowing them to overlap neighboring cards.
        step=49/max(1,len(entries))
        for j,e in enumerate(entries):
            value=' '.join(v for v in (e['time'],e['text']) if v)
            rhythm={'even':'gerade KW 14 tägig','odd':'ungerade KW 14 tägig'}.get(e['rhythm'],'')
            row_y=y+32+j*step
            block(value,x+12,row_y,268 if rhythm else 401,step-1,sizes['appointment'],c['highlight'])
            if rhythm:block(rhythm,x+286,row_y,127,step-1,sizes['rhythm'],c['highlight'],'right')
    card(501,324,425,186,c['accent'],'#C8C8C8')
    block(page['upcoming_heading'].rstrip(':'),519,336,390,31,sizes['upcoming'],c['highlight'],multiline=False)
    upcoming=[e for e in page['entries'] if e['day']==UPCOMING]
    # The logo has its own area below the appointments, even on a full page.
    step=min(40,(86 if logo is not None else 124)/max(1,len(upcoming)))
    for j,e in enumerate(upcoming):
        y=371+j*step
        block(e['date'],519,y,80,step-2,sizes['appointment'],c['highlight'],multiline=False)
        block(e['time'],603,y,48,step-2,sizes['appointment'],c['highlight'],multiline=False)
        block(e['text'],655,y,255,step-2,sizes['appointment'],c['highlight'])
    if logo is not None:
        mark=logo.convert('RGBA').copy()
        height=min(70,49+max(0,86-len(upcoming)*step))
        mark.thumbnail((px(155),px(height)),Image.Resampling.LANCZOS)
        image.alpha_composite(mark,(px(906)-mark.width,px(505)-mark.height))
    if page.get('total',1)>1:text(f"{page['page']} / {page['total']}",918,512,10,c['highlight'],'rt')
    return image.convert('RGB')
