"""Resolution-independent 16:9 slide layout shared by thumbnails and output."""
import re
from collections import OrderedDict
import tkinter.font as tkfont
from rich_notes import render_rich
from importer import normalize_text

DESIGN_WIDTH=960
DESIGN_HEIGHT=540

BIBLE_LINE_SPACING=1.10
BIBLE_BODY_INSET=0.035 # Extra breathing room above and below the verse block.

BIBLE_FONT_SIZES=(12,14,16,18,20,22,24,26,28,30,32,36,40,44,48,54,60,66,72,80,90,96,108,120)
BIBLE_ALIGNMENTS={'Linksbündig':'left','Zentriert':'center','Rechtsbündig':'right'}

def bible_alignment(value):
    return value if value in BIBLE_ALIGNMENTS.values() else 'left'

def validate_bible_font_sizes(minimum,maximum):
    values=[]
    for value in (minimum,maximum):
        if not re.fullmatch(r'[0-9]{1,3}',str(value).strip()) or not 12<=int(value)<=120:
            raise ValueError('Bitte Schriftgrößen von 12 bis 120 px eingeben.')
        values.append(int(value))
    if values[0]>values[1]:raise ValueError('Die Mindestgröße darf nicht größer als die Maximalgröße sein.')
    return {'min':values[0],'max':values[1]}

def bible_font_sizes(raw,legacy_max=48):
    if isinstance(raw,dict):
        try:return validate_bible_font_sizes(raw.get('min'),raw.get('max'))
        except (ValueError,TypeError):pass
    try:maximum=max(12,min(40,int(legacy_max)))
    except (ValueError,TypeError,OverflowError):maximum=40
    return {'min':min(24,maximum),'max':maximum}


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

def fit_static_image(image,size):
    """Fit a static photo to a viewport, enlarging or shrinking without cropping.

    Pillow's thumbnail() only shrinks. Keep the decoded original immutable so
    each output (and each resize) can choose its own pixel dimensions.
    """
    from PIL import Image
    w,h=(max(1,int(n)) for n in size)
    scale=min(w/image.width,h/image.height)
    target=(max(1,min(w,round(image.width*scale))),max(1,min(h,round(image.height*scale))))
    if target==image.size:return image
    return image.resize(target,Image.Resampling.LANCZOS,reducing_gap=2.0 if scale<1 else None)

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

def fit_body(canvas,body,family,size,width,height,weight='normal',spacing=1.0,shrink=True,minimum=7):
    """Reuse shared design-resolution measurements within this Tk interpreter."""
    root=canvas._root()
    if not hasattr(root,'_slide_fit_cache'):root._slide_fit_cache=OrderedDict()
    cache=root._slide_fit_cache
    key=(body,family,size,width,height,weight,spacing,shrink,minimum,str(root.tk.call('tk','scaling')))
    if key in cache:
        cache.move_to_end(key)
        lines,px,lineheight=cache[key]
        return list(lines),px,lineheight
    lines,px,lineheight=_fit_body_uncached(canvas,body,family,size,width,height,weight,spacing,shrink,minimum)
    cache[key]=(tuple(lines),px,lineheight)
    if len(cache)>512:cache.popitem(last=False)
    return lines,px,lineheight

def _fit_body_uncached(canvas,body,family,size,width,height,weight,spacing,shrink,minimum=7):
    font=tkfont.Font(root=canvas,family=family,size=-max(7,int(size)),weight=weight)
    start=max(7,int(size));floor=max(7,min(start,int(minimum)))
    sizes=range(start,floor-1,-1) if shrink else (start,)
    for px in sizes:
        font.configure(size=-px)
        lines=wrap_lines(body,font,width)
        lineheight=max(font.metrics('linespace'),round(font.metrics('linespace')*spacing))
        if len(lines)*lineheight<=height and all(font.measure(line)<=width for line in lines):
            return lines,px,lineheight
    return lines,px,lineheight

