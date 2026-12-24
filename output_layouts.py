"""Per-output clock overlay, in normalized screen coordinates."""
import math
import re
from datetime import datetime

DEFAULT_CLOCK={'enabled':False,'x':0.87,'y':0.08,'size':42,'color':'#FFFFFF','background':False,'auto_open':False,'background_version':1}
def clock_layout(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    result=dict(DEFAULT_CLOCK)
    for k in ('enabled','background','auto_open'):
        result[k]=raw.get(k,result[k]) is True
    for k in ('x','y','size'):
        try:
            v=float(raw.get(k,result[k]))
            if not math.isfinite(v):continue
            result[k]=max(12,min(180,int(v))) if k=='size' else max(0.,min(1.,v))
        except (ValueError,TypeError,OverflowError):pass
    color=raw.get('color')
    if isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',color):result['color']=color
    return result

def clock_layouts(cfg,ids):
    raw=cfg.get('output_layouts',{})
    raw=raw if isinstance(raw,dict) else {}
    layouts={}
    for n in ids:
        saved=raw.get(n)
        if isinstance(saved,dict) and saved.get('background_version')!=1:
            # Previous versions defaulted to an opaque black rectangle.
            # Switch those layouts to transparent once, preserving other settings.
            saved=dict(saved,background=False)
        layouts[n]=clock_layout(saved)
    return layouts

def clock_visual_signature(raw):
    layout=clock_layout(raw)
    if not layout['enabled']:return None
    return tuple(layout[k] for k in ('x','y','size','color','background'))

def clock_position(layout,rect,width,height):
    x,y,w,h=rect
    half_w=min(w/2,width/2);half_h=min(h/2,height/2)
    return (min(x+w-half_w,max(x+half_w,x+w*layout['x'])),
            min(y+h-half_h,max(y+half_h,y+h*layout['y'])))

def draw_clock(canvas,layout,rect,now=None):
    """Draw after all slide elements; update only the tagged clock each second."""
    from tkinter import font as tkfont
    canvas.delete('output-clock')
    if not layout['enabled']:return
    x,y,w,h=rect
    if w<10 or h<10:return
    text=(now or datetime.now()).strftime('%H:%M')
    size=max(5,round(layout['size']*min(w/960,h/540)))
    font=tkfont.Font(root=canvas,family='TkDefaultFont',size=-size,weight='bold')
    pad=max(2,round(size*.18))
    while font.measure(text)+2*pad>w and size>5:
        size-=1; font.configure(size=-size);pad=max(2,round(size*.18))
    tw=font.measure(text)+2*pad;th=font.metrics('linespace')+2*pad
    cx,cy=clock_position(layout,rect,tw,th)
    bounds=(cx-tw/2,cy-th/2,cx+tw/2,cy+th/2)
    if layout['background']:
        canvas.create_rectangle(*bounds,fill='#000000',outline='',tags=('output-clock',))
    canvas.create_text(cx,cy,text=text,font=font,fill=layout['color'],tags=('output-clock',))
    canvas._output_clock_font=font
    canvas.tag_raise('output-clock')
    return bounds

CLOCK_FONT_SIZES=(12,14,16,18,20,22,24,26,28,30,32,36,40,42,44,48,54,60,66,72,80,90,96,108,120,144,160,180)

def clock_size_options(size):
    return sorted(set(CLOCK_FONT_SIZES)|{clock_layout({'size':size})['size']})

def parse_clock_size(value):
    value=str(value).strip()
    if not re.fullmatch(r'[0-9]{1,3}',value) or not 12<=int(value)<=180:
        raise ValueError('Bitte eine Schriftgröße von 12 bis 180 px eingeben.')
    return int(value)

def draw_clock_editor(canvas,layout,rect,now=None):
    """The selection outline belongs exclusively to the layout editor."""
    canvas.delete('clock-editor-frame')
    bounds=draw_clock(canvas,layout,rect,now)
    if bounds is not None:
        canvas.create_rectangle(*bounds,fill='',outline='#16C6C9',width=2,dash=(5,3),tags=('clock-editor-frame',))
    return bounds

def clock_drag_offset(bounds,px,py):
    if bounds is None:return None
    x1,y1,x2,y2=bounds
    if not x1-2<=px<=x2+2 or not y1-2<=py<=y2+2:return None
    return px-(x1+x2)/2,py-(y1+y2)/2

def clock_drag_position(rect,bounds,offset,px,py):
    if bounds is None or offset is None:return None
    x,y,w,h=rect
    if w<10 or h<10:return None
    cx,cy=clock_position({'x':(px-offset[0]-x)/w,'y':(py-offset[1]-y)/h},
                         rect,bounds[2]-bounds[0],bounds[3]-bounds[1])
    return (cx-x)/w,(cy-y)/h

DEFAULT_NEXT_SLIDE={'enabled':True,'x':0.5,'y':0.86,'size':20,'color':'#FFFFFF','background':False,'background_color':'#263F4B'}

def next_slide_layout(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    result=dict(DEFAULT_NEXT_SLIDE)
    for k in ('enabled','background'):
        result[k]=raw.get(k,result[k]) is True
    for k in ('x','y','size'):
        try:
            v=float(raw.get(k,result[k]))
            if not math.isfinite(v):continue
            result[k]=max(12,min(90,int(v))) if k=='size' else max(0.,min(1.,v))
        except (ValueError,TypeError,OverflowError):pass
    for k in ('color','background_color'):
        v=raw.get(k)
        if isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v):result[k]=v
    return result

def _first_preview_line(body):
    """Use only the first non-empty lyric line, never a section label."""
    return next((line.strip() for line in str(body or '').splitlines() if line.strip()),'')

def next_slide_payload(slides,index,layout):
    if not 0<=index<len(slides)-1:return ''
    text=_first_preview_line(slides[index+1][1])
    if not text:return ''
    return {'body':text,'layout':next_slide_layout(layout)}

def next_slide_text(footer):
    if not isinstance(footer,dict) or not next_slide_layout(footer.get('layout'))['enabled']:return ''
    # Older saved layouts/payloads may still contain full_text and heading.
    # Neither affects the new, deliberately single-line preview.
    return _first_preview_line(footer.get('body'))

def open_next_slide_dialog(app,parent=None):
    import tkinter as tk
    from tkinter import ttk,colorchooser
    from slide_layout import output_preview_rects,draw_text_region
    w=app.dialog_window('Nächste Liedfolie','Eine gemeinsame Vorschau für alle Ausgaben mit Liedtext.',(960,690),parent=parent)
    w.minsize(720,550)
    f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
    ttk.Label(f,text='GILT FÜR ALLE BILDSCHIRME',style='DialogSection.TLabel').pack(anchor='w',pady=(0,12))
    body=ttk.Frame(f);body.pack(fill='both',expand=True)
    left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True,padx=(0,16))
    right=ttk.Frame(body);right.pack(side='right',fill='y')
    ttk.Label(left,text='VORSCHAU · MIT DER MAUS VERSCHIEBEN',style='DialogSection.TLabel').pack(anchor='w')
    canvas=tk.Canvas(left,width=490,height=300,bg='#111820',highlightthickness=0)
    canvas.pack(fill='both',expand=True,pady=(8,0))
    enabled=tk.BooleanVar(master=w);background=tk.BooleanVar(master=w)
    xpos=tk.DoubleVar(master=w);ypos=tk.DoubleVar(master=w);size=tk.DoubleVar(master=w)
    color=tk.StringVar(master=w);bgcolor=tk.StringVar(master=w)
    loading=[True]
    def values():
        return next_slide_layout(dict(enabled=enabled.get(),background=background.get(),
            x=xpos.get()/100,y=ypos.get()/100,size=size.get(),color=color.get(),background_color=bgcolor.get()))
    def paint(event=None):
        if loading[0]:return
        canvas.delete('all')
        screen,rect=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(app.monitor_output))
        sx,sy,sw,sh=screen;canvas.create_rectangle(sx,sy,sx+sw,sy+sh,fill='#07070b',outline='')
        x,y,cw,ch=rect
        if cw<10 or ch<10:return
        footer=next_slide_payload([('Vers 1','Aktueller Liedtext'),('Vers 2','Erste Zeile der nächsten Folie\nZweite Zeile der nächsten Folie')],0,values())
        payload=('Vers 1','Aktueller Liedtext\nZweite Zeile',app.bg.get(),app.fg.get(),app.font.get(),48,'song',footer)
        canvas.preview_fonts=draw_text_region(canvas,payload,x,y,cw,ch,cw/960)
        draw_clock(canvas,app.output_clock_layout(app.monitor_output),rect)
    def load(raw):
        loading[0]=True
        v=next_slide_layout(raw)
        for var,k in ((enabled,'enabled'),(background,'background'),(size,'size'),(color,'color'),(bgcolor,'background_color')):var.set(v[k])
        xpos.set(v['x']*100);ypos.set(v['y']*100)
        loading[0]=False;paint()
    ttk.Checkbutton(right,text='Vorschau der nächsten Folie anzeigen',variable=enabled,command=paint).pack(anchor='w',pady=4)
    for label,var,lo,hi in [('Horizontal',xpos,0,100),('Vertikal',ypos,0,100),('Schriftgröße',size,12,90)]:
        row=ttk.Frame(right);row.pack(fill='x',pady=(8,0))
        ttk.Label(row,text=label).pack(side='left')
        value=tk.StringVar(master=w)
        def update_label(*args,var=var,value=value,label=label):
            value.set(str(round(var.get()))+(' %' if label!='Schriftgröße' else ''))
        var.trace_add('write',update_label);update_label()
        ttk.Label(row,textvariable=value).pack(side='right')
        ttk.Scale(right,from_=lo,to=hi,variable=var,command=lambda _v:paint()).pack(fill='x')
    def pick(var,title):
        _,chosen=colorchooser.askcolor(color=var.get(),parent=w,title=title)
        if chosen:var.set(chosen);paint()
    ttk.Button(right,text='Schriftfarbe wählen …',command=lambda:pick(color,'Schriftfarbe')).pack(fill='x',pady=(10,3))
    ttk.Checkbutton(right,text='Farbigen Hintergrund anzeigen',variable=background,command=paint).pack(anchor='w',pady=4)
    ttk.Button(right,text='Hintergrundfarbe wählen …',command=lambda:pick(bgcolor,'Hintergrundfarbe')).pack(fill='x')
    ttk.Label(left,text='Die Vorschau zeigt nur die erste Textzeile der nächsten Liedfolie. Bilder und Schwarz bleiben unverändert.',style='DialogMuted.TLabel',wraplength=460).pack(anchor='w',pady=8)
    def drag(event):
        if not enabled.get():return
        _,(x,y,cw,ch)=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(app.monitor_output))
        if cw<=0 or ch<=0:return
        xpos.set(max(0,min(100,100*(event.x-x)/cw)));ypos.set(max(0,min(100,100*(event.y-y)/ch)));paint()
    canvas.bind('<Configure>',paint);canvas.bind('<Button-1>',drag);canvas.bind('<B1-Motion>',drag)
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(12,0))
    ttk.Button(footer,text='Zurücksetzen',command=lambda:load(DEFAULT_NEXT_SLIDE)).pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    def save():
        app.save_next_slide_layout(values());w.destroy()
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    load(app.cfg.get('next_slide_layout'))

