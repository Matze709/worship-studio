"""Visual primitives for the independent Worship Studio workspace."""
import tkinter as tk
from bisect import bisect_right
from tkinter import ttk, font as tkfont
from editing_tools import safe_color, contrast
from plan_groups import drag_boundary, group_end
from combination_tools import child_rows, position_label
from audio_playback_tools import playback_track

PALETTES={
    'light':dict(bg='#F3F5F7',panel='#FFFFFF',well='#F3F6F7',raised='#E9EEF0',
                 edge='#DCE4E7',ink='#142B35',muted='#526A73',accent='#087F83',
                 active='#076669',selected='#DDF3EF',green='#08755E',
                 red='#AE344B',danger='#FBE9ED',danger_hover='#F5D4DD',white='#FFFFFF',combo='#E9E0F5',combo_ink='#563482',combo_edge='#9271B9',combo_selected='#DCC9F1'),
    'dark':dict(bg='#10191E',panel='#18252C',well='#142127',raised='#23363E',
                edge='#344951',ink='#EEF6F5',muted='#A3B9C1',accent='#15868A',
                active='#107276',selected='#244C50',green='#76DEB9',
                red='#FFA6B6',danger='#493039',danger_hover='#62404B',white='#FFFFFF',combo='#3C2E50',combo_ink='#E8D8FF',combo_edge='#BFA0ED',combo_selected='#51366F')
}

# (Background, selected background, foreground, accent) for each content type.
PLAN_COLORS={
    'light':{
        'song':('#E4EFFA','#CCE3FA','#204A74','#548AC0'),
        'image':('#E4F3E7','#CDEAD5','#245D39','#589669'),
        'presentation':('#FBE7D9','#F8D4BB','#854519','#C7793D'),
        'native_presentation':('#FBE7D9','#F8D4BB','#854519','#C7793D'),
        'template':('#E8EBF0','#D4DAE4','#39465B','#78879E'),
        'bible_reference':('#F3E3EE','#EBCDE1','#663650','#A85F8A'),
        'countdown':('#DDF3EF','#BFE7E0','#145A54','#42998E'),
        'event_attachments_heading':('#FFF2C4','#FBE39A','#654B08','#C4A02A'),
    },
    'dark':{
        'song':('#253C55','#304F70','#D6E8FF','#84B5E5'),
        'image':('#233E32','#2D5240','#D0F0D8','#83BC91'),
        'presentation':('#513728','#69452D','#FFE1C5','#E7A06B'),
        'native_presentation':('#513728','#69452D','#FFE1C5','#E7A06B'),
        'template':('#303946','#414D60','#E0E7F2','#9BAEC8'),
        'bible_reference':('#493043','#613B55','#F6D7EB','#D998BD'),
        'countdown':('#1B403D','#245751','#C8F4EB','#76C8B9'),
        'event_attachments_heading':('#443B20','#605027','#FFF0B4','#D9B74A'),
    }
}

PLAN_COLOR_LABELS={
    'song':'Lieder','bible_reference':'Bibelstellen','image':'Bilder',
    'presentation':'PowerPoint','media':'Audio / Video','template':'Vorlagen',
    'countdown':'Countdown','heading':'Überschriften / Programmpunkte',
    'section_heading':'Ablaufgruppen','combination':'Kombinationen',
    'note':'Text','camera':'Live-Kamera','event_attachments_heading':'Event-Anhänge',
}
PLAN_COLOR_MODES=('light','dark')

def plan_color_settings(raw):
    """Keep only recognized categories and valid hex colors; absent means default."""
    if not isinstance(raw,dict):return {}
    result={}
    for mode in PLAN_COLOR_MODES:
        values=raw.get(mode)
        if not isinstance(values,dict):continue
        clean={key:color.upper() for key,color in values.items()
               if key in PLAN_COLOR_LABELS and safe_color(color,None)}
        if clean:result[mode]=clean
    return result

def _blend_color(a,b,amount):
    return '#'+''.join(f'{round(int(a[i:i+2],16)*(1-amount)+int(b[i:i+2],16)*amount):02X}' for i in (1,3,5))

def _readable_color(bg):
    return '#000000' if contrast(bg)=='#111111' else '#FFFFFF'

def palette(mode,overrides=None):
    p=dict(PALETTES.get(mode,PALETTES['light']))
    p['plan_colors']=dict(PLAN_COLORS.get(mode,PLAN_COLORS['light']))
    custom=plan_color_settings(overrides).get(mode,{})
    p['plan_custom']=dict(custom)
    for key,bg in custom.items():
        fg=_readable_color(bg)
        active=_blend_color(bg,fg,.16)
        edge=_blend_color(bg,fg,.48)
        colors=(bg,active,fg,edge)
        p['plan_colors'][key]=colors
        if key=='presentation':p['plan_colors']['native_presentation']=colors
        if key=='combination':
            p.update(combo=bg,combo_selected=active,combo_ink=fg,combo_edge=edge)
    return p

def heading_colors(p,row):
    if row.get('kind')=='heading' and (row.get('churchtools_attachment_group') or row.get('title','').strip().casefold()=='event-anhänge'):
        bg,_,fg,_=p['plan_colors']['event_attachments_heading']
        return bg,fg
    section=row.get('churchtools_section') is True and not row.get('project')
    key='section_heading' if section else 'heading'
    if key in p.get('plan_custom',{}):
        bg,_,fg,_=p['plan_colors'][key]
        return bg,fg
    if section:return '#B99B7B','#35251C'
    return safe_color(row.get('heading_bg'),'#E7D1B9'),safe_color(row.get('heading_fg'),'#51352A')

