"""Portable countdown appearance shared by previews, tiles and live outputs."""
from functools import lru_cache
from pathlib import Path
import math
import re

DEFAULT_COUNTDOWN_LAYOUT={
    'image':'','fit':'cover','dim':0,'x':50,'y':50,'size':92,
    'font':'','color':'','background':'','bold':False,'shadow':False,
}
NUMERIC_FIELDS={'x':(0,100),'y':(0,100),'size':(12,300),'dim':(0,100)}
FIT_LABELS={'cover':'Fläche füllen (Zuschneiden)','contain':'Ganzes Bild (Einpassen)','stretch':'Auf Folienformat strecken'}


def countdown_layout(raw=None):
    """Normalize saved data without mutating it; old timers retain their look."""
    raw=raw if isinstance(raw,dict) else {}
    layout=dict(DEFAULT_COUNTDOWN_LAYOUT)
    for key,(low,high) in NUMERIC_FIELDS.items():
        try:
            number=float(raw.get(key,layout[key]))
            if math.isfinite(number):layout[key]=round(max(low,min(high,number)))
        except (ValueError,TypeError,OverflowError):pass
    for key in ('color','background'):
        value=raw.get(key)
        if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value):layout[key]=value
    for key in ('image','font'):
        value=raw.get(key)
        if isinstance(value,str) and '\x00' not in value:layout[key]=value
    if isinstance(raw.get('fit'),str) and raw['fit'] in FIT_LABELS:layout['fit']=raw['fit']
    for key in ('bold','shadow'):layout[key]=raw.get(key) is True
    return layout


def validate_countdown_layout(raw):
    for key,(low,high) in NUMERIC_FIELDS.items():
        try:value=float(raw.get(key,DEFAULT_COUNTDOWN_LAYOUT[key]))
        except (ValueError,TypeError):raise ValueError('Bitte gültige Zahlen für Position, Größe und Abdunklung eingeben.') from None
        if not math.isfinite(value) or not low<=value<=high:
            raise ValueError(f'Bitte einen Wert zwischen {low} und {high} eingeben.')
    return countdown_layout(raw)


@lru_cache(maxsize=2)
def _load_image(path,mtime,size):
    from PIL import Image,ImageOps
    with Image.open(path) as source:
        image=ImageOps.exif_transpose(source).convert('RGBA')
        image.thumbnail((4096,4096),Image.Resampling.LANCZOS)
    return image


def countdown_image(layout):
    path=layout.get('image','')
    if not path:return None
    from PIL import Image
    try:
        p=Path(path);stat=p.stat()
        return _load_image(str(p.resolve()),stat.st_mtime_ns,stat.st_size)
    except (OSError,ValueError,Image.DecompressionBombError) as exc:raise ValueError('Countdown-Hintergrundbild fehlt oder ist nicht lesbar: '+Path(path).name) from exc


def render_background(image,size,layout,bg):
    """Fill the exact slide rectangle; preserve aspect unless stretch chosen."""
    from PIL import Image,ImageOps
    size=tuple(max(1,round(n)) for n in size)
    base=Image.new('RGBA',size,layout.get('background') or bg)
    if image is not None:
        source=image.convert('RGBA') if image.mode!='RGBA' else image
        if layout['fit']=='stretch':layer=source.resize(size,Image.Resampling.LANCZOS)
        elif layout['fit']=='contain':layer=ImageOps.contain(source,size,Image.Resampling.LANCZOS)
        else:layer=ImageOps.fit(source,size,Image.Resampling.LANCZOS)
        base.alpha_composite(layer,((size[0]-layer.width)//2,(size[1]-layer.height)//2))
        if layout['dim']:
            base=Image.blend(base,Image.new('RGBA',size,'black'),layout['dim']/100)
    return base.convert('RGB')


def draw_countdown_background(canvas,rect,layout,bg,image,tags=()):
    x,y,w,h=rect
    canvas.create_rectangle(x,y,x+w,y+h,fill=layout['background'] or bg,outline='',tags=tags)
    if image is None:return None
    from PIL import ImageTk
    photo=ImageTk.PhotoImage(render_background(image,(w,h),layout,bg),master=canvas)
    canvas.create_image(x+w/2,y+h/2,image=photo,tags=tags)
    return photo


def countdown_center(rect,layout,text_size):
    """Position relative to the 16:9 slide, keeping the complete time visible."""
    x,y,w,h=rect;tw,th=text_size
    margin=min(w,h)*.018
    half_w=min(w/2,tw/2+margin);half_h=min(h/2,th/2+margin)
    return (x+max(half_w,min(w-half_w,w*layout['x']/100)),
            y+max(half_h,min(h-half_h,h*layout['y']/100)))


def draw_countdown_text(canvas,body,rect,layout,fg,family,tags=()):
    from tkinter import font as tkfont
    x,y,w,h=rect
    scale=min(w/960,h/540)
    if not body or scale<=0:return None
    px=max(1,round(layout['size']*scale))
    font=tkfont.Font(root=canvas,family=layout['font'] or family,size=-px,weight='bold' if layout['bold'] else 'normal')
    margin=min(w,h)*.036
    while px>1 and (font.measure(body)>w-margin or font.metrics('linespace')>h-margin):
        px-=1;font.configure(size=-px)
    cx,cy=countdown_center(rect,layout,(font.measure(body),font.metrics('linespace')))
    color=layout['color'] or fg
    if layout['shadow']:
        offset=max(1,round(scale*3))
        canvas.create_text(cx+offset,cy+offset,text=body,font=font,fill='#000000',tags=tags)
    canvas.create_text(cx,cy,text=body,font=font,fill=color,tags=tags)
    return font
