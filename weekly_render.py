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
    """Return the same raster for editor, slide tiles and live projection."""
    c=page['colors']
    image=Image.new('RGBA',(px(WIDTH),px(HEIGHT)),c['background'])
    if logo is not None:
        # Source picture occupies almost the full page, with 35% opacity.
        watermark=logo.convert('RGBA').resize((px(874.25),px(491.36)),Image.Resampling.LANCZOS)
        watermark.putalpha(watermark.getchannel('A').point(lambda alpha:round(alpha*.35)))
        image.alpha_composite(watermark,dest=(px(71.71),px(-12.90)))
    draw=ImageDraw.Draw(image)
    def rect(coords,fill):
        draw.rectangle(tuple(px(v) for v in coords),fill=fill)
    def line(coords,fill=None,width=1):
        draw.line(tuple(px(v) for v in coords),fill=fill or c['foreground'],width=max(1,px(width)))
    def text(value,x,baseline,size,color,anchor='ms'):
        if value:draw.text((px(x),px(baseline)),value,font=font(size),fill=color,anchor=anchor)
    def fitted(value,size,width):
        while size>7 and measure(value,size)>width:size-=1
        return size
    # One merged title row, the day header, and the original open-bottom
    # grid. Only the first appointments row has a horizontal divider.
    rect((TABLE_LEFT,HEADER_TOP,TABLE_LEFT+COL_WIDTH,ROWS[-1]),c['sidebar'])
    for yy in (TITLE_TOP,HEADER_TOP,ROWS[0],ROWS[1]):
        line((TABLE_LEFT,yy,TABLE_RIGHT,yy),width=.85)
    for i in range(9):
        xx=TABLE_LEFT+i*COL_WIDTH
        line((xx,TITLE_TOP if i in (0,8) else HEADER_TOP,xx,ROWS[-1]),width=.85)
    title=weekly_heading(page)
    text(title,480,53.15,fitted(title,28,TABLE_RIGHT-TABLE_LEFT-15),c['foreground'])
    for i,day in enumerate(DAYS):
        center=TABLE_LEFT+(i+.5)*COL_WIDTH
        text(day,center,88.95,18,c['foreground'])
        entries=[entry for entry in page['entries'] if entry['day']==day]
        for slot,entry in weekly_slots(entries):
            for value,size,baseline in appointment_lines(entry,ROWS[slot],ROWS[slot+1],COL_WIDTH-14):
                text(value,center,baseline,size,c['highlight'])
    # Original pale, thinly outlined, rounded box and underlined label.
    draw.rounded_rectangle(tuple(px(v) for v in FOOTER),radius=px(23.5),
                           fill=c['accent'],outline=c['foreground'],width=px(1))
    heading=page['upcoming_heading']
    size=fitted(heading,18,FOOTER[2]-46-20)
    text(heading,46,433.76,size,c['foreground'],anchor='ls')
    if heading:line((46,435.66,46+measure(heading,size),435.66),width=1.5)
    # The reference's box is empty. Fill that same space for editable
    # upcoming appointments without changing the table or its proportions.
    for i,entry in enumerate(e for e in page['entries'] if e['day']==UPCOMING):
        detail=' · '.join(v for v in (entry['date'],entry['time'],entry['text']) if v)
        size=16
        lines=wrap(detail,size,415)
        while len(lines)>3 and size>7:
            size-=1;lines=wrap(detail,size,415)
        for j,value in enumerate(lines):
            text(value,46+i*440,459+j*size*1.25,size,c['highlight'],anchor='ls')
    if page.get('total',1)>1:
        text(f"{page['page']} / {page['total']}",911,520,11,c['foreground'],anchor='rs')
    return image.convert('RGB')