def next_slide_box(canvas,footer,family,width,height):
    from output_layouts import next_slide_layout,next_slide_text,clock_position
    layout=next_slide_layout(footer.get('layout'))
    text=next_slide_text(footer)
    if not text:return None
    factor=min(width/DESIGN_WIDTH,height/DESIGN_HEIGHT)
    px=max(7,round(layout['size']*factor))
    pad=max(4,round(10*factor))
    max_width=max(10,width*.86-2*pad)
    # Keep one visual line at the shared reference resolution. Fit long
    # source lines without increasing the configured font size; truncate only
    # if even the minimum supported size cannot fit the available width.
    text=normalize_text(text)
    font=tkfont.Font(root=canvas,family=family,size=-px)
    while px>7 and font.measure(text)>max_width:
        px-=1;font.configure(size=-px)
    if font.measure(text)>max_width:
        lo,hi=0,len(text)
        while lo<hi:
            mid=(lo+hi+1)//2
            if font.measure(text[:mid]+'…')<=max_width:lo=mid
            else:hi=mid-1
        text=text[:lo].rstrip()+'…'
    lines=[text];lh=font.metrics('linespace')
    bw=min(width,font.measure(text)+2*pad)
    bh=min(height,lh+2*pad)
    cx,cy=clock_position(layout,(0,0,width,height),bw,bh)
    return dict(x=cx-bw/2,y=cy-bh/2,w=bw,h=bh,px=px,lh=lh,pad=pad,lines=lines,layout=layout)

def text_geometry(canvas,payload,width,height):
    """Return canonical geometry, explicit lines and fitted pixel sizes."""
    head,body,bg,fg,family,size,kind,footer=payload
    width=round(width,6);height=round(height,6)
    style=footer.get('song_style',{}) if kind=='song' and isinstance(footer,dict) else {}
    pad=max(8,width*style.get('margin',8.5)/100);tw=max(10,width-2*pad)
    factor=min(height/DESIGN_HEIGHT,width/DESIGN_WIDTH)
    base=max(8,min(int(size*factor),int(height*.25)))
    minimum=7
    if kind=='bible_reference' and isinstance(footer,dict) and 'bible_font_sizes' in footer:
        limits=bible_font_sizes(footer['bible_font_sizes'],size)
        base=max(7,round(limits['max']*factor))
        minimum=max(7,min(base,round(limits['min']*factor)))
    if kind=='song' and isinstance(footer,dict) and 'song_min_size' in footer:
        base=max(7,round(size*factor))
        minimum=max(7,min(base,round(footer['song_min_size']*factor)))
    header_size=max(8,round(style.get('header_size',16)*factor));foot_size=max(7,round(15*factor))
    top=height*.08;bottom=height*.92
    credit=None
    credit_text=style.get('credit_text','')
    if credit_text:
        lines,px,lh=fit_body(canvas,credit_text,family,max(7,round(style.get('credit_size',14)*factor)),tw,height*.15)
        max_lines=max(1,int(height*.15/max(1,lh)))
        if len(lines)>max_lines:
            lines=lines[:max_lines];last=lines[-1]
            font=tkfont.Font(root=canvas,family=family,size=-px)
            while last and font.measure(last+'…')>tw:last=last[:-1]
            lines[-1]=last+'…'
        credit=dict(lines=lines,px=px,lh=lh,y=bottom-len(lines)*lh)
        bottom=credit['y']-height*.03
    box=next_slide_box(canvas,footer,family,width,height if credit is None else max(10,bottom)) if isinstance(footer,dict) else None
    if box:
        gap=height*.025
        above=max(0,min(bottom,box['y']-gap)-top)
        below=max(0,bottom-max(top,box['y']+box['h']+gap))
        if box['y']<bottom and box['y']+box['h']>top:
            if above>=below:bottom=min(bottom,box['y']-gap)
            else:top=max(top,box['y']+box['h']+gap)
    elif footer and not isinstance(footer,dict):bottom-=height*.19
    header_top=top
    header_rule_y=header_top+header_size*1.6
    if head:
        if style or kind=='bible_reference':
            _,header_size,_=fit_body(canvas,head.upper(),family,header_size,tw,max(7,min(height*.25,(bottom-top)*.4)),weight='bold')
        hf=tkfont.Font(root=canvas,family=family,size=-header_size,weight='bold')
        header_lines=len(wrap_lines(head.upper(),hf,tw))
        header_height=header_lines*hf.metrics('linespace')
        header_rule_y=header_top+header_size*1.6
        if kind=='bible_reference' and header_lines>1:
            header_rule_y=header_top+header_height+header_size*.2
        top+=max(header_size*2.7,header_height+header_size*.9)
    weight=style.get('weight','normal')
    spacing=style.get('line_spacing',100)/100
    if kind=='bible_reference':
        # The same breathing room must be measured and drawn on every surface.
        top+=height*BIBLE_BODY_INSET;bottom-=height*BIBLE_BODY_INSET
        spacing=BIBLE_LINE_SPACING
    lines,px,lineheight=fit_body(canvas,body,family,base,tw,max(1,bottom-top),weight,
        spacing,style.get('fit',True),minimum)
    # Preserve the section and image-direction indices even for exceptional
    # overflow. Only the affected slide may shrink below the requested floor.
    if kind=='song' and style.get('fit',True) and len(lines)*lineheight>bottom-top and minimum>7:
        lines,px,lineheight=fit_body(canvas,body,family,minimum,tw,max(1,bottom-top),weight,
            style.get('line_spacing',100)/100,True,7)
    if kind=='song' and isinstance(footer,dict) and footer.get('song_fit_group'):
        group_px=min(px,*(text_geometry(canvas,p,width,height)['px'] for p in footer['song_fit_group']))
        px=max(minimum,group_px) if px>=minimum else px
        lines,px,lineheight=fit_body(canvas,body,family,px,tw,max(1,bottom-top),weight,
            style.get('line_spacing',100)/100,False)
    return dict(pad=pad,tw=tw,factor=factor,top=top,bottom=bottom,header_top=header_top,header_size=header_size,header_rule_y=header_rule_y,
                foot_size=foot_size,lines=lines,px=px,minimum_missed=px<minimum,lineheight=lineheight,next_box=box,style=style,weight=weight,credit=credit)