def plan_row_colors(p,kind,selected=False,error=False):
    """Return background, foreground, accent and outline; errors take priority."""
    if error:return p['danger'],p['red'],p['red'],p['red']
    custom_key='presentation' if kind=='native_presentation' else kind
    if custom_key in p.get('plan_custom',{}):
        bg,active,fg,edge=p['plan_colors'][custom_key]
        bg=active if selected else bg
        return bg,_readable_color(bg),edge,p['accent'] if selected else edge if kind=='combination' else ''
    if kind=='combination':
        return p['combo_selected'] if selected else p['combo'],p['combo_ink'],p['combo_edge'],p['accent'] if selected else p['combo_edge']
    if kind in p['plan_colors']:
        bg,active,fg,edge=p['plan_colors'][kind]
        return active if selected else bg,fg,edge,p['accent'] if selected else ''
    return p['raised'] if selected else None,p['ink'],p['accent'],p['accent'] if selected else ''

def plan_color_sample(p,key,selected=False):
    """The same colors as the real plan, including neutral default rows."""
    if key in ('heading','section_heading','event_attachments_heading'):
        return heading_colors(p,{'kind':'heading','churchtools_section':key=='section_heading',
                                  'churchtools_attachment_group':key=='event_attachments_heading'})
    bg,fg,_,_=plan_row_colors(p,key,selected)
    return bg or p['panel'],fg

def rounded(c,x1,y1,x2,y2,r=10,**kw):
    r=min(r,(x2-x1)/2,(y2-y1)/2)
    return c.create_polygon(x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,
        x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1,
        smooth=True,splinesteps=20,**kw)

def ellipsis(text,font,width):
    if font.measure(text)<=width:return text
    if width<=font.measure('…'):return ''
    while text and font.measure(text+'…')>width:text=text[:-1]
    return text+'…'

def draw_song_error_label(canvas,x,y,max_width,font):
    """Emphasize the missing/invalid SNG message, without coloring the title."""
    pad=6
    label=ellipsis('Lied · .sng fehlt / ungültig',font,max_width-2*pad)
    if not label:return
    right=x+font.measure(label)+2*pad
    rounded(canvas,x,y-9,right,y+9,5,fill='#AE344B',outline='',tags=('song-error-label',))
    canvas.create_text(x+pad,y,text=label,anchor='w',fill='#FFFFFF',font=font,tags=('song-error-label-text',))

PLAYBACK_BADGE_HEIGHT=24

def draw_playback_label(canvas,x,y,max_width,font,track,foreground):
    """Dedicated assignment badge: preserve the label before file name."""
    pad=6;icon=10
    label=ellipsis('Playback',font,max_width-2*pad-icon-4)
    if not label:return
    width=font.measure(label)+2*pad+icon+4
    rounded(canvas,x,y-10,x+width,y+10,5,fill='#694596',outline='',tags=('playback-badge',))
    canvas.create_polygon(x+pad,y-4,x+pad,y+4,x+pad+7,y,fill='#FFFFFF',outline='',tags=('playback-badge-icon',))
    canvas.create_text(x+pad+icon+4,y,text=label,anchor='w',fill='#FFFFFF',font=font,tags=('playback-badge-text',))
    # The track name is secondary; long names never hide the badge.
    name=ellipsis(str(track.get('title') or 'Audiodatei'),font,max_width-width-8)
    if name:canvas.create_text(x+width+8,y,text=name,anchor='w',fill=foreground,font=font,tags=('playback-track-name',))

def refresh_icon_image(color,size=22,*,tk_widget=None):
    """Antialiased refresh graphic for native icon-only buttons."""
    from PIL import Image,ImageDraw
    # macOS/Windows Tk may return a native system color name which Pillow
    # cannot parse. Resolve it through Tk before drawing the raster icon.
    if tk_widget is not None:
        color=tuple(round(component/257) for component in tk_widget.winfo_rgb(color))
    scale=size*3/24
    im=Image.new('RGBA',(size*3,size*3))
    d=ImageDraw.Draw(im)
    xy=lambda *points:tuple(round(v*scale) for v in points)
    width=max(1,round(2*scale))
    d.arc(xy(4,4,20,20),start=40,end=315,fill=color,width=width)
    d.line([xy(20,3),xy(20,9),xy(14,9)],fill=color,width=width,joint='curve')
    return im.resize((size,size),Image.Resampling.LANCZOS)


