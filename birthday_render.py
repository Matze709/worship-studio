"""Editable EFK birthday slide, reconstructed from the supplied source.

The original PowerPoint uses Aptos/Aptos Display. The bundled Carlito
faces give a consistent, visually close layout on all supported systems.
Reference slide dimensions, image crops, colours and text baselines are
independent of the size of the editor or projection window.
"""
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter,ImageFont,ImageOps

SCALE=2
SIZE=(960*SCALE,540*SCALE)
ASSETS=Path(__file__).resolve().parent/'assets'
ROW_STEP=56.16
DATE_BOX=(77.76,214.56,158.40,247.68)
NAME_X=185.64
NAME_RIGHT=599.76
NAME_BASELINE=236.32
DIVIDER=(77.76,257.76,614.16,258.62)
CAKE_RECT=(712.48,62.02,179.4,185.66)
LOGO_RECT=(707.04,427.10,198.0,90.62)

def px(value):
    return round(value*SCALE)

@lru_cache(maxsize=64)
def font(size,italic=False):
    name='template-birthday-italic.ttf' if italic else 'template-weekly-font.ttf'
    return ImageFont.truetype(str(ASSETS/name),max(1,px(size)))

def measure(value,size,italic=False):
    return font(size,italic).getlength(value)/SCALE

def wrap(value,size,width,italic=False):
    lines=[];line=''
    for word in value.split():
        candidate=(line+' '+word).strip()
        if measure(candidate,size,italic)<=width:
            line=candidate;continue
        if line:lines.append(line);line=''
        for ch in word:
            if line and measure(line+ch,size,italic)>width:lines.append(line);line=''
            line+=ch
    if line:lines.append(line)
    return lines

def fitted_size(value,size,width,italic=False):
    while size>2 and measure(value,size,italic)>width:size-=1
    return size

def name_layout(value,baseline):
    width=NAME_RIGHT-NAME_X
    for size in range(20,5,-1):
        lines=wrap(value,size,width)
        if len(lines)<=2:
            step=size*1.1
            return size,[(line,baseline+(i-(len(lines)-1)/2)*step) for i,line in enumerate(lines)]
    return fitted_size(value,20,width),[(value,baseline)]

def verse_layout(value,reference):
    """Keep long custom verses inside the original right-hand text area."""
    for size in range(20,5,-1):
        lines=wrap(value,size,228.96/1.04,True)
        first=283.53+size
        last=first+(len(lines)-1)*size*1.2 if lines else 375.56
        ref=last+24 if reference else last
        if ref<=402 and all(measure(line,size,True)*1.04<=228.96 for line in lines):
            return size,[(line,first+i*size*1.2) for i,line in enumerate(lines)],ref
    return size,[(line,first+i*size*1.2) for i,line in enumerate(lines)],ref

def render_birthday(page,logo=None,illustration=None):
    c=page['colors']
    im=Image.new('RGBA',SIZE,c['background'])
    # Source shapes use the Office theme's slight black drop shadow.
    shapes=[((644.40,0,960,540),c['sidebar'],0),
            ((48.96,68.40,56.16,490.47),c['accent'],0)]
    for i,entry in enumerate(page['entries']):
        dy=i*ROW_STEP
        shapes.append(((DATE_BOX[0],DATE_BOX[1]+dy,DATE_BOX[2],DATE_BOX[3]+dy),c['accent'],5.52))
        shapes.append(((DIVIDER[0],DIVIDER[1]+dy,DIVIDER[2],DIVIDER[3]+dy),c['separator'],0))
    shadow=Image.new('L',SIZE,0);mask=ImageDraw.Draw(shadow)
    def shape(draw,coords,fill,radius=0,offset=0):
        box=tuple(px(v+(offset if i%2 else 0)) for i,v in enumerate(coords))
        if radius:draw.rounded_rectangle(box,radius=px(radius),fill=fill)
        else:draw.rectangle(box,fill=fill)
    for coords,_,radius in shapes:shape(mask,coords,89,radius,1.81)
    shadow=shadow.filter(ImageFilter.GaussianBlur(px(1.55)))
    shadow_layer=Image.new('RGBA',SIZE,(0,0,0,0));shadow_layer.putalpha(shadow)
    im.alpha_composite(shadow_layer)
    draw=ImageDraw.Draw(im)
    for coords,color,radius in shapes:shape(draw,coords,color,radius)
    def text(value,x,baseline,size,color,anchor='ls',italic=False,x_scale=1):
        if not value:return
        f=font(size,italic)
        if x_scale==1:
            draw.text((px(x),px(baseline)),value,font=f,fill=color,anchor=anchor)
            return
        # Aptos body text is a little wider than Carlito. Match the reference
        # thumbnail's horizontal proportions while maintaining its point size.
        l,t,r,b=f.getbbox(value,anchor=anchor)
        if r<=l or b<=t:return
        glyph=Image.new('L',(r-l,b-t),0)
        ImageDraw.Draw(glyph).text((-l,-t),value,font=f,fill=255,anchor=anchor)
        glyph=glyph.resize((max(1,round(glyph.width*x_scale)),glyph.height),Image.Resampling.LANCZOS)
        im.paste(color,(px(x)+round(l*x_scale),px(baseline)+t),glyph)
    def one_line(value,x,baseline,size,width,color,anchor='ls',x_scale=1):
        text(value,x,baseline,fitted_size(value,size,width/x_scale),color,anchor,x_scale=x_scale)
    def picture(source,rect):
        if source is None:return
        x,y,w,h=rect
        image=ImageOps.contain(source.convert('RGBA'),(px(w),px(h)),Image.Resampling.LANCZOS)
        im.alpha_composite(image,dest=(px(x+w/2)-image.width//2,px(y+h/2)-image.height//2))
    one_line(page['heading'],82.66,101.93,30,525,c['foreground'])
    one_line(f"Im {page['month']} · KW {page['week']}",84.81,132.95,18,504,c['highlight'],x_scale=1.07)
    one_line(page['intro'],84.81,185.36,20,504,c['muted'],x_scale=1.12)
    for i,entry in enumerate(page['entries']):
        dy=i*ROW_STEP
        text(entry['date'],118.08,237.06+dy,15,c['foreground'],anchor='ms')
        # A long individual name can wrap to two lines without moving the
        # adjacent date or the row's divider.
        size,name_lines=name_layout(entry['text'],NAME_BASELINE+dy)
        for value,baseline in name_lines:
            text(value,NAME_X,baseline,size,c['foreground'])
    if not page['entries']:
        text('Noch keine Einträge',NAME_X,NAME_BASELINE,20,c['muted'])
    picture(illustration,CAKE_RECT)
    size,lines,ref=verse_layout(page['verse'],page['reference'])
    for value,baseline in lines:
        text(value,802.08,baseline,size,c['foreground'],anchor='ms',italic=True,x_scale=1.04)
    one_line(page['reference'],802.08,ref,12,228.96,c['highlight'],'ms')
    picture(logo,LOGO_RECT)
    if page.get('total',1)>1:
        text(f"{page['page']} / {page['total']}",614.16,516,13,c['highlight'],anchor='rs')
    return im.convert('RGB')
