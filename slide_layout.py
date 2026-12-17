"""Resolution-independent 16:9 slide layout shared by thumbnails and output."""
import re
import tkinter.font as tkfont
from rich_notes import render_rich
from importer import normalize_text

DESIGN_WIDTH=960
DESIGN_HEIGHT=540

def valid_output_size(value):
    """Accept persisted or measured viewport dimensions, never invalid ratios."""
    if not isinstance(value,(tuple,list)) or len(value)!=2:return None
    if any(type(n) is not int or not 1<=n<=100000 for n in value):return None
    return tuple(value)

def geometry_size(value):
    match=re.match(r'^=?([0-9]+)x([0-9]+)(?:[+-]|$)',str(value))
    return valid_output_size(tuple(map(int,match.groups()))) if match else None

def fit_rect(x,y,w,h,format_size=(DESIGN_WIDTH,DESIGN_HEIGHT)):
    """Fit the requested aspect ratio inside a viewport."""
    sw,sh=valid_output_size(format_size) or (DESIGN_WIDTH,DESIGN_HEIGHT)
    scale=min(max(0,w)/sw,max(0,h)/sh)
    width,height=sw*scale,sh*scale
    return x+(w-width)/2,y+(h-height)/2,width,height

def slide_rect(x,y,w,h):
    """Fit the same 16:9 slide inside every surface, without distortion."""
    return fit_rect(x,y,w,h)

def output_preview_rects(w,h,output_size=None):
    """Return the full screen rectangle and its actual 16:9 content area.
    A preview fits the output first; the real output uses its whole canvas.
    """
    screen=fit_rect(0,0,w,h,output_size) if valid_output_size(output_size) else (0,0,w,h)
    return screen,slide_rect(*screen)

def same_output_aspect(first,second):
    a=valid_output_size(first) or (DESIGN_WIDTH,DESIGN_HEIGHT)
    b=valid_output_size(second) or (DESIGN_WIDTH,DESIGN_HEIGHT)
    # A one-pixel difference from OS window sizing need not split the monitors.
    return abs(a[0]/a[1]-b[0]/b[1])<=0.005

def wrap_lines(text,font,width):
    """Explicit, resolution-independent wrapping, preserving entered newlines."""
    lines=[]
    for paragraph in normalize_text(text).split('\n'):
        if not paragraph:
            lines.append('');continue
        line='';space=''
        for token in re.findall(r'\s+|\S+',paragraph):
            if token.isspace():
                space+=token;continue
            candidate=line+space+token
            if line and font.measure(candidate)>width:
                lines.append(line);line='';space=''
            if font.measure(token)>width:
                chunk=''
                for char in token:
                    if chunk and font.measure(chunk+char)>width:
                        lines.append(chunk);chunk=''
                    chunk+=char
                line=chunk
            else:
                line=line+space+token
            space=''
        lines.append(line)
    return lines

def fit_body(canvas,body,family,size,width,height):
    """Measure once at design resolution; no thumbnail-specific reflow."""
    font=tkfont.Font(root=canvas,family=family,size=-max(7,int(size)))
    for px in range(max(7,int(size)),6,-1):
        font.configure(size=-px)
        lines=wrap_lines(body,font,width)
        lineheight=font.metrics('linespace')
        if len(lines)*lineheight<=height and all(font.measure(line)<=width for line in lines):
            return lines,px,lineheight
    return lines,7,lineheight

def next_slide_box(canvas,footer,family,width,height):
    from output_layouts import next_slide_layout,next_slide_text,clock_position
    layout=next_slide_layout(footer.get('layout'))
    text=next_slide_text(footer)
    if not text:return None
    factor=min(width/DESIGN_WIDTH,height/DESIGN_HEIGHT)
    px=max(7,round(layout['size']*factor))
    pad=max(4,round(10*factor))
    max_width=max(10,width*.86-2*pad)
    lines,px,lh=fit_body(canvas,text,family,px,max_width,max(7,height*.48-2*pad))
    font=tkfont.Font(root=canvas,family=family,size=-px)
    max_lines=max(1,int((height*.48-2*pad)/max(1,lh)))
    if len(lines)>max_lines:
        lines=lines[:max_lines]
        line=lines[-1]
        while line and font.measure(line+'…')>max_width:line=line[:-1]
        lines[-1]=line+'…'
    bw=min(width,max(font.measure(line) for line in lines)+2*pad)
    bh=min(height,len(lines)*lh+2*pad)
    cx,cy=clock_position(layout,(0,0,width,height),bw,bh)
    return dict(x=cx-bw/2,y=cy-bh/2,w=bw,h=bh,px=px,lh=lh,pad=pad,lines=lines,layout=layout)