# Small, resolution-independent line icons for operator controls.
def draw_toolbar_icon(canvas,name,x,y,color,size=18):
    scale=size/24
    def coords(points):
        return [v for i in range(0,len(points),2) for v in (x+(points[i]-12)*scale,y+(points[i+1]-12)*scale)]
    width=max(1.3,1.8*scale)
    def line(*points):
        canvas.create_line(*coords(points),fill=color,width=width,capstyle='round',joinstyle='round')
    def rect(a,b,c,d):
        canvas.create_rectangle(*coords((a,b,c,d)),outline=color,width=width)
    def oval(a,b,c,d,filled=False):
        canvas.create_oval(*coords((a,b,c,d)),outline=color,fill=color if filled else '',width=width)
    if name=='music':
        line(9,18,9,5,21,3,21,16);line(9,9,21,7)
        oval(3,16,9,21);oval(15,14,21,19)
    elif name=='book':
        line(12,5,8,3,3,3,3,19,8,19,12,21,16,19,21,19,21,3,16,3,12,5,12,21)
    elif name=='folder':
        line(3,5,9,5,12,8,21,8,21,20,3,20,3,5)
    elif name=='screen_layout':
        # A display with a clock overlay in its upper-right corner.
        rect(2,3,22,17)
        line(12,17,12,21);line(7,21,17,21)
        oval(12,5,19,12);line(15.5,6.6,15.5,8.5,17.2,8.5)
    elif name=='palette':
        # Paint palette outline with a thumb notch and three paint wells.
        canvas.create_line(*coords((12,3,18,3,21,8,21,12,18,15,14,15,13,17,15,20,11,22,5,19,2,14,3,8,7,4,12,3)),
                           fill=color,width=width,smooth=True,capstyle='round',joinstyle='round')
        for cx,cy in ((7,10),(12,7),(17,9)):
            canvas.create_oval(*coords((cx-1.6,cy-1.6,cx+1.6,cy+1.6)),fill=color,outline='',width=0)
    elif name=='keyboard':
        rect(2,5,22,19)
        for cy in (9,12):
            for cx in (6,10,14,18):line(cx-.5,cy,cx+.5,cy)
        line(7,16,17,16)
    elif name=='calendar':
        rect(3,5,21,21)
        line(7,3,7,7);line(17,3,17,7);line(3,10,21,10)
        for cx in (7,12,17):
            for cy in (14,18):oval(cx-.45,cy-.45,cx+.45,cy+.45,filled=True)
    elif name=='media':
        rect(3,4,21,20);oval(6,7,10,11)
        line(3,17,9,12,13,16,17,11,21,15)
    elif name=='pencil':
        line(3,21,5,14,16,3,21,8,10,19,3,21);line(13,6,18,11);line(5,14,10,19)
    elif name=='plus':
        line(12,4,12,20);line(4,12,20,12)
    elif name=='download':
        line(12,3,12,15);line(7,10,12,15,17,10);line(3,16,3,21,21,21,21,16)
    elif name=='settings':
        import math
        points=[]
        for i in range(32):
            angle=math.pi*2*i/32
            radius=10 if i%4 in (1,2) else 7.8
            points.extend((12+radius*math.cos(angle),12+radius*math.sin(angle)))
        line(*(points+points[:2]));oval(8.5,8.5,15.5,15.5)
    elif name=='check':
        rect(4,4,20,21);line(8,12,11,15,17,9)
    elif name=='play':
        canvas.create_polygon(*coords((7,4,20,12,7,20)),fill=color,outline='')
    elif name=='pause':
        rect(7,4,10,20);rect(14,4,17,20)
    elif name=='stop':
        rect(5,5,19,19)
    elif name=='format_bullet':
        for y in (5,12,19):
            oval(2.8,y-1.1,5.0,y+1.1,True);line(9,y,21,y)
    elif name in ('format_bold','format_italic','format_underline','format_strike'):
        glyph,style,factor={
            'format_bold':('F','bold',.95),
            'format_italic':('K','italic',.95),
            'format_underline':('U','underline',.95),
            'format_strike':('abc','overstrike',.68),
        }[name]
        canvas.create_text(x,y,text=glyph,font=('TkDefaultFont',-max(1,round(size*factor)),style),fill=color)
    elif name in ('text_normal','text_bold'):
        # A regular or bold A, drawn with the same geometry for comparison.
        thickness=max(1.3,(3.4 if name=='text_bold' else 1.65)*scale)
        for points in ((4,20,12,4,20,20),(7.5,13.5,16.5,13.5)):
            canvas.create_line(*coords(points),fill=color,width=thickness,capstyle='round',joinstyle='round')
    elif name in ('align_left','align_center','align_right'):
        for y,length in ((5,18),(10,11),(15,18),(20,11)):
            start=3 if name=='align_left' else 21-length if name=='align_right' else 12-length/2
            line(start,y,start+length,y)
    elif name=='info':
        oval(3,3,21,21)
        # A filled dot needs no outline: the extra stroke made it much
        # heavier than the stem, especially on high-density displays.
        canvas.create_oval(*coords((10.8,6.8,13.2,9.2)),fill=color,outline='',width=0)
        line(12,12,12,17)


