"""Central song settings editor with draft scopes and real slide preview."""
import tkinter as tk
from tkinter import ttk, colorchooser, font as tkfont
import math
import re
from song_settings import (song_settings, resolve_song_style, set_scope,
                           song_payload,scope_patch,set_section_scope,section_visible,
                           PIXEL_SIZE_FIELDS,dialog_field_value,dialog_pixel_value,dialog_scope_patch)
from slide_layout import output_preview_rects, draw_text_region
from output_layouts import draw_clock
from workspace_style import OutputTabs, bold_setting_button, TEXT_ALIGNMENT_ICONS
from font_size_controls import font_size_dropdown, protect_wheel, protect_scroll_tree, wheel_step

DEMO_ROW={'kind':'song','title':'Beispiellied','song':{'metadata':{'Title':'Beispiellied','Author':'Beispielautor','CCLI':'Beispiel'}}}
DEMO_SLIDES=[('Vers 1','Erste Beispielzeile\nZweite Beispielzeile'),('Refrain','Nächste Textzeile\nNoch eine Beispielzeile'),('Vers 2','Letzte Beispielzeile')]


def open_song_settings_dialog(app,row=None,parent=None,tab='style'):
    title='Lied-Einstellungen' if row is None else 'Lied-Einstellungen · '+row.get('title','Lied')
    w=app.dialog_window(title,'Schrift, Überschriften und nächste Textzeile einstellen. Änderungen gelten ab der nächsten Live-Ausgabe.',(1120,760),parent=parent)
    w.minsize(min(860,w.winfo_screenwidth()-40),min(520,w.winfo_screenheight()-70))
    # The complete draft lives in this dialog; cancel never writes to the app.
    sample_row=DEMO_ROW;sample_slides=list(DEMO_SLIDES)
    if row is not None and row.get('song'):
        from importer import section_pages,section_key,normalize_song_sections
        try:
            data=normalize_song_sections(row['song']);parts={section_key(p['label']):p for p in data['sections']}
            actual=[(parts[section_key(k)]['label'],page) for k in data['order'] for page in section_pages(parts[section_key(k)]['text'],row.get('song_max_lines',0))]
            if actual:sample_row=row;sample_slides=actual
        except (KeyError,TypeError,AttributeError,ValueError):pass
    draft=[song_settings(app.cfg.get('song_settings') if row is None else row.get('song_settings'))]
    profiles=list(app.output_profiles)
    ids={p['name']:p['id'] for p in profiles}
    scope_names={'Standard · alle Ausgaben':None,**{'Ausgabe: '+p['name']:p['id'] for p in profiles}}
    first_scope=next(iter(scope_names))
    scope_var=tk.StringVar(master=w,value=first_scope)
    preview_name=tk.StringVar(master=w,value=next((p['name'] for p in profiles if p['id']==app.monitor_output),profiles[0]['name']))
    current=[None];loading=[True];pending=[None];fields={};choices={};labels={}
    changed=set();reset_fields=set();size_status={};controls_by_field={};legacy_size=app.size.get()
    design_selected=[False];design_size_button=[None]
    root=ttk.Frame(w,padding=(16,12));root.pack(fill='both',expand=True)
    top=ttk.Frame(root);top.pack(fill='x',pady=(0,8))
    ttk.Label(top,text='EINSTELLUNGEN FÜR',style='DialogSection.TLabel').pack(anchor='w')
    scope=OutputTabs(top,scope_var,[(name,name.removeprefix('Ausgabe: ')) for name in scope_names],lambda:switch(),app.ui_palette)
    scope.pack(fill='x',pady=(4,0))
    scope_hint=tk.StringVar(master=w)
    ttk.Label(top,textvariable=scope_hint,style='DialogMuted.TLabel',wraplength=650).pack(anchor='w',pady=(3,0))
    footer=ttk.Frame(root);footer.pack(side='bottom',fill='x',pady=(10,0))
    error=tk.StringVar(master=w)
    ttk.Label(root,textvariable=error,foreground=app.ui_palette['red'],wraplength=780).pack(side='bottom',anchor='w',fill='x')
    panes=ttk.Panedwindow(root,orient='horizontal');panes.pack(fill='both',expand=True)
    left=ttk.Frame(panes,padding=(0,0,10,0));right=ttk.Frame(panes)
    panes.add(left,weight=1);panes.add(right,weight=1)
    viewbar=ttk.Frame(left);viewbar.pack(fill='x')
    ttk.Label(viewbar,text='FOLIENVORSCHAU',style='DialogSection.TLabel').pack(anchor='w')
    preview_pick=OutputTabs(viewbar,preview_name,[(name,name) for name in ids],lambda:paint(),app.ui_palette)
    preview_pick.pack(fill='x',pady=(4,0))
    canvas=tk.Canvas(left,bg='#07070b',width=440,height=280,highlightthickness=0);canvas.pack(fill='both',expand=True,pady=(8,0))
    navigation=ttk.Frame(left);navigation.pack(fill='x',pady=(6,0))
    position=tk.StringVar(master=w,value=f'1 / {len(sample_slides)}');sample_index=[0]
    def move(delta):
        sample_index[0]=(sample_index[0]+delta)%len(sample_slides);position.set(f'{sample_index[0]+1} / {len(sample_slides)}');paint()
    ttk.Button(navigation,text='‹',width=4,command=lambda:move(-1)).pack(side='left')
    ttk.Label(navigation,textvariable=position).pack(side='left',padx=8)
    ttk.Button(navigation,text='›',width=4,command=lambda:move(1)).pack(side='left')
    ttk.Label(navigation,text=('Beispielinhalt' if sample_row is DEMO_ROW else 'Liedinhalt')+' · keine Live-Ausgabe',style='DialogMuted.TLabel').pack(side='right')
    ttk.Label(left,text='Die laufende Live-Ausgabe bleibt unverändert.',style='DialogMuted.TLabel',wraplength=450,justify='left').pack(anchor='w',pady=(10,0))

    tabs=ttk.Notebook(right,style='Workspace.TNotebook');tabs.pack(fill='both',expand=True)
    scroll_handlers={}
    def scroll_tab(name):
        frame=ttk.Frame(tabs);tabs.add(frame,text=name)
        frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        panel=tk.Canvas(frame,bg=app.ui_palette['panel'],highlightthickness=0,borderwidth=0,width=330)
        bar=ttk.Scrollbar(frame,orient='vertical',command=panel.yview)
        panel.grid(row=0,column=0,sticky='nsew');panel.configure(yscrollcommand=bar.set)
        body=ttk.Frame(panel,padding=(8,8,10,8));wi=panel.create_window(0,0,window=body,anchor='nw')
        body.columnconfigure(1,weight=1)
        overflow=False
        def sync_scroll(e=None):
            nonlocal overflow
            width,height=panel.winfo_width(),panel.winfo_height()
            if width<=1 or height<=1:return
            content_height=body.winfo_reqheight()
            needed=content_height>height
            # A matching viewport-sized scrollregion prevents blank-space
            # scrolling when the tab's natural content is shorter than it.
            panel.configure(scrollregion=(0,0,width,max(content_height,height)))
            if needed!=overflow:
                overflow=needed
                if overflow:bar.grid(row=0,column=1,sticky='ns')
                else:bar.grid_remove()
            if not overflow:panel.yview_moveto(0)
        def resize(e):
            panel.itemconfigure(wi,width=e.width);sync_scroll()
        body.bind('<Configure>',sync_scroll)
        panel.bind('<Configure>',resize)
        panel.bind('<Map>',sync_scroll)
        def wheel(e):
            step=wheel_step(e)
            if overflow and step:panel.yview_scroll(step,'units')
        protect_wheel(panel,wheel);scroll_handlers[body]=wheel
        return frame,body
    style_tab,sty=scroll_tab('Schrift');title_tab,titles=scroll_tab('Titel');next_tab,nxt=scroll_tab('Nächste Folie');extra_tab,extra=scroll_tab('Erweitert')
    counters={}
    def slot(body):
        n=counters.get(body,0);counters[body]=n+1;return n
    def choice(body,key,label,options,icons=None):
        n=slot(body);v=tk.StringVar(master=w);fields[key]=v;choices[key]=dict(options);labels[key]=label
        ttk.Label(body,text=label,wraplength=180).grid(row=n,column=0,sticky='w',pady=4,padx=(0,6))
        if key=='weight':
            controls=ttk.Frame(body);controls.grid(row=n,column=1,sticky='w',pady=4)
            control=bold_setting_button(controls,v,app.ui_palette)
            control.pack(side='left')
        elif icons:
            controls=ttk.Frame(body);controls.grid(row=n,column=1,sticky='w',pady=4)
            control=OutputTabs(controls,v,[(name,name) for name in options],lambda:None,app.ui_palette,icons=icons)
            control.pack(side='left')
            ttk.Label(controls,textvariable=v,style='DialogMuted.TLabel').pack(side='left',padx=(8,0))
        else:
            control=ttk.Combobox(body,textvariable=v,values=list(options),state='readonly',width=18)
            control.grid(row=n,column=1,sticky='ew',pady=4)
        controls_by_field[key]=[control]
    def spin(body,key,label,low,high,step=1):
        n=slot(body);v=tk.StringVar(master=w);fields[key]=v;labels[key]=label
        ttk.Label(body,text=label,wraplength=180).grid(row=n,column=0,sticky='w',pady=4,padx=(0,6))
        control=ttk.Spinbox(body,textvariable=v,from_=low,to=high,increment=step,width=9)
        control.grid(row=n,column=1,sticky='ew',pady=4);controls_by_field[key]=[control]
    def pixel_size(body,key,label,low,high):
        n=slot(body);v=tk.StringVar(master=w);fields[key]=v;labels[key]=label
        ttk.Label(body,text=label,wraplength=150).grid(row=n,column=0,sticky='nw',pady=(6,0),padx=(0,8))
        controls=ttk.Frame(body);controls.grid(row=n,column=1,sticky='ew',pady=(4,6));controls.columnconfigure(0,weight=1)
        control=font_size_dropdown(controls,v,low,high,width=6)
        control.grid(row=0,column=0,sticky='ew')
        ttk.Label(controls,text='px',style='DialogMuted.TLabel').grid(row=0,column=1,padx=(5,8))
        reset_button=ttk.Button(controls,text='Standard',command=lambda:reset_size(key))
        reset_button.grid(row=0,column=2);controls_by_field[key]=[control,reset_button]
        status=tk.StringVar(master=w);size_status[key]=status
        ttk.Label(controls,textvariable=status,style='DialogMuted.TLabel',wraplength=210,justify='left').grid(row=1,column=0,columnspan=3,sticky='w',pady=(4,0))
        if key=='size':
            # Only relevant when a parent has its own fixed size; otherwise
            # the ordinary Standard button already follows the design.
            button=ttk.Button(controls,text=f'Designgröße ({legacy_size} px)',command=lambda:select_design_size())
            button.grid(row=2,column=0,columnspan=3,sticky='w',pady=(4,0))
            design_size_button[0]=button
    def section(body,text):
        ttk.Label(body,text=text,style='DialogSection.TLabel').grid(row=slot(body),column=0,columnspan=2,sticky='ew',pady=(12,5))
    def check(body,key,label):
        n=slot(body);v=tk.BooleanVar(master=w);fields[key]=v
        control=ttk.Checkbutton(body,text=label,variable=v)
        control.grid(row=n,column=0,columnspan=2,sticky='w',pady=5);controls_by_field[key]=[control]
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
        swatch=tk.Label(controls,bg=v.get() or app.fg.get(),width=3,bd=1,relief='solid')
        swatch.pack(side='left',fill='y',padx=(0,6))
        def update_color(*args):
            display.set(v.get() or 'Designfarbe');swatch.configure(bg=v.get() or app.fg.get())
        v.trace_add('write',update_color)
        button=ttk.Button(controls,textvariable=display,command=pick)
        button.pack(side='left',fill='x',expand=True);controls_by_field[key]=[button]
        if design:
            reset_button=ttk.Button(controls,text='Design',command=lambda:v.set(''))
            reset_button.pack(side='left',padx=(4,0));controls_by_field[key].append(reset_button)
    # Put everyday typography first. The remaining options are grouped by
    # what the operator actually wants to change, without duplicated fields.
    section(sty,'LIEDTEXT')
    current_font=app.font.get()
    font_options={f'Design ({current_font})':''}
    families={name for name in tkfont.families(root=w) if name and not name.startswith('@')}
    families.add(current_font)
    for name in sorted(families,key=str.casefold):font_options[name]=name
    choice(sty,'font','Schriftart',font_options)
    pixel_size(sty,'min_size','Minimale Liedtextgröße',12,120)
    pixel_size(sty,'size','Maximale Liedtextgröße',12,120)
    color(sty,'text_color','Liedtextfarbe',design=True)
    choice(sty,'weight','Schriftstärke',{'Normal':'normal','Fett':'bold'})
    align_options={'Links':'left','Mittig':'center','Rechts':'right'}
    choice(sty,'align','Textausrichtung',align_options,icons={label:TEXT_ALIGNMENT_ICONS[value] for label,value in align_options.items()})
    section(sty,'TEXT ANPASSEN')
    check(sty,'fit','Text automatisch verkleinern, falls nötig')
    check(sty,'uniform_size','Gleiche Schriftgröße für alle Liedfolien')
    hint(sty,'Bei gleicher Mindest- und Maximalgröße bleibt der Text gleich groß. Bei sehr langen Folien kann die Mindestgröße unterschritten werden, damit der Text sichtbar bleibt.')
    hint(sty,'Alle Schriftgrößen sind Pixelwerte für 960 × 540. Auf größeren Ausgaben werden sie proportional skaliert.')

    section(titles,'LIEDTITEL')
    choice(titles,'title','Liedtitel anzeigen',{'Nie':'never','Erste Folie':'first','Jede Folie':'always'})
    pixel_size(titles,'header_size','Titel-/Überschriftgröße',8,60)
    # Headings stay independent for all outputs, regardless of selected scope.
    section(titles,'VERS / REFRAIN')
    heading_frame=ttk.LabelFrame(titles,text='Überschrift (Vers / Refrain)',padding=(8,4))
    heading_frame.grid(row=slot(titles),column=0,columnspan=2,sticky='ew',pady=(0,8))
    heading_frame.columnconfigure(1,weight=1)
    heading_choices={'Standard übernehmen':None,'Bildschirmstandard':'inherit','Ein':'on','Aus':'off'}
    heading_vars={};heading_status={}
    for number,(output,label) in enumerate([(None,'Alle Ausgaben (Standard)')]+[(p['id'],p['name']) for p in profiles]):
        variable=tk.StringVar(master=w);heading_vars[output]=variable
        ttk.Label(heading_frame,text=label,wraplength=125).grid(row=number,column=0,sticky='w',pady=3,padx=(0,6))
        control=ttk.Combobox(heading_frame,textvariable=variable,values=list(heading_choices),state='readonly',width=17)
        control.grid(row=number,column=1,sticky='ew',pady=3)
        control.bind('<<ComboboxSelected>>',lambda event,n=output:change_heading(n))
        if output is not None:
            status=tk.StringVar(master=w);heading_status[output]=status
            ttk.Label(heading_frame,textvariable=status,style='DialogMuted.TLabel',width=4).grid(row=number,column=2,padx=(6,0))
    hint(titles,'Ein/Aus bestimmt die Anzeige pro Ausgabe. Standard übernimmt den übergeordneten Wert; Bildschirmstandard folgt der bisherigen Bildschirm-Einstellung.')

    check(nxt,'next.enabled','Vorschau der nächsten Folie anzeigen')
    pixel_size(nxt,'next.size','Schriftgröße',12,90)
    color(nxt,'next.color','Vorschautextfarbe')
    section(nxt,'POSITION')
    spin(nxt,'next.x','Horizontal (%)',0,100)
    spin(nxt,'next.y','Vertikal (%)',0,100)
    hint(nxt,'Die erste Textzeile der nächsten Folie lässt sich auch im Vorschaubild verschieben.')
    section(nxt,'HINTERGRUND')
    check(nxt,'next.background','Farbigen Hintergrund anzeigen')
    color(nxt,'next.background_color','Hintergrundfarbe')

    section(extra,'ABSTÄNDE UND EFFEKTE')
    spin(extra,'margin','Seitenrand (%)',3,24,.5)
    spin(extra,'line_spacing','Zeilenabstand (%)',100,180,5)
    check(extra,'shadow','Textschatten anzeigen')
    check(extra,'outline','Textkontur anzeigen')
    section(extra,'LIEDANGABEN')
    choice(extra,'credits','Copyright / CCLI anzeigen',{'Nie':'never','Erste Folie':'first','Letzte Folie':'last','Jede Folie':'always'})
    pixel_size(extra,'credit_size','Größe der Angaben',8,36)
    for body,wheel in scroll_handlers.items():protect_scroll_tree(body,wheel)
    limits={'size':(12,120),'min_size':(12,120),'header_size':(8,60),'margin':(3,24),'line_spacing':(100,180),'credit_size':(8,36),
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
                except ValueError:raise ValueError(f'{labels[key]}: Bitte eine gültige Zahl eingeben.') from None
                lo,hi=limits[key]
                if not math.isfinite(number) or not lo<=number<=hi:
                    # An inherited historical design size need not be edited merely
                    # to open or save another control.
                    if not (key=='size' and (key not in changed or key in reset_fields or design_selected[0]) and number==legacy_size):
                        unit=' px' if key in PIXEL_SIZE_FIELDS else ' %'
                        raise ValueError(f'{labels[key]}: Bitte einen Wert von {lo} bis {hi}{unit} eingeben.')
                value=number/100 if key in ('next.x','next.y') else round(number,1) if key=='margin' else round(number)
            elif key in ('text_color','next.color','next.background_color'):
                if not (key=='text_color' and value=='') and not re.fullmatch(r'#[0-9a-fA-F]{6}',value):
                    raise ValueError('Bitte eine gültige Farbe auswählen.')
            if key.startswith('next.'):result['next'][key[5:]]=value
            else:result[key]=value
        if (result['min_size']>result['size'] and 'min_size' not in reset_fields
                and ('min_size' in changed or scope_patch(draft[0],current[0]).get('min_size') is not None)):
            raise ValueError('Die minimale Liedtextgröße darf nicht größer als die maximale sein.')
        return result
    def sources(settings):
        if row is None:return dict(app.cfg,song_settings=settings),{}
        return app.cfg,dict(row,song_settings=settings)
    def inherited(output):
        cfg,item=sources(set_scope(draft[0],output,{}))
        return resolve_song_style(cfg,item,output)
    def update_dependent_controls():
        def enable(key,enabled):
            for control in controls_by_field[key]:
                control.state(['!disabled'] if enabled else ['disabled'])
        enable('uniform_size',fields['fit'].get())
        enable('min_size',fields['fit'].get())
        next_enabled=fields['next.enabled'].get()
        for key in ('next.size','next.color','next.x','next.y','next.background'):
            enable(key,next_enabled)
        enable('next.background_color',next_enabled and fields['next.background'].get())
        enable('credit_size',choices['credits'].get(fields['credits'].get())!='never')
    def update_size_status():
        parent=inherited(current[0]);previous=scope_patch(draft[0],current[0])
        if dialog_field_value(parent,'size')==0:design_size_button[0].grid_remove()
        else:design_size_button[0].grid()
        for key,status in size_status.items():
            standard=dialog_pixel_value(parent,key,legacy_size)
            old=dialog_field_value(previous,key)
            if key in reset_fields or (key not in changed and old is None):
                status.set(f'Standard: {standard} px')
            elif key=='size' and (design_selected[0] or (key not in changed and old==0)):
                status.set(f'Designwert: {legacy_size} px · Standard: {standard} px')
            else:status.set(f'Eigener Wert · Standard: {standard} px')
    def reset_size(key):
        value=dialog_pixel_value(inherited(current[0]),key,legacy_size)
        if key=='min_size':
            try:value=min(value,int(fields['size'].get()))
            except (ValueError,TypeError):pass
        fields[key].set(value)
        changed.add(key);reset_fields.add(key)
        if key=='size':design_selected[0]=False
        update_size_status()
        queue_paint()
    def select_design_size():
        fields['size'].set(legacy_size)
        changed.add('size');reset_fields.discard('size');design_selected[0]=True
        update_size_status();queue_paint()
    def edited_settings():
        previous=scope_patch(draft[0],current[0])
        values=read_fields()
        if design_selected[0]:values['size']=0
        patch=dialog_scope_patch(previous,values,inherited(current[0]),changed,reset_fields)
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
        loading[0]=True;current[0]=output;changed.clear();reset_fields.clear();design_selected[0]=False
        scope_hint.set('Gilt für Ausgaben ohne eigene Werte.' if output is None else 'Änderungen in diesem Bereich gelten nur für diese Ausgabe.')
        cfg,item=sources(draft[0]);values=resolve_song_style(cfg,item,output)
        for key,var in fields.items():
            value=dialog_pixel_value(values,key,legacy_size) if key in PIXEL_SIZE_FIELDS else dialog_field_value(values,key)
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
        load_heading_controls();update_size_status();update_dependent_controls();loading[0]=False;error.set('');paint()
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
        canvas.preview_fonts=draw_text_region(canvas,payload,x,y,cw,ch,cw/960,layout_warning=error.set)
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
    def field_changed(key):
        if loading[0]:return
        changed.add(key);reset_fields.discard(key)
        if key=='size':
            design_selected[0]=False
            if ('min_size' in reset_fields or ('min_size' not in changed
                    and scope_patch(draft[0],current[0]).get('min_size') is None)):
                try:
                    cfg,item=sources(draft[0]);style=resolve_song_style(cfg,item,current[0])
                    style['size']=int(fields['size'].get())
                    if 'min_size' in reset_fields:style['min_size']=inherited(current[0])['min_size']
                    if style['size']>=12:
                        loading[0]=True
                        try:fields['min_size'].set(dialog_pixel_value(style,'min_size',legacy_size))
                        finally:loading[0]=False
                except (ValueError,TypeError):pass
        if key in size_status:update_size_status()
        if key in ('fit','next.enabled','next.background','credits'):update_dependent_controls()
        queue_paint()
    for key,var in fields.items():var.trace_add('write',lambda *args,k=key:field_changed(k))
    canvas.bind('<Configure>',paint);canvas.bind('<Button-1>',drag);canvas.bind('<B1-Motion>',drag)
    w.bind('<Destroy>',cancel_pending,add='+')
    ttk.Button(footer,text='Bereich auf Standard',command=reset).pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    load_scope(None)
    if tab=='next':tabs.select(next_tab)
    elif tab=='title':tabs.select(title_tab)
    elif tab=='extra':tabs.select(extra_tab)
    w.update_idletasks();w.grab_set()