def open_clock_layout_dialog(app):
    import tkinter as tk
    from tkinter import ttk, colorchooser
    from slide_layout import output_preview_rects
    w=app.dialog_window('Bildschirmlayout','Uhrzeit je Ausgabe gestalten. Lieddarstellung ist separat in Einstellungen > Lieder verfügbar.',(960,690))
    w.minsize(720,550)
    f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
    profiles=app.output_profiles
    drafts=clock_layouts(app.cfg,[p['id'] for p in profiles])
    selected=tk.StringVar(master=w,value=profiles[0]['name'])
    mapping={p['name']:p['id'] for p in profiles}
    names={p['id']:p['name'] for p in profiles}
    top=ttk.Frame(f);top.pack(fill='x',pady=(0,12))
    ttk.Label(top,text='AUSGABE',style='DialogSection.TLabel').pack(side='left',padx=(0,8))
    choice=ttk.Combobox(top,textvariable=selected,values=list(mapping),state='readonly',width=30);choice.pack(side='left')
    ttk.Button(top,text='Lied-Einstellungen …',command=lambda:app.song_settings_dialog(parent=w,tab='next')).pack(side='right',padx=(8,0))
    enabled=tk.BooleanVar(master=w);background=tk.BooleanVar(master=w);auto_open=tk.BooleanVar(master=w)
    size=tk.StringVar(master=w);color=tk.StringVar(master=w);error=tk.StringVar(master=w)
    loading=[False];current=[mapping[selected.get()]]
    position=[(0.,0.)];bounds=[None];viewport=[None];drag_offset=[None]
    body=ttk.Frame(f);body.pack(fill='both',expand=True)
    left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True,padx=(0,16))
    right=ttk.Frame(body);right.pack(side='right',fill='y')
    ttk.Label(left,text='LAYOUTVORSCHAU · UHR MIT DER MAUS VERSCHIEBEN',style='DialogSection.TLabel').pack(anchor='w')
    canvas=tk.Canvas(left,width=490,height=300,bg='#111820',highlightthickness=0)
    canvas.pack(fill='both',expand=True,pady=(8,0))
    ttk.Label(left,text='Der verschiebbare Rahmen ist nur hier sichtbar.',style='DialogMuted.TLabel').pack(anchor='w',pady=(6,0))
    sample=tk.BooleanVar(master=w,value=True)
    ttk.Checkbutton(left,text='Beispielinhalt anzeigen',variable=sample,command=lambda:paint()).pack(anchor='w',pady=6)
    ttk.Checkbutton(right,text='Uhrzeit immer anzeigen',variable=enabled,command=lambda:change()).pack(anchor='w',pady=4)
    ttk.Checkbutton(right,text='Schwarzen Hintergrund anzeigen',variable=background,command=lambda:change()).pack(anchor='w',pady=4)
    row=ttk.Frame(right);row.pack(fill='x',pady=(12,0))
    ttk.Label(row,text='Schriftgröße (px)').pack(side='left',padx=(0,8))
    size_choice=ttk.Combobox(row,textvariable=size,values=CLOCK_FONT_SIZES,state='normal',width=7)
    size_choice.pack(side='right')
    ttk.Label(right,textvariable=error,foreground='#B02D45',wraplength=230,justify='left').pack(anchor='w')
    def pick_color():
        _,chosen=colorchooser.askcolor(color=color.get(),parent=w,title='Uhrfarbe')
        if chosen:color.set(chosen);change()
    ttk.Button(right,text='Schriftfarbe wählen …',command=pick_color).pack(fill='x',pady=(8,3))
    ttk.Label(right,textvariable=color).pack(anchor='w')
    ttk.Checkbutton(right,text='Beim Programmstart öffnen*',variable=auto_open,command=lambda:change()).pack(anchor='w',pady=(16,4))
    ttk.Label(right,text='* Nur bereits zugeordnete, angeschlossene externe Bildschirme. Manuelle Fenster bleiben geschlossen.',style='DialogMuted.TLabel',wraplength=230,justify='left').pack(anchor='w',pady=(4,0))
    def values():
        return clock_layout(dict(enabled=enabled.get(),background=background.get(),auto_open=auto_open.get(),
            x=position[0][0],y=position[0][1],size=parse_clock_size(size.get()),color=color.get()))
    def paint(event=None):
        canvas.delete('all')
        bounds[0]=None
        screen,rect=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(current[0]))
        viewport[0]=rect
        sx,sy,sw,sh=screen
        canvas.create_rectangle(sx,sy,sx+sw,sy+sh,fill='#07070b',outline='')
        x,y,cw,ch=rect
        if cw<10 or ch<10:return
        canvas.create_rectangle(x,y,x+cw,y+ch,fill=app.bg.get() if sample.get() else '#000000',outline='#344951')
        if sample.get():canvas.create_text(x+cw/2,y+ch/2,text='Beispiel · Präsentation',fill=app.fg.get(),font=('TkDefaultFont',max(9,int(cw/32))),width=cw*.85)
        bounds[0]=draw_clock_editor(canvas,drafts[current[0]],rect)
    def change():
        if loading[0]:return True
        try:new=values()
        except ValueError as exc:
            error.set(str(exc));return False
        error.set('')
        drafts[current[0]]=new
        if not new['enabled']:drag_offset[0]=None
        paint()
        return True
    def load(identifier):
        loading[0]=True
        current[0]=identifier;v=drafts[identifier]
        for var,k in ((enabled,'enabled'),(background,'background'),(auto_open,'auto_open'),(size,'size'),(color,'color')):var.set(v[k])
        size_choice.configure(values=clock_size_options(v['size']))
        position[0]=(v['x'],v['y'])
        drag_offset[0]=None
        canvas.configure(cursor='')
        error.set('')
        loading[0]=False;paint()
    def switch(event=None):
        if not change():
            selected.set(names[current[0]]);size_choice.focus_set();return
        load(mapping[selected.get()])
    def hover(event):
        canvas.configure(cursor='fleur' if clock_drag_offset(bounds[0],event.x,event.y) is not None else '')
    def start_drag(event):
        if not enabled.get():return
        try:parse_clock_size(size.get())
        except ValueError:return
        drag_offset[0]=clock_drag_offset(bounds[0],event.x,event.y)
        if drag_offset[0] is not None:canvas.configure(cursor='fleur')
    def drag(event):
        if not enabled.get() or drag_offset[0] is None:return
        new=clock_drag_position(viewport[0],bounds[0],drag_offset[0],event.x,event.y)
        if new is not None:
            position[0]=new;change()
    def end_drag(event):
        drag_offset[0]=None;hover(event)
    def reset():
        drafts[current[0]]=dict(DEFAULT_CLOCK);load(current[0])
    def save():
        if not change():
            size_choice.focus_set();return
        app.save_output_layouts(drafts)
        w.destroy()
    size.trace_add('write',lambda *_:change())
    canvas.bind('<Configure>',paint)
    canvas.bind('<Motion>',hover)
    canvas.bind('<Leave>',lambda _:canvas.configure(cursor='') if drag_offset[0] is None else None)
    canvas.bind('<Button-1>',start_drag)
    canvas.bind('<B1-Motion>',drag)
    canvas.bind('<ButtonRelease-1>',end_drag)
    choice.bind('<<ComboboxSelected>>',switch)
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(12,0))
    ttk.Button(footer,text='Zurücksetzen',command=reset).pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    load(current[0])
    minute=[datetime.now().strftime('%H:%M')]
    job=[None]
    def tick():
        now=datetime.now().strftime('%H:%M')
        if now!=minute[0]:
            minute[0]=now;paint()
        job[0]=w.after(1000,tick)
    def cleanup(event):
        if event.widget==w and job[0] is not None:
            w.after_cancel(job[0]);job[0]=None
    w.bind('<Destroy>',cleanup,add='+')
    job[0]=w.after(1000,tick)