def text_geometry(canvas,payload,width,height):
    """Return canonical geometry, explicit lines and fitted pixel sizes."""
    head,body,bg,fg,family,size,kind,footer=payload
    width=round(width,6);height=round(height,6)
    pad=max(8,width*.085);tw=max(10,width-2*pad)
    factor=min(height/DESIGN_HEIGHT,width/DESIGN_WIDTH)
    base=max(8,min(int(size*factor),int(height*.25)))
    header_size=max(8,round(16*factor));foot_size=max(7,round(15*factor))
    top=height*.08;bottom=height*.92
    box=next_slide_box(canvas,footer,family,width,height) if isinstance(footer,dict) else None
    if box:
        gap=height*.025
        above=max(0,min(bottom,box['y']-gap)-top)
        below=max(0,bottom-max(top,box['y']+box['h']+gap))
        if box['y']<bottom and box['y']+box['h']>top:
            if above>=below:bottom=min(bottom,box['y']-gap)
            else:top=max(top,box['y']+box['h']+gap)
    elif footer and not isinstance(footer,dict):bottom-=height*.19
    header_top=top
    if head:
        hf=tkfont.Font(root=canvas,family=family,size=-header_size,weight='bold')
        top+=max(header_size*2.7,len(wrap_lines(head.upper(),hf,tw))*hf.metrics('linespace')+header_size*.9)
    lines,px,lineheight=fit_body(canvas,body,family,base,tw,max(1,bottom-top))
    return dict(pad=pad,tw=tw,factor=factor,top=top,bottom=bottom,header_top=header_top,header_size=header_size,
                foot_size=foot_size,lines=lines,px=px,lineheight=lineheight,next_box=box)

def draw_text_region(canvas,payload,x,y,w,h,scale,rich_runs=None,draw_background=True,tags=()):
    """Render the canonical text layout at arbitrary physical pixel dimensions."""
    if draw_background:canvas.create_rectangle(x,y,x+w,y+h,fill=payload[2],outline='',tags=tags)
    head,body,bg,fg,family,size,kind,footer=payload
    if not (head or body or footer) or scale<=0:return []
    width=round(w/scale,6);height=round(h/scale,6)
    g=text_geometry(canvas,payload,width,height)
    pad,tw,top,bottom=(g[k] for k in ('pad','tw','top','bottom'))
    fonts=[]
    def scaled_font(px,weight='normal'):
        font=tkfont.Font(root=canvas,family=family,size=-max(1,round(px*scale)),weight=weight)
        fonts.append(font);return font
    def draw_lines(text,px,yy,weight='normal'):
        # Head/footer line breaks are also computed at the reference resolution.
        ref=tkfont.Font(root=canvas,family=family,size=-px,weight=weight)
        font=scaled_font(px,weight)
        for i,line in enumerate(wrap_lines(text,ref,tw)):
            canvas.create_text(x+pad*scale,y+(yy+i*ref.metrics('linespace'))*scale,
                anchor='nw',text=line,fill=fg,font=font,tags=tags)
    if head:
        hs=g['header_size']
        draw_lines(head.upper(),hs,g['header_top'],'bold')
        yy=y+(g['header_top']+hs*1.6)*scale
        canvas.create_rectangle(x+pad*scale,yy,x+(pad+width*.045)*scale,
            yy+max(1,height*.006*scale),fill=fg,outline='',tags=tags)
    box=g['next_box']
    if box:
        bx=x+box['x']*scale;by=y+box['y']*scale
        layout=box['layout'];btags=(*tags,'next-slide-preview')
        if layout['background']:
            canvas.create_rectangle(bx,by,bx+box['w']*scale,by+box['h']*scale,fill=layout['background_color'],outline='',tags=btags)
        font=scaled_font(box['px'])
        for i,line in enumerate(box['lines']):
            canvas.create_text(bx+box['pad']*scale,by+(box['pad']+i*box['lh'])*scale,
                anchor='nw',text=line,fill=layout['color'],font=font,tags=btags)
    elif footer and not isinstance(footer,dict):
        yy=y+(bottom+height*.025)*scale
        canvas.create_line(x+pad*scale,yy,x+w-pad*scale,yy,fill=fg,tags=tags)
        draw_lines(footer,g['foot_size'],bottom+height*.05)
    if kind=='note' and rich_runs:
        fonts.extend(render_rich(canvas,rich_runs,x+pad*scale,y+top*scale,tw*scale,
            max(1,bottom-top)*scale,fg,family,g['factor'],tags=tags,display_scale=scale))
        return fonts
    font=scaled_font(g['px'])
    lines=g['lines'];lh=g['lineheight']
    if len(lines)*lh>bottom-top:
        canvas.create_text(x+w/2,y+(top+bottom)*scale/2,text='Text zu lang – bitte aufteilen.',fill=fg,font=scaled_font(max(7,round(16*g['factor']))),tags=tags)
        return fonts
    first=(top+bottom-len(lines)*lh)/2+lh/2
    for i,line in enumerate(lines):
        canvas.create_text(x+(pad if kind=='bible_reference' else width/2)*scale,
            y+(first+i*lh)*scale,anchor='w' if kind=='bible_reference' else 'center',
            text=line,fill=fg,font=font,tags=tags)
    return fonts
