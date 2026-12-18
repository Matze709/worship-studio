"""Per-output clock overlay, in normalized screen coordinates."""
import math
import re
from datetime import datetime

DEFAULT_CLOCK={'enabled':False,'x':0.87,'y':0.08,'size':42,'color':'#FFFFFF','background':False,'seconds':False,'auto_open':False,'background_version':1}
def clock_layout(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    result=dict(DEFAULT_CLOCK)
    for k in ('enabled','background','seconds','auto_open'):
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
    return tuple(layout[k] for k in ('x','y','size','color','background','seconds'))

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
    text=(now or datetime.now()).strftime('%H:%M:%S' if layout['seconds'] else '%H:%M')
    size=max(5,round(layout['size']*min(w/960,h/540)))
    font=tkfont.Font(root=canvas,family='TkDefaultFont',size=-size,weight='bold')
    pad=max(2,round(size*.18))
    while font.measure(text)+2*pad>w and size>5:
        size-=1; font.configure(size=-size);pad=max(2,round(size*.18))
    tw=font.measure(text)+2*pad;th=font.metrics('linespace')+2*pad
    cx,cy=clock_position(layout,rect,tw,th)
    if layout['background']:
        canvas.create_rectangle(cx-tw/2,cy-th/2,cx+tw/2,cy+th/2,fill='#000000',outline='',tags=('output-clock',))
    canvas.create_text(cx,cy,text=text,font=font,fill=layout['color'],tags=('output-clock',))
    canvas._output_clock_font=font
    canvas.tag_raise('output-clock')

DEFAULT_NEXT_SLIDE={'enabled':True,'x':0.5,'y':0.86,'size':20,'color':'#FFFFFF','background':False,'background_color':'#263F4B','full_text':False}

def next_slide_layout(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    result=dict(DEFAULT_NEXT_SLIDE)
    for k in ('enabled','background','full_text'):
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

def next_slide_payload(slides,index,layout):
    if not 0<=index<len(slides)-1:return ''
    head,body=slides[index+1]
    return {'heading':head,'body':body,'layout':next_slide_layout(layout)}

def next_slide_text(footer):
    if not isinstance(footer,dict) or not ('heading' in footer or 'body' in footer):return ''
    layout=next_slide_layout(footer.get('layout'))
    if not layout['enabled']:return ''
    heading='ALS NÄCHSTES'+(' · '+str(footer.get('heading')) if footer.get('heading') else '')
    body=str(footer.get('body') or '')
    if not layout['full_text']:body=next((line for line in body.splitlines() if line.strip()),'')
    return heading+('\n'+body if body else '')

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
    enabled=tk.BooleanVar(master=w);full=tk.BooleanVar(master=w);background=tk.BooleanVar(master=w)
    xpos=tk.DoubleVar(master=w);ypos=tk.DoubleVar(master=w);size=tk.DoubleVar(master=w)
    color=tk.StringVar(master=w);bgcolor=tk.StringVar(master=w)
    loading=[True]
    def values():
        return next_slide_layout(dict(enabled=enabled.get(),full_text=full.get(),background=background.get(),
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
        for var,k in ((enabled,'enabled'),(full,'full_text'),(background,'background'),(size,'size'),(color,'color'),(bgcolor,'background_color')):var.set(v[k])
        xpos.set(v['x']*100);ypos.set(v['y']*100)
        loading[0]=False;paint()
    ttk.Checkbutton(right,text='Nächste Liedfolie anzeigen',variable=enabled,command=paint).pack(anchor='w',pady=4)
    ttk.Label(right,text='TEXTUMFANG',style='DialogSection.TLabel').pack(anchor='w',pady=(12,4))
    ttk.Radiobutton(right,text='Nur erste Textzeile',variable=full,value=False,command=paint).pack(anchor='w')
    ttk.Radiobutton(right,text='Vollständiger Folientext',variable=full,value=True,command=paint).pack(anchor='w')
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
    ttk.Label(left,text='Nur bei Liedtext-Ausgaben und wenn eine weitere Folie folgt. Bilder und Schwarz bleiben unverändert.',style='DialogMuted.TLabel',wraplength=460).pack(anchor='w',pady=8)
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
    top=ttk.Frame(f);top.pack(fill='x',pady=(0,12))
    ttk.Label(top,text='AUSGABE',style='DialogSection.TLabel').pack(side='left',padx=(0,8))
    choice=ttk.Combobox(top,textvariable=selected,values=list(mapping),state='readonly',width=30);choice.pack(side='left')
    ttk.Button(top,text='Lied-Einstellungen …',command=lambda:app.song_settings_dialog(parent=w,tab='next')).pack(side='right',padx=(8,0))
    enabled=tk.BooleanVar(master=w);background=tk.BooleanVar(master=w);seconds=tk.BooleanVar(master=w);auto_open=tk.BooleanVar(master=w)
    xpos=tk.DoubleVar(master=w);ypos=tk.DoubleVar(master=w);size=tk.DoubleVar(master=w)
    color=tk.StringVar(master=w);loading=[False];current=[mapping[selected.get()]]
    body=ttk.Frame(f);body.pack(fill='both',expand=True)
    left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True,padx=(0,16))
    right=ttk.Frame(body);right.pack(side='right',fill='y')
    ttk.Label(left,text='LAYOUTVORSCHAU · UHR MIT DER MAUS VERSCHIEBEN',style='DialogSection.TLabel').pack(anchor='w')
    canvas=tk.Canvas(left,width=490,height=300,bg='#111820',highlightthickness=0)
    canvas.pack(fill='both',expand=True,pady=(8,0))
    sample=tk.BooleanVar(master=w,value=True)
    ttk.Checkbutton(left,text='Beispielinhalt anzeigen',variable=sample,command=lambda:paint()).pack(anchor='w',pady=6)
    ttk.Checkbutton(right,text='Uhrzeit immer anzeigen',variable=enabled,command=lambda:change()).pack(anchor='w',pady=4)
    ttk.Checkbutton(right,text='Sekunden anzeigen',variable=seconds,command=lambda:change()).pack(anchor='w',pady=4)
    ttk.Checkbutton(right,text='Schwarzen Hintergrund optional einblenden',variable=background,command=lambda:change()).pack(anchor='w',pady=4)
    ttk.Checkbutton(right,text='Beim Programmstart öffnen*',variable=auto_open,command=lambda:change()).pack(anchor='w',pady=4)
    for label,var,lo,hi in [('Horizontal',xpos,0,100),('Vertikal',ypos,0,100),('Schriftgröße',size,12,180)]:
        row=ttk.Frame(right);row.pack(fill='x',pady=(8,0))
        ttk.Label(row,text=label).pack(side='left')
        value=tk.StringVar(master=w)
        def update_label(*args,var=var,value=value,label=label):
            value.set(str(round(var.get()))+(' %' if label!='Schriftgröße' else ''))
        var.trace_add('write',update_label);update_label()
        ttk.Label(row,textvariable=value).pack(side='right')
        ttk.Scale(right,from_=lo,to=hi,variable=var,command=lambda _v:change()).pack(fill='x')
    def pick_color():
        _,chosen=colorchooser.askcolor(color=color.get(),parent=w,title='Uhrfarbe')
        if chosen:color.set(chosen);change()
    ttk.Button(right,text='Schriftfarbe wählen …',command=pick_color).pack(fill='x',pady=(12,3))
    ttk.Label(right,textvariable=color).pack(anchor='w')
    ttk.Label(right,text='* Nur bereits zugeordnete, angeschlossene externe Bildschirme. Manuelle Fenster bleiben geschlossen.',style='DialogMuted.TLabel',wraplength=230,justify='left').pack(anchor='w',pady=12)
    def values():
        return clock_layout(dict(enabled=enabled.get(),background=background.get(),seconds=seconds.get(),auto_open=auto_open.get(),
            x=xpos.get()/100,y=ypos.get()/100,size=size.get(),color=color.get()))
    def paint(event=None):
        canvas.delete('all')
        screen,rect=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(current[0]))
        sx,sy,sw,sh=screen
        canvas.create_rectangle(sx,sy,sx+sw,sy+sh,fill='#07070b',outline='')
        x,y,cw,ch=rect
        if cw<10 or ch<10:return
        canvas.create_rectangle(x,y,x+cw,y+ch,fill=app.bg.get() if sample.get() else '#000000',outline='#344951')
        if sample.get():canvas.create_text(x+cw/2,y+ch/2,text='Beispiel · Präsentation',fill=app.fg.get(),font=('TkDefaultFont',max(9,int(cw/32))),width=cw*.85)
        draw_clock(canvas,values(),rect)
    def change():
        if loading[0]:return
        drafts[current[0]]=values();paint()
    def load(identifier):
        loading[0]=True
        current[0]=identifier;v=drafts[identifier]
        for var,k in ((enabled,'enabled'),(background,'background'),(seconds,'seconds'),(auto_open,'auto_open'),(size,'size'),(color,'color')):var.set(v[k])
        xpos.set(v['x']*100);ypos.set(v['y']*100)
        loading[0]=False;paint()
    def switch(event=None):
        change();load(mapping[selected.get()])
    def drag(event):
        if not enabled.get():return
        _,(x,y,cw,ch)=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(current[0]))
        if cw<=0 or ch<=0:return
        xpos.set(max(0,min(100,100*(event.x-x)/cw)));ypos.set(max(0,min(100,100*(event.y-y)/ch)));change()
    def reset():
        drafts[current[0]]=dict(DEFAULT_CLOCK);load(current[0])
    def save():
        change()
        app.save_output_layouts(drafts)
        w.destroy()
    canvas.bind('<Configure>',paint);canvas.bind('<Button-1>',drag);canvas.bind('<B1-Motion>',drag)
    choice.bind('<<ComboboxSelected>>',switch)
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(12,0))
    ttk.Button(footer,text='Zurücksetzen',command=reset).pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    load(current[0])
    def tick():
        if w.winfo_exists():paint();w.after(1000,tick)
    w.after(1000,tick)