def bible_verse_location(head):
    match=re.fullmatch(r'(.+? \d+),(\d+) · (.+)',head)
    return (match[1],int(match[2]),match[3]) if match else None


def bible_passage_heading(slides):
    """Use the complete resolved selection, with its actual translation(s)."""
    runs=[]
    for head,_ in slides:
        location=bible_verse_location(head)
        if location is None:continue
        chapter,verse,version=location
        if runs and runs[-1][0]==chapter and runs[-1][3]==version and runs[-1][2]+1==verse:
            runs[-1]=(chapter,runs[-1][1],verse,version)
        else:runs.append((chapter,verse,verse,version))
    if not runs:return ''
    same_version=len({r[3] for r in runs})==1
    references=[]
    for chapter,first,last,version in runs:
        label=f'{chapter},{first}'+(f'–{last}' if first!=last else '')
        references.append(label if same_version else label+' · '+version)
    return '; '.join(references)+(' · '+runs[0][3] if same_version else '')


def paginate_bible_slides(canvas,slides,family,limits,width=DESIGN_WIDTH,height=DESIGN_HEIGHT):
    """Pack adjacent complete verses, within the configured typography range.

    Use the exact same text area and spacing as the renderer, testing at
    the floor so that each page can later grow to the largest readable size.
    Never join different chapters, translations or nonconsecutive passages.
    Every page uses the full selected passage heading, including continuation
    pages. Split an individual verse only when it cannot fit by itself.
    """
    slides=list(slides)
    limits=bible_font_sizes(limits)
    floor={'min':limits['min'],'max':limits['min']}
    full_heading=bible_passage_heading(slides)
    result=[];pending=[];previous=None

    def heading(head):
        return full_heading if bible_verse_location(head) else head

    def page(group):
        return heading(group[0][0]),'\n\n'.join(text for _,text in group)

    def geometry(head,body):
        payload=(head,body,'#000000','#ffffff',family,floor['max'],'bible_reference',{'bible_font_sizes':floor})
        return text_geometry(canvas,payload,width,height)

    def fits(g):return len(g['lines'])*g['lineheight']<=g['bottom']-g['top']

    def flush():
        if pending:result.append(page(pending));pending.clear()

    for head,body in slides:
        current=bible_verse_location(head)
        consecutive=(previous is not None and current is not None and
                     current[0]==previous[0] and current[2]==previous[2] and current[1]==previous[1]+1)
        if pending and consecutive:
            candidate=pending+[(head,body)]
            if fits(geometry(*page(candidate))):
                pending.append((head,body));previous=current;continue
        flush();previous=current
        g=geometry(heading(head),body)
        if fits(g):
            pending.append((head,body));continue
        available=g['bottom']-g['top']
        count=int(available/g['lineheight'])
        if count<1:raise ValueError('Bibeltext passt bei dieser Mindestgröße nicht in das Layout. Bitte Mindestgröße reduzieren.')
        for start in range(0,len(g['lines']),count):
            result.append((heading(head),'\n'.join(g['lines'][start:start+count])))
    flush()
    return result