class Action(tk.Canvas):
    """Rounded, keyboard-operable toolbar/control button."""
    def __init__(self,parent,text,command,p,variant='normal',width=None,height=36,icon=None,outlined=False,icon_size=18):
        try:bg=parent.cget('bg')
        except tk.TclError:bg=p['panel'] # ttk.Frame does not expose a bg option
        super().__init__(parent,bg=bg,highlightthickness=0,takefocus=True,height=height,cursor='hand2')
        self.p=p;self.text=text;self.command=command;self.variant=variant;self.hover=False;self.focused=False;self.icon=icon;self.icon_size=icon_size;self.enabled=True;self.outlined=outlined
        self.f=tkfont.Font(root=self,family='TkDefaultFont',size=10,weight='bold' if variant=='primary' else 'normal')
        self.configure(width=width or self.f.measure(text)+30+(22 if icon else 0))
        self.bind('<Configure>',lambda e:self.draw())
        self.bind('<Enter>',lambda e:self.set_hover(True));self.bind('<Leave>',lambda e:self.set_hover(False))
        self.bind('<FocusIn>',lambda e:self.set_focus(True));self.bind('<FocusOut>',lambda e:self.set_focus(False))
        self.bind('<Button-1>',self.press)
        self.bind('<Return>',self.press);self.bind('<space>',self.press)
    def set_hover(self,b):self.hover=b;self.draw()
    def set_focus(self,b):self.focused=b;self.draw()
    def set_enabled(self,enabled):
        self.enabled=bool(enabled);self.configure(cursor='hand2' if self.enabled else 'arrow');self.draw()
    def set_text(self,text):
        self.text=text;self.draw()
    def invoke(self):
        if self.enabled:return self.command()
    def press(self,e=None):
        if self.enabled:self.focus_set();self.invoke()
        return 'break'
    def draw(self):
        self.delete('all');w=self.winfo_width();h=self.winfo_height()
        if w<4 or h<4:return
        p=self.p
        if not self.enabled:bg=p['well'];fg=p['muted']
        elif self.variant=='primary':bg=p['active'] if self.hover else p['accent'];fg=p['white']
        elif self.variant=='danger':bg=p['danger_hover'] if self.hover else p['danger'];fg=p['red']
        elif self.variant=='outline':bg=p['raised'] if self.hover else p['panel'];fg=p['ink']
        else:bg=p['raised'] if self.hover else p['well'];fg=p['ink']
        edge=p['accent'] if self.focused else p['muted'] if self.outlined else p['edge'] if self.variant=='outline' else bg
        rounded(self,2,2,w-2,h-2,9,fill=bg,outline=edge,width=2 if self.focused else 1)
        if self.icon and not self.text:
            draw_toolbar_icon(self,self.icon,w/2,h/2,fg,size=self.icon_size)
        elif self.icon:
            left=(w-self.f.measure(self.text)-24)/2
            draw_toolbar_icon(self,self.icon,left+9,h/2,fg)
            self.create_text(left+24,h/2,text=self.text,fill=fg,font=self.f,anchor='w')
        else:self.create_text(w/2,h/2,text=self.text,fill=fg,font=self.f)

class FormatButton(Action):
    """One compact formatting action, with an independent pressed state."""
    def __init__(self,parent,command,p,*,icon='format_bold'):
        super().__init__(parent,'',command,p,width=38,height=34,icon=icon,outlined=True,icon_size=22)
        self.active=False

    def set_active(self,active):
        self.active=bool(active)
        self.variant='primary' if self.active else 'normal'
        self.draw()


def bold_setting_button(parent,variable,p,*,on='Fett',off='Normal'):
    """Single toggle bound to the existing settings variable (including resets)."""
    control=FormatButton(parent,lambda:variable.set(off if variable.get()==on else on),p)
    def sync(*args):control.set_active(variable.get()==on)
    trace=variable.trace_add('write',sync)
    def cleanup(event):
        if event.widget is control:
            try:variable.trace_remove('write',trace)
            except tk.TclError:pass
    control.bind('<Destroy>',cleanup,add='+')
    sync()
    return control


class LoadingIndicator:
    """A non-blocking, theme-aware loading overlay with a cancellable animation."""
    def __init__(self,parent,p,text='Lieder werden geladen …'):
        self.frame=tk.Frame(parent,name='catalog_loading',bg=p['well'],padx=20,pady=14)
        self.canvas=tk.Canvas(self.frame,bg=p['well'],width=44,height=44,highlightthickness=0)
        self.canvas.pack()
        self.canvas.create_oval(5,5,39,39,outline=p['edge'],width=4)
        self.arc=self.canvas.create_arc(5,5,39,39,start=0,extent=105,style='arc',outline=p['accent'],width=4)
        tk.Label(self.frame,text=text,bg=p['well'],fg=p['ink'],font=('TkDefaultFont',11,'bold')).pack(pady=(8,0))
        self.job=None;self.angle=0;self.visible=False
        self.frame.bind('<Destroy>',self._destroy,add='+')

    def show(self):
        if self.visible:return
        self.visible=True
        self.frame.place(relx=.5,rely=.5,anchor='center')
        self.frame.lift()
        self._tick()

    def _tick(self):
        self.job=None
        if not self.visible:return
        self.angle=(self.angle-24)%360
        self.canvas.itemconfigure(self.arc,start=self.angle)
        self.job=self.frame.after(55,self._tick)

    def _stop(self):
        self.visible=False
        if self.job is not None:
            self.frame.after_cancel(self.job);self.job=None

    def hide(self):
        if not self.visible:return
        self._stop()
        self.frame.place_forget()

    def _destroy(self,event):
        if event.widget is self.frame:self._stop()


