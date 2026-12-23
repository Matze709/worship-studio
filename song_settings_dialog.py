"""Central song settings editor with draft scopes and real slide preview."""
import tkinter as tk
from tkinter import ttk, colorchooser, font as tkfont
import math
import re
from song_settings import (song_settings, resolve_song_style, style_diff, set_scope,
                           song_payload,scope_patch,set_section_scope,section_visible)
from slide_layout import output_preview_rects, draw_text_region
from output_layouts import draw_clock

DEMO_ROW={'kind':'song','title':'Beispiellied','song':{'metadata':{'Title':'Beispiellied','Author':'Beispielautor','CCLI':'Beispiel'}}}
DEMO_SLIDES=[('Vers 1','Erste Beispielzeile\nZweite Beispielzeile'),('Refrain','Nächste Textzeile\nNoch eine Beispielzeile'),('Vers 2','Letzte Beispielzeile')]


def open_song_settings_dialog(app,row=None,parent=None,tab='style'):
    title='Lied-Einstellungen' if row is None else 'Lied-Einstellungen · '+row.get('title','Lied')
    w=app.dialog_window(title,'Standardwerte und individuelle Ausgabeprofile. Änderungen wirken erst bei der nächsten Live-Ausgabe.',(1080,760),parent=parent)
    w.minsize(720,520)
    # The complete draft lives in this dialog; cancel never writes to the app.
    sample_row=DEMO_ROW;sample_slides=list(DEMO_SLIDES)
    if row is not None and row.get('song'):
        from importer import section_pages,section_key,normalize_song_sections
        try:
            data=normalize_song_sections(row['song']);parts={section_key(p['label']):p for p in data['sections']}
            actual=[(parts[section_key(k)]['label'],page) for k in data['order'] for page in section_pages(parts[section_key(k)]['text'])]
            if actual:sample_row=row;sample_slides=actual
        except (KeyError,TypeError,AttributeError,ValueError):pass
    draft=[song_settings(app.cfg.get('song_settings') if row is None else row.get('song_settings'))]
    profiles=list(app.output_profiles)
    ids={p['name']:p['id'] for p in profiles}
    scope_names={'Standard · alle Ausgaben':None,**{'Ausgabe: '+p['name']:p['id'] for p in profiles}}
    first_scope=next(iter(scope_names))
    scope_var=tk.StringVar(master=w,value=first_scope)
    preview_name=tk.StringVar(master=w,value=next((p['name'] for p in profiles if p['id']==app.monitor_output),profiles[0]['name']))
    current=[None];loading=[True];pending=[None];fields={};choices={}
    root=ttk.Frame(w,padding=(16,12));root.pack(fill='both',expand=True)
    top=ttk.Frame(root);top.pack(fill='x',pady=(0,8))
    ttk.Label(top,text='GELTUNGSBEREICH',style='DialogSection.TLabel').pack(side='left',padx=(0,8))
    scope=ttk.Combobox(top,textvariable=scope_var,values=list(scope_names),width=30,state='readonly');scope.pack(side='left')
    ttk.Label(top,text='Einzelne Felder übernehmen den übergeordneten Standard.',style='DialogMuted.TLabel',wraplength=365).pack(side='left',padx=10,fill='x',expand=True)
    footer=ttk.Frame(root);footer.pack(side='bottom',fill='x',pady=(10,0))
    error=tk.StringVar(master=w)
    ttk.Label(root,textvariable=error,foreground=app.ui_palette['red'],wraplength=780).pack(side='bottom',anchor='w',fill='x')
    panes=ttk.Panedwindow(root,orient='horizontal');panes.pack(fill='both',expand=True)
    left=ttk.Frame(panes,padding=(0,0,10,0));right=ttk.Frame(panes)
    panes.add(left,weight=3);panes.add(right,weight=2)
    viewbar=ttk.Frame(left);viewbar.pack(fill='x')
    ttk.Label(viewbar,text='FOLIENVORSCHAU',style='DialogSection.TLabel').pack(side='left')
    preview_pick=ttk.Combobox(viewbar,textvariable=preview_name,values=list(ids),state='readonly',width=18);preview_pick.pack(side='right')
    canvas=tk.Canvas(left,bg='#07070b',width=440,height=280,highlightthickness=0);canvas.pack(fill='both',expand=True,pady=(8,0))
    navigation=ttk.Frame(left);navigation.pack(fill='x',pady=(6,0))
    position=tk.StringVar(master=w,value=f'1 / {len(sample_slides)}');sample_index=[0]
    def move(delta):
        sample_index[0]=(sample_index[0]+delta)%len(sample_slides);position.set(f'{sample_index[0]+1} / {len(sample_slides)}');paint()
    ttk.Button(navigation,text='‹',width=4,command=lambda:move(-1)).pack(side='left')
    ttk.Label(navigation,textvariable=position).pack(side='left',padx=8)
    ttk.Button(navigation,text='›',width=4,command=lambda:move(1)).pack(side='left')
    ttk.Label(navigation,text=('Beispielinhalt' if sample_row is DEMO_ROW else 'Liedinhalt')+' · keine Live-Ausgabe',style='DialogMuted.TLabel').pack(side='right')
    ttk.Label(left,text='Überschriften direkt pro Ausgabe einstellen. Die laufende Live-Ausgabe bleibt unverändert.',style='DialogMuted.TLabel',wraplength=450,justify='left').pack(anchor='w',pady=(10,0))

    tabs=ttk.Notebook(right);tabs.pack(fill='both',expand=True)
    def scroll_tab(name):
        frame=ttk.Frame(tabs);tabs.add(frame,text=name)
        panel=tk.Canvas(frame,bg=app.ui_palette['panel'],highlightthickness=0,borderwidth=0,width=330)
        bar=ttk.Scrollbar(frame,orient='vertical',command=panel.yview);bar.pack(side='right',fill='y')
        panel.pack(side='left',fill='both',expand=True);panel.configure(yscrollcommand=bar.set)
        body=ttk.Frame(panel,padding=(8,8,10,8));wi=panel.create_window(0,0,window=body,anchor='nw')
        body.columnconfigure(1,weight=1)
        body.bind('<Configure>',lambda e:panel.configure(scrollregion=panel.bbox('all')))
        panel.bind('<Configure>',lambda e:panel.itemconfigure(wi,width=e.width))
        def wheel(e):
            if e.delta:panel.yview_scroll(-max(1,abs(e.delta)//120)*(1 if e.delta>0 else -1),'units');return 'break'
        panel.bind('<MouseWheel>',wheel);body.bind('<MouseWheel>',wheel)
        return frame,body
    style_tab,sty=scroll_tab('Darstellung');next_tab,nxt=scroll_tab('Nächste Folie');extra_tab,extra=scroll_tab('Weitere Optionen')
    counters={}
    def slot(body):
        n=counters.get(body,0);counters[body]=n+1;return n
    def choice(body,key,label,options):
        n=slot(body);v=tk.StringVar(master=w);fields[key]=v;choices[key]=dict(options)
        ttk.Label(body,text=label,wraplength=180).grid(row=n,column=0,sticky='w',pady=4,padx=(0,6))
        ttk.Combobox(body,textvariable=v,values=list(options),state='readonly',width=18).grid(row=n,column=1,sticky='ew',pady=4)
    def spin(body,key,label,low,high,step=1):
        n=slot(body);v=tk.StringVar(master=w);fields[key]=v
        ttk.Label(body,text=label,wraplength=180).grid(row=n,column=0,sticky='w',pady=4,padx=(0,6))
        ttk.Spinbox(body,textvariable=v,from_=low,to=high,increment=step,width=9).grid(row=n,column=1,sticky='ew',pady=4)
    def check(body,key,label):
        n=slot(body);v=tk.BooleanVar(master=w);fields[key]=v
        ttk.Checkbutton(body,text=label,variable=v).grid(row=n,column=0,columnspan=2,sticky='w',pady=5)
    def hint(body,text):
        n=slot(body);ttk.Label(body,text=text,style='DialogMuted.TLabel',wraplength=295,justify='left').grid(row=n,column=0,columnspan=2,sticky='ew',pady=(4,9))
    def color(body,key,label,design=False):
        n=slot(body)
        if key not in fields:fields[key]=tk.StringVar(master=w)
        v=fields[key]
        ttk.Label(body,text=label,wraplength=180).grid(row=n,column=0,sticky='w',pady=4,padx=(0,6))
        def pick():
            chosen=colorchooser.askcolor(color=v.get() or app.fg.get(),parent=w,title=label)[1]
            if chosen:v.set(chosen)
        controls=ttk.Frame(body);controls.grid(row=n,column=1,sticky='ew',pady=4)
        display=tk.StringVar(master=w,value=v.get() or 'Designfarbe')
        v.trace_add('write',lambda *args:display.set(v.get() or 'Designfarbe'))
        ttk.Button(controls,textvariable=display,command=pick).pack(side='left',fill='x',expand=True)
        if design:
            ttk.Button(controls,text='Design',command=lambda:v.set('')).pack(side='left',padx=(4,0))
    # Headings are an independent group for every output, regardless of
    # the scope chosen for the remaining typography settings.
    heading_frame=ttk.LabelFrame(sty,text='Überschrift (Vers / Refrain)',padding=(8,4))
    heading_frame.grid(row=slot(sty),column=0,columnspan=2,sticky='ew',pady=(0,8))
    heading_frame.columnconfigure(1,weight=1)
    heading_choices={'Standard übernehmen':None,'Bildschirmstandard':'inherit','Ein':'on','Aus':'off'}
    heading_vars={};heading_status={}
    for number,(output,label) in enumerate([(None,'Alle Ausgaben (Standard)')]+[(p['id'],p['name']) for p in profiles]):
        variable=tk.StringVar(master=w);heading_vars[output]=variable
        ttk.Label(heading_frame,text=label,wraplength=125).grid(row=number,column=0,sticky='w',pady=3,padx=(0,6))
        control=ttk.Combobox(heading_frame,textvariable=variable,values=list(heading_choices),state='readonly',width=19)
        control.grid(row=number,column=1,sticky='ew',pady=3)
        control.bind('<<ComboboxSelected>>',lambda event,n=output:change_heading(n))
        if output is not None:
            status=tk.StringVar(master=w);heading_status[output]=status
            ttk.Label(heading_frame,textvariable=status,style='DialogMuted.TLabel',width=4).grid(row=number,column=2,padx=(6,0))
    hint(sty,'Ein/Aus gilt für die gewählte Ausgabe. „Standard übernehmen“ verwendet die übergeordnete Einstellung; rechts steht, ob die Überschrift tatsächlich sichtbar ist.')
    color(sty,'text_color','Liedtextfarbe',design=True)
    color(sty,'next.color','Vorschautextfarbe (nächste Folie)')
    choice(sty,'title','Liedtitel anzeigen',{'Nie':'never','Erste Folie':'first','Jede Folie':'always'})
    font_options={'Standard (Design)':''}
    current_font=app.font.get();families={name for name in tkfont.families(root=w) if name and not name.startswith('@')}
    families.add(current_font)
    for name in sorted(families,key=str.casefold):font_options[name]=name
    choice(sty,'font','Schriftart',font_options)
    spin(sty,'size','Liedtextgröße (0 = Standard)',0,120)
    spin(sty,'header_size','Überschriftgröße',8,60)
    choice(sty,'weight','Schriftstärke',{'Normal':'normal','Fett':'bold'})
    choice(sty,'align','Textausrichtung',{'Links':'left','Mittig':'center','Rechts':'right'})
    spin(sty,'margin','Seitenrand (%)',3,24,.5)
    spin(sty,'line_spacing','Zeilenabstand (%)',100,180,5)
    check(sty,'fit','Text automatisch verkleinern, falls nötig')
    check(sty,'uniform_size','Einheitliche Schriftgröße pro Lied')
    hint(sty,'Schriftgrößen beziehen sich auf die gemeinsame 960 × 540-Referenzfläche; Kacheln und Ausgaben skalieren proportional.')
    check(nxt,'next.enabled','Vorschau der nächsten Folie anzeigen')
    spin(nxt,'next.size','Schriftgröße',12,90)
    spin(nxt,'next.x','Horizontal (%)',0,100)
    spin(nxt,'next.y','Vertikal (%)',0,100)
    color(nxt,'next.color','Vorschautextfarbe')
    check(nxt,'next.background','Farbigen Hintergrund anzeigen')
    color(nxt,'next.background_color','Hintergrundfarbe')
    hint(nxt,'Nur die erste Textzeile der nächsten Liedfolie wird angezeigt, ohne Vers-/Refrainbezeichnung. Position im Vorschaubild mit der Maus verschieben.')
    check(extra,'shadow','Textschatten anzeigen')
    check(extra,'outline','Textkontur anzeigen')
    choice(extra,'credits','Copyright / CCLI anzeigen',{'Nie':'never','Erste Folie':'first','Letzte Folie':'last','Jede Folie':'always'})
    spin(extra,'credit_size','Größe der Angaben',8,36)
    spin(extra,'line_warning','Textzeilen-Hinweis (0 = aus)',0,6)
    hint(extra,'Die Ablaufprüfung meldet zu lange eingegebene Liedfolien. Bestehende Folienumbrüche und versweise Bildzuordnungen werden nicht automatisch verändert.')
    hint(extra,'Copyright, CCLI, Text und Musik werden nur aus vorhandenen Liedmetadaten übernommen.')
    limits={'size':(0,120),'header_size':(8,60),'margin':(3,24),'line_spacing':(100,180),'credit_size':(8,36),'line_warning':(0,6),
            'next.size':(12,90),'next.x':(0,100),'next.y':(0,100)}
    def read_fields():
        result={'next':{}}
        for key,var in fields.items():
            value=var.get()
            if key in choices:
                if value not in choices[key]:raise ValueError('Bitte eine gültige Auswahl treffen.')
                value=choices[key][value]
            elif key in limits:
                try:number=float(value)
                except ValueError:raise ValueError('Bitte gültige Zahlen eingeben.') from None
                lo,hi=limits[key]
                if not math.isfinite(number) or not lo<=number<=hi or (key=='size' and 0<number<18):
                    raise ValueError(f'Bitte einen gültigen Wert im Bereich {lo}–{hi} eingeben. Liedtextgröße: 0 oder mindestens 18.')
                value=number/100 if key in ('next.x','next.y') else round(number,1) if key=='margin' else round(number)
            elif key in ('text_color','next.color','next.background_color'):
                if not (key=='text_color' and value=='') and not re.fullmatch(r'#[0-9a-fA-F]{6}',value):
                    raise ValueError('Bitte eine gültige Farbe auswählen.')
            if key.startswith('next.'):result['next'][key[5:]]=value
            else:result[key]=value
        return result
    def sources(settings):
        if row is None:return dict(app.cfg,song_settings=settings),{}
        return app.cfg,dict(row,song_settings=settings)
    def inherited(output):
        cfg,item=sources(set_scope(draft[0],output,{}))
        return resolve_song_style(cfg,item,output)
    def edited_settings():
        patch=style_diff(read_fields(),inherited(current[0]))
        # Heading controls edit the draft directly, not the current style
        # form scope. Keep their explicit values, including equal-to-parent.
        previous=scope_patch(draft[0],current[0])
        if 'section' in previous:patch['section']=previous['section']
        return set_scope(draft[0],current[0],patch)
    def store_scope():draft[0]=edited_settings()
    def legacy_heading(output):
        header=app.headers.get(output)
        default=header.get() if header is not None else output=='Stage'
        return default,row.get('heading','Standard') if row is not None else 'Standard'
    def load_heading_controls():
        cfg,item=sources(draft[0])
        for output,variable in heading_vars.items():
            value=scope_patch(draft[0],output).get('section')
            variable.set(next(label for label,setting in heading_choices.items() if setting==value))
            if output is not None:
                default,override=legacy_heading(output)
                visible=section_visible(resolve_song_style(cfg,item,output)['section'],default,override)
                heading_status[output].set('Ein' if visible else 'Aus')
    def change_heading(output):
        value=heading_choices[heading_vars[output].get()]
        try:store_scope()
        except (ValueError,tk.TclError) as exc:
            load_heading_controls();error.set(str(exc));return
        draft[0]=set_section_scope(draft[0],output,value)
        if output is not None:preview_name.set(next(p['name'] for p in profiles if p['id']==output))
        load_scope(current[0])
    def load_scope(output):
        loading[0]=True;current[0]=output
        cfg,item=sources(draft[0]);values=resolve_song_style(cfg,item,output)
        for key,var in fields.items():
            value=values['next'][key[5:]] if key.startswith('next.') else values[key]
            if key in choices:
                options=choices[key]
                if key=='font' and value not in options.values():
                    # Retain unavailable saved fonts until an explicit change.
                    options[value]=value
                    # The combobox uses this label and can fall back on this OS.
                    for widget in sty.winfo_children():
                        if isinstance(widget,ttk.Combobox) and str(widget.cget('textvariable'))==str(var):widget.configure(values=list(options))
                value=next((label for label,v in options.items() if v==value),next(iter(options)))
            elif key in ('next.x','next.y'):value=value*100
            var.set(value)
        load_heading_controls();loading[0]=False;error.set('');paint()
    def paint(event=None):
        if loading[0] or not w.winfo_exists():return
        try:settings=edited_settings()
        except (ValueError,tk.TclError) as exc:error.set(str(exc));return
        error.set('');canvas.delete('all')
        output=ids[preview_name.get()]
        cfg,item=sources(settings);item={**sample_row,**({'song_settings':item.get('song_settings',{})} if row is not None else {})}
        i=sample_index[0];head,body=sample_slides[i]
        default,override=legacy_heading(output)
        bg,fg=app.colors() if row is not None else (app.bg.get(),app.fg.get())
        payload=song_payload(cfg,item,sample_slides,i,head,body,bg,fg,output,default,override,app.font.get(),app.size.get())
        _,rect=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(output));x,y,cw,ch=rect
        if cw<10 or ch<10:return
        canvas.preview_fonts=draw_text_region(canvas,payload,x,y,cw,ch,cw/960)
        draw_clock(canvas,app.output_clock_layout(output),rect)
    def queue_paint(*args):
        if loading[0] or pending[0] is not None:return
        def run():pending[0]=None;paint()
        pending[0]=w.after_idle(run)
    def switch(event=None):
        requested=scope_names[scope_var.get()]
        try:store_scope()
        except (ValueError,tk.TclError) as exc:
            scope_var.set(next(name for name,v in scope_names.items() if v==current[0]));error.set(str(exc));return
        if requested is not None:preview_name.set(next(p['name'] for p in profiles if p['id']==requested))
        load_scope(requested)
    def drag(event):
        if tabs.select()!=str(next_tab) or not fields['next.enabled'].get():return
        output=ids[preview_name.get()];_,(x,y,cw,ch)=output_preview_rects(canvas.winfo_width(),canvas.winfo_height(),app.output_format_size(output))
        if cw<=0 or ch<=0:return
        fields['next.x'].set(round(max(0,min(100,100*(event.x-x)/cw)),1));fields['next.y'].set(round(max(0,min(100,100*(event.y-y)/ch)),1))
    def reset():
        draft[0]=set_scope(draft[0],current[0],{});load_scope(current[0])
    def save():
        try:store_scope()
        except (ValueError,tk.TclError) as exc:error.set(str(exc));return
        app.save_song_settings(draft[0],row);w.destroy()
    def cancel_pending(event):
        if event.widget is w and pending[0] is not None:
            try:w.after_cancel(pending[0])
            except tk.TclError:pass
            pending[0]=None
    for var in fields.values():var.trace_add('write',queue_paint)
    scope.bind('<<ComboboxSelected>>',switch);preview_pick.bind('<<ComboboxSelected>>',paint)
    canvas.bind('<Configure>',paint);canvas.bind('<Button-1>',drag);canvas.bind('<B1-Motion>',drag)
    w.bind('<Destroy>',cancel_pending,add='+')
    ttk.Button(footer,text='Bereich zurücksetzen',command=reset).pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    load_scope(None)
    if tab=='next':tabs.select(next_tab)
    w.update_idletasks();w.grab_set()