def draw_text_region(canvas,payload,x,y,w,h,scale,rich_runs=None,draw_background=True,tags=(),body_lines=None,layout_warning=None):
    """Render the canonical text layout at arbitrary physical pixel dimensions."""
    if draw_background:canvas.create_rectangle(x,y,x+w,y+h,fill=payload[2],outline='',tags=tags)
    head,body,bg,fg,family,size,kind,footer=payload
    if not (head or body or footer) or scale<=0:return []
    width=round(w/scale,6);height=round(h/scale,6)
    g=text_geometry(canvas,payload,width,height)
    if layout_warning and g['minimum_missed']:
        layout_warning('Liedtext passt nicht bei Mindestgröße. Bitte Folie aufteilen oder Mindestgröße reduzieren.')
    pad,tw,top,bottom=(g[k] for k in ('pad','tw','top','bottom'))
    fonts=[]
    style=g['style']
    def draw_styled(cx,cy,text,font,fill,anchor='center',extra_tags=tags):
        stroke='#000000'
        if style.get('outline') or style.get('shadow'):
            from editing_tools import contrast
            stroke=contrast(fill)
        offset=max(1,round(2*scale))
        if style.get('outline'):
            for dx,dy in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
                canvas.create_text(cx+dx*offset,cy+dy*offset,anchor=anchor,text=text,fill=stroke,font=font,tags=(*extra_tags,'song-text-effect'))
        if style.get('shadow'):
            canvas.create_text(cx+2*offset,cy+2*offset,anchor=anchor,text=text,fill=stroke,font=font,tags=(*extra_tags,'song-text-effect'))
        return canvas.create_text(cx,cy,anchor=anchor,text=text,fill=fill,font=font,tags=extra_tags)
    def scaled_font(px,weight='normal'):
        font=tkfont.Font(root=canvas,family=family,size=-max(1,round(px*scale)),weight=weight)
        fonts.append(font);return font
    def draw_lines(text,px,yy,weight='normal'):
        # Head/footer line breaks are also computed at the reference resolution.
        ref=tkfont.Font(root=canvas,family=family,size=-px,weight=weight)
        font=scaled_font(px,weight)
        for i,line in enumerate(wrap_lines(text,ref,tw)):
            draw_styled(x+pad*scale,y+(yy+i*ref.metrics('linespace'))*scale,line,font,fg,'nw')
    if head:
        hs=g['header_size']
        draw_lines(head.upper(),hs,g['header_top'],'bold')
        yy=y+g['header_rule_y']*scale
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
    credit=g['credit']
    if credit:
        credit_font=scaled_font(credit['px'])
        for i,line in enumerate(credit['lines']):
            draw_styled(x+w/2,y+(credit['y']+(i+.5)*credit['lh'])*scale,line,credit_font,fg,extra_tags=(*tags,'song-credits'))
    if kind=='note' and rich_runs:
        fonts.extend(render_rich(canvas,rich_runs,x+pad*scale,y+top*scale,tw*scale,
            max(1,bottom-top)*scale,fg,family,g['factor'],tags=tags,display_scale=scale))
        return fonts
    font=scaled_font(g['px'],g['weight'])
    lines=g['lines'];lh=g['lineheight']
    if len(lines)*lh>bottom-top:
        canvas.create_text(x+w/2,y+(top+bottom)*scale/2,text='Text zu lang – bitte aufteilen.',fill=fg,font=scaled_font(max(7,round(16*g['factor']))),tags=tags)
        return fonts
    first=(top+bottom-len(lines)*lh)/2+lh/2
    align=bible_alignment(footer.get('bible_align') if isinstance(footer,dict) else None) if kind=='bible_reference' else style.get('align','center')
    anchor={'left':'w','center':'center','right':'e'}[align]
    cx={'left':pad,'center':width/2,'right':width-pad}[align]
    ranges=None
    if body_lines is not None and kind=='song':
        from song_follow import line_word_ranges
        ranges=line_word_ranges(body,lines)
    for i,line in enumerate(lines):
        item=draw_styled(x+cx*scale,y+(first+i*lh)*scale,line,font,fg,anchor)
        if ranges is not None:body_lines.append((item,*ranges[i],fg,bg))
    return fonts