class SourceSwitch(tk.Canvas):
    """Two labelled, rounded segments, operable by click, drag or keyboard."""
    def __init__(self,parent,variable,options,command,p):
        super().__init__(parent,bg=p['panel'],highlightthickness=0,height=38,takefocus=True,cursor='hand2')
        self.variable=variable;self.options=tuple(options);self.command=command;self.p=p
        self.f=tkfont.Font(root=self,family='TkDefaultFont',size=10,weight='bold')
        self.configure(width=2*(max(self.f.measure(v) for v in self.options)+38))
        self.focused=False;self.drag_index=None
        self.trace=variable.trace_add('write',lambda *args:self.draw())
        self.bind('<Configure>',lambda e:self.draw())
        self.bind('<FocusIn>',lambda e:self.focus_change(True))
        self.bind('<FocusOut>',lambda e:self.focus_change(False))
        self.bind('<Button-1>',self.press);self.bind('<B1-Motion>',self.motion)
        self.bind('<ButtonRelease-1>',self.release)
        self.bind('<Left>',lambda e:self.choose(0))
        self.bind('<Right>',lambda e:self.choose(1))
        self.bind('<space>',self.toggle);self.bind('<Return>',self.toggle)
        self.bind('<Destroy>',self.cleanup,add='+')
    def cleanup(self,event):
        if event.widget is self:
            try:self.variable.trace_remove('write',self.trace)
            except tk.TclError:pass
    def focus_change(self,value):
        self.focused=value;self.draw()
    def index(self):
        return 1 if self.variable.get()==self.options[1] else 0
    def choose(self,index):
        value=self.options[index]
        self.drag_index=None
        if self.variable.get()!=value:
            self.variable.set(value);self.command()
        self.draw()
        return 'break'
    def toggle(self,event=None):return self.choose(1-self.index())
    def press(self,event):
        self.focus_set();self.drag_index=int(event.x>=self.winfo_width()/2);self.draw()
        return 'break'
    def motion(self,event):
        if self.drag_index is not None:
            self.drag_index=int(event.x>=self.winfo_width()/2);self.draw()
        return 'break'
    def release(self,event):
        if self.drag_index is not None:return self.choose(int(event.x>=self.winfo_width()/2))
        return 'break'
    def draw(self):
        self.delete('all')
        w=self.winfo_width();h=self.winfo_height();p=self.p
        if w<10 or h<10:return
        index=self.index() if self.drag_index is None else self.drag_index
        rounded(self,2,2,w-2,h-2,h/2,fill=p['raised'],outline=p['accent'] if self.focused else p['edge'],width=2 if self.focused else 1)
        left=5+index*(w/2-1);right=left+w/2-8
        rounded(self,left,5,right,h-5,(h-10)/2,fill=p['active'],outline='')
        for i,label in enumerate(self.options):
            self.create_text(w*(.25+i*.5),h/2,text=label,font=self.f,fill=p['white'] if i==index else p['ink'])

def output_tab_rows(widths,available,gap=4):
    """Wrap measured tab widths without hiding or reordering any output."""
    available=max(1,int(available))
    rows=[];row=[];used=0
    for i,requested in enumerate(widths):
        width=min(available,max(1,int(requested)))
        if row and used+gap+width>available:
            rows.append(row);row=[];used=0
        used+=width+(gap if row else 0)
        row.append((i,width))
    if row:rows.append(row)
    return rows


TEXT_WEIGHT_ICONS={'Normal':'text_normal','Fett':'text_bold'}
TEXT_ALIGNMENT_ICONS={'left':'align_left','center':'align_center','right':'align_right'}


class OutputTabs(tk.Canvas):
    """Responsive segmented output selector with keyboard navigation."""
    def __init__(self,parent,variable,options,command,p,*,icons=None):
        super().__init__(parent,bg=p['panel'],highlightthickness=0,height=38,takefocus=True,cursor='hand2')
        self.variable=variable;self.options=tuple(options);self.command=command;self.p=p
        self.f=tkfont.Font(root=self,family='TkDefaultFont',size=10,weight='bold')
        self.icons=dict(icons or {})
        self.widths=[36 if value in self.icons else max(72,self.f.measure(label)+28) for value,label in self.options]
        self.configure(width=min(440,sum(self.widths)+4*len(self.widths)+8))
        self.focused=False;self.hitboxes=[];self.last_height=38
        self.trace=variable.trace_add('write',lambda *args:self.draw())
        self.bind('<Configure>',lambda e:self.draw())
        self.bind('<FocusIn>',lambda e:self.focus_change(True))
        self.bind('<FocusOut>',lambda e:self.focus_change(False))
        self.bind('<Button-1>',self.press)
        for key,delta in (('<Left>',-1),('<Up>',-1),('<Right>',1),('<Down>',1)):
            self.bind(key,lambda e,d=delta:self.step(d))
        self.bind('<Home>',lambda e:self.choose(0))
        self.bind('<End>',lambda e:self.choose(len(self.options)-1))
        self.bind('<space>',lambda e:self.step(1))
        self.bind('<Return>',lambda e:self.step(1))
        self.bind('<Destroy>',self.cleanup,add='+')
    def cleanup(self,event):
        if event.widget is self:
            try:self.variable.trace_remove('write',self.trace)
            except tk.TclError:pass
    def focus_change(self,value):self.focused=value;self.draw()
    def choose(self,index):
        if 0<=index<len(self.options):
            value=self.options[index][0]
            if self.variable.get()!=value:
                self.variable.set(value);self.command()
        return 'break'
    def step(self,delta):
        current=next((i for i,(v,_) in enumerate(self.options) if v==self.variable.get()),0)
        if self.options:self.choose((current+delta)%len(self.options))
        return 'break'
    def press(self,event):
        self.focus_set()
        for i,x,y,w,h in self.hitboxes:
            if x<=event.x<x+w and y<=event.y<y+h:return self.choose(i)
        return 'break'
    def draw(self):
        self.delete('all');self.hitboxes=[]
        width=self.winfo_width()
        if width<12:return
        p=self.p;rows=output_tab_rows(self.widths,width-12)
        height=max(38,40*len(rows)-2)
        if height!=self.last_height:
            self.last_height=height;self.configure(height=height)
        selected=self.variable.get()
        for r,row in enumerate(rows):
            y=r*40+2;right=sum(w for _,w in row)+4*(len(row)-1)+10
            rounded(self,2,y,right,y+34,8,fill=p['raised'],outline=p['accent'] if self.focused else p['edge'],width=1)
            x=6
            for i,w in row:
                value,label=self.options[i];active=value==selected
                if active:rounded(self,x,y+3,x+w,y+31,7,fill=p['active'],outline='')
                fg=p['white'] if active else p['ink']
                if value in self.icons:draw_toolbar_icon(self,self.icons[value],x+w/2,y+17,fg,size=20)
                else:self.create_text(x+w/2,y+17,text=ellipsis(label,self.f,w-12),font=self.f,fill=fg)
                self.hitboxes.append((i,x,y,w,34));x+=w+4


class PlanBrowser(tk.Frame):
    """Large, readable service-plan rows; compatible with existing selection API."""
    def __init__(self,parent,app):
        self.app=app;self.p=app.ui_palette;p=self.p
        super().__init__(parent,bg=p['panel'])
        self.items=[];self.selected=None;self.pending=None;self.row_height=56;self.child_height=44
        self.drag_origin=None;self.drag_start=None;self.dragging=False;self.drop_slot=None;self.drag_pointer=None;self.drag_scroll=None;self.double_pending=False
        self.title_font=tkfont.Font(root=self,family='TkDefaultFont',size=11,weight='bold')
        self.meta_font=tkfont.Font(root=self,family='TkDefaultFont',size=9)
        self.canvas=tk.Canvas(self,bg=p['panel'],highlightthickness=0,takefocus=True,width=210,height=160,yscrollincrement=28)
        sb=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        sb.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.bind('<Configure>',lambda e:self.schedule())
        self.canvas.bind('<Button-1>',self.click)
        self.canvas.bind('<Double-Button-1>',self.double)
        self.canvas.bind('<B1-Motion>',self.drag_motion)
        self.canvas.bind('<ButtonRelease-1>',self.drop)
        self.canvas.bind('<Escape>',self.cancel_drag)
        self.canvas.bind('<Destroy>',self.cancel_drag)
        self.canvas.bind('<Up>',lambda e:self.step(-1));self.canvas.bind('<Down>',lambda e:self.step(1))
        self.canvas.bind('<Return>',lambda e:self.app.go())
        self.canvas.bind('<MouseWheel>',self.wheel)
        self.canvas.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-2,'units'))
        self.canvas.bind('<Button-5>',lambda e:self.canvas.yview_scroll(2,'units'))
    def delete(self,*a):
        self.cancel_drag();self.items.clear();self.selected=None;self.canvas.yview_moveto(0);self.schedule()
    def insert(self,index,text):
        if index=='end':self.items.append(text)
        else:self.items.insert(int(index),text)
        self.schedule()
    def curselection(self):return () if self.selected is None else (self.selected,)
    def selection_set(self,index,*a):
        i=int(index)
        if 0<=i<len(self.items):self.selected=i;self.schedule()
    def selection_clear(self,*a):self.selected=None;self.schedule()
    def base_height(self,row):
        base=36 if row.get('kind')=='heading' and row.get('churchtools_section') is True and not row.get('project') else self.row_height
        return base+(PLAYBACK_BADGE_HEIGHT if playback_track(row) else 0)+(24 if self.app.row_output_hint(row) else 0)
    def row_offsets(self):
        offsets=[0]
        for row in self.app.rows[:len(self.items)]:
            children=child_rows(row) if row.get('kind')=='combination' else []
            offsets.append(offsets[-1]+self.base_height(row)+len(children)*self.child_height+(5 if children else 0))
        return offsets
    def row_at(self,y):
        offsets=self.row_offsets()
        return bisect_right(offsets,y)-1
    def see(self,index):
        offsets=self.row_offsets();i=int(index)
        if not 0<=i<len(offsets)-1:return
        top,end=offsets[i:i+2]
        total=max(1,offsets[-1]+4,self.canvas.winfo_height())
        self.canvas.configure(scrollregion=(0,0,self.canvas.winfo_width(),total))
        pos=self.canvas.canvasy(0);h=self.canvas.winfo_height()
        if top<pos:self.canvas.yview_moveto(top/total)
        elif end>pos+h:self.canvas.yview_moveto(max(0,(end-h)/total))
    def schedule(self):
        if self.pending is None:self.pending=self.after_idle(self.run_scheduled_render)
    def run_scheduled_render(self):
        self.pending=None
        self.render()
    def cancel_render(self,event=None):
        if self.pending is not None:
            self.after_cancel(self.pending);self.pending=None
    def wheel(self,e):
        if e.delta:self.canvas.yview_scroll(-max(1,abs(e.delta)//120)*(1 if e.delta>0 else -1),'units')
        return 'break'
    def choose(self,i):
        if not 0<=i<len(self.items):return False
        self.selection_set(i);self.see(i);self.event_generate('<<ListboxSelect>>');return True
    def click(self,e):
        self.cancel_drag();self.canvas.focus_set()
        i=self.row_at(self.canvas.canvasy(e.y))
        if self.choose(i):
            self.drag_origin=self.app.rows[i]
            self.drag_start=(e.x,e.y)
        return 'break'
    def double(self,e):
        self.click(e);self.double_pending=self.drag_origin is not None
        return 'break'
    def source_index(self):
        return next((i for i,row in enumerate(self.app.rows) if row is self.drag_origin),None)
    def update_drop(self):
        i=self.source_index()
        if i is None or self.drag_pointer is None:self.drop_slot=None;return
        x,y=self.drag_pointer
        if not -24<=x<=self.canvas.winfo_width()+24:self.drop_slot=None;self.schedule();return
        pos=self.canvas.canvasy(max(0,min(self.canvas.winfo_height(),y)))
        offsets=self.row_offsets();i_at=self.row_at(pos)
        if i_at>=len(offsets)-1:slot=len(offsets)-1
        elif i_at<0:slot=0
        else:slot=i_at+(pos>=(offsets[i_at]+offsets[i_at+1])/2)
        self.drop_slot=drag_boundary(self.app.rows,i,slot)
        self.schedule()
    def scroll_drag(self):
        self.drag_scroll=None
        if not self.dragging or self.drag_pointer is None:return
        x,y=self.drag_pointer;h=self.canvas.winfo_height()
        if 0<=x<=self.canvas.winfo_width():
            if y<24:self.canvas.yview_scroll(-1,'units')
            elif y>h-24:self.canvas.yview_scroll(1,'units')
        self.update_drop()
        self.drag_scroll=self.after(75,self.scroll_drag)
    def drag_motion(self,e):
        if self.drag_origin is None or self.drag_start is None:return 'break'
        if not self.dragging:
            if max(abs(e.x-self.drag_start[0]),abs(e.y-self.drag_start[1]))<6:return 'break'
            self.dragging=True;self.double_pending=False;self.canvas.configure(cursor='fleur')
        self.drag_pointer=(e.x,e.y);self.update_drop()
        if self.drag_scroll is None:self.drag_scroll=self.after(75,self.scroll_drag)
        return 'break'
    def drop(self,e):
        if self.dragging:
            self.drag_pointer=(e.x,e.y);self.update_drop()
            i=self.source_index();slot=self.drop_slot
            inside=0<=e.x<=self.canvas.winfo_width() and 0<=e.y<=self.canvas.winfo_height()
            self.cancel_drag()
            if inside and i is not None and slot is not None:self.app.guarded(lambda:self.app.drag_move(i,slot))
        else:
            activate=self.double_pending and self.drag_origin is not None
            self.cancel_drag()
            if activate:self.app.go()
        return 'break'
    def cancel_drag(self,e=None):
        if self.drag_scroll is not None:
            self.after_cancel(self.drag_scroll);self.drag_scroll=None
        self.drag_origin=None;self.drag_start=None;self.dragging=False;self.drop_slot=None;self.drag_pointer=None;self.double_pending=False
        if getattr(e,'type',None)==tk.EventType.Destroy:
            self.cancel_render()
            return 'break'
        if self.canvas.winfo_exists():
            self.canvas.configure(cursor='');self.schedule()
        return 'break'
    def step(self,d):
        if self.items:self.choose(max(0,min(len(self.items)-1,(self.selected if self.selected is not None else 0)+d)))
        return 'break'
    def render(self):
        # Do not leave an orphaned idle callback after an immediate render.
        self.cancel_render();c=self.canvas;c.delete('all');w=c.winfo_width();p=self.p
        if w<35:return
        offsets=self.row_offsets()
        c.configure(scrollregion=(0,0,w,max(c.winfo_height(),offsets[-1]+4)))
        if not self.items:
            c.create_text(w/2,50,text='Noch kein Ablauf',fill=p['muted'],font=self.meta_font)
            if getattr(self,'external_drop_slot',None) is not None:
                c.create_rectangle(5,5,w-5,max(60,c.winfo_height()-5),outline=p['accent'],width=3,dash=(5,3))
            return
        names={'song':'Lied','bible_reference':'Bibel','camera':'Kamera','note':'Text','image':'Bild','countdown':'Timer','media':'Medium','combination':'Kombination','presentation':'Folienbilder','native_presentation':'PowerPoint · Original','template':'Vorlage'}
        grouped=False
        for i,row in enumerate(self.app.rows[:len(self.items)]):
            y=offsets[i];height=offsets[i+1]-y;selected=self.selected==i;hint=self.app.row_output_hint(row)
            combination=row.get('kind')=='combination'
            children=child_rows(row) if combination else []
            main_height=self.base_height(row)
            track=playback_track(row)
            def draw_hint(left):
                if not hint or w-left<24:return
                label=ellipsis(hint,self.meta_font,max(0,w-left-27))
                if not label:return
                right=min(w-8,left+self.meta_font.measure(label)+14)
                hint_y=y+59+(PLAYBACK_BADGE_HEIGHT if track else 0)
                rounded(c,left,hint_y-10,right,hint_y+11,5,fill=p['danger'],outline=p['red'],width=1)
                c.create_text(left+7,hint_y,text=label,anchor='w',fill=p['red'],font=self.meta_font)
            if row.get('kind')=='heading':
                section=row.get('churchtools_section') is True and not row.get('project')
                grouped=row.get('churchtools_section') is not False or grouped
                bg,fg=heading_colors(p,row)
                rounded(c,2,y+4,w-3,y+height-4,9,fill=bg,outline=p['accent'] if selected else bg,width=3 if selected else 1)
                c.create_text(13,y+(18 if section else 20),text=ellipsis(row.get('title',''),self.title_font,max(0,w-46)),anchor='w',fill=fg,font=self.title_font)
                if not section:c.create_text(13,y+38,text='Überschrift · Folie' if row.get('project') else 'Programmpunkt · nur Ablauf' if row.get('churchtools_section') is False else 'Überschrift · nur Ablauf',anchor='w',fill=fg,font=self.meta_font)
                for dx in (0,5):
                    for dy in (-5,0,5):c.create_oval(w-18+dx,y+(17 if section else 28)+dy,w-16+dx,y+(19 if section else 30)+dy,fill=fg,outline='')
                draw_hint(13)
                continue
            indent=22 if grouped else 0
            error=row.get('kind')=='song' and not row.get('song')
            if grouped:
                c.create_line(14,y,14,y+height,fill=p['edge'],width=1)
                c.create_line(14,y+18,23,y+18,fill=p['edge'],width=1)
            bg,fg,edge,outline=plan_row_colors(p,row.get('kind'),selected,error)
            if bg is not None:
                rounded(c,2+indent,y+2,w-3,y+height-3,10,fill=bg,outline=outline,width=3 if selected else 2 if error else 1,tags=(f'plan-row-{i}','plan-background'))
                rounded(c,4+indent,y+10,8+indent,y+main_height-9,2,fill=edge,outline='')
            c.create_text(15+indent,y+17,text='!' if error else f'{i+1:02d}',anchor='w',fill=fg if bg is not None else p['muted'],font=self.meta_font)
            c.create_text(40+indent,y+17,text=ellipsis(row.get('title',''),self.title_font,max(0,w-68-indent)),anchor='w',fill=fg,font=self.title_font)
            desc=names.get(row.get('kind'),'Eintrag')
            if row.get('kind')=='song' and row.get('song_background'):desc='Lied · Hintergrundbild'
            if row.get('kind')=='song' and (row.get('image_direction') or row.get('image_direction_outputs')):desc='Lied · Bildregie aktiv'
            if row.get('kind')=='media':desc='Audio' if row.get('media_type')=='audio' else 'Video' if row.get('media_type')=='video' else desc
            if error:desc='Lied · .sng fehlt / ungültig'
            elif row.get('warning'):desc+=' · Hinweis'
            elif row.get('kind')=='combination':desc+=' · '+{'split':'Split-Screen','pip':'Bild-in-Bild','overlay':'Textoverlay'}.get(row.get('layout'),'Layout')
            if error:
                draw_song_error_label(c,40+indent,y+37,max(0,w-68-indent),self.meta_font)
            elif row.get('kind')=='song' and (row.get('image_direction') or row.get('image_direction_outputs')) and not row.get('warning'):
                left=40+indent
                c.create_text(left,y+37,text='Lied',anchor='w',fill=fg,font=self.meta_font)
                left+=self.meta_font.measure('Lied')+12
                label=ellipsis('Bildregie aktiv',self.meta_font,max(0,w-left-38))
                if label:
                    right=left+self.meta_font.measure(label)+12
                    rounded(c,left-3,y+27,right,y+47,5,fill='#086C73',outline='')
                    c.create_text(left+3,y+37,text=label,anchor='w',fill='#FFFFFF',font=self.meta_font)
            else:
                c.create_text(40+indent,y+37,text=ellipsis(desc,self.meta_font,max(0,w-68-indent)),anchor='w',fill=p['red'] if error or row.get('warning') else fg if combination or row.get('kind') in p['plan_colors'] else p['muted'],font=self.meta_font)
            if track:draw_playback_label(c,40+indent,y+59,max(0,w-48-indent),self.meta_font,track,fg)
            draw_hint(40+indent)
            if children:
                left=18+indent
                c.create_line(left,y+main_height-3,left,y+main_height+(len(children)-.5)*self.child_height,fill=p['combo_edge'],width=1)
                for j,child in enumerate(children):
                    cy=y+main_height+j*self.child_height
                    c.create_line(left,cy+22,left+10,cy+22,fill=p['combo_edge'])
                    if w>left+35:
                        child_error=child.get('kind')=='song' and not child.get('song')
                        child_bg,child_fg,child_edge,child_outline=plan_row_colors(p,child.get('kind'),error=child_error)
                        rounded(c,left+10,cy+2,w-9,cy+self.child_height-3,6,fill=child_bg or p['panel'],outline=child_outline if child_error else '',width=2 if child_error else 1)
                        c.create_text(left+18,cy+14,text=ellipsis(position_label(self.app.rows,child,row),self.title_font,max(0,w-left-35)),anchor='w',fill=child_fg,font=self.title_font)
                        if child_error:
                            draw_song_error_label(c,left+18,cy+31,max(0,w-left-35),self.meta_font)
                        else:
                            c.create_text(left+18,cy+31,text=ellipsis(names.get(child.get('kind'),'Eintrag')+' · '+('Enthalten' if row.get('grouped') else 'Kopie'),self.meta_font,max(0,w-left-35)),anchor='w',fill=child_fg if child_bg else p['muted'],font=self.meta_font)
            for dx in (0,5):
                for dy in (-5,0,5):c.create_oval(w-18+dx,y+28+dy,w-16+dx,y+30+dy,fill=fg if (row.get('kind') in p.get('plan_custom',{}) or row.get('kind')=='native_presentation' and 'presentation' in p.get('plan_custom',{})) else p['muted'],outline='')
        external=getattr(self,'external_drop_slot',None)
        if external is not None and 0<=external<len(offsets):
            y=offsets[external]+2
            c.create_line(5,y,w-5,y,fill=p['accent'],width=3)
            c.create_oval(2,y-4,10,y+4,fill=p['accent'],outline='')
        if self.dragging:
            source=self.source_index()
            if source is not None:
                end=group_end(self.app.rows,source) if self.app.rows[source].get('kind')=='heading' else source+1
                c.create_rectangle(2,offsets[source]+2,w-3,offsets[end]-2,outline=p['accent'],dash=(4,3),width=2)
            if self.drop_slot is not None:
                y=offsets[self.drop_slot]
                c.create_line(5,y+2,w-5,y+2,fill=p['accent'],width=3)
                c.create_oval(2,y-2,10,y+6,fill=p['accent'],outline='')
