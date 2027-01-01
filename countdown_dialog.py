"""Non-destructive editing of a countdown with immediate slide preview."""
from temporary_storage import working_home
from pathlib import Path
from font_size_controls import font_size_dropdown, protect_wheel, protect_scroll_tree, wheel_step
import tkinter as tk
from tkinter import ttk, filedialog as fd, colorchooser, messagebox as mb, font as tkfont
from workspace_style import OutputTabs,TEXT_WEIGHT_ICONS

from countdown_layout import (DEFAULT_COUNTDOWN_LAYOUT, FIT_LABELS, NUMERIC_FIELDS,
                              countdown_layout, validate_countdown_layout, countdown_image)


def countdown_weight_buttons(parent,bold,p):
    weight=tk.StringVar(master=parent,value='Fett' if bold.get() else 'Normal')
    control=OutputTabs(parent,weight,[(label,label) for label in TEXT_WEIGHT_ICONS],lambda:bold.set(weight.get()=='Fett'),p,icons=TEXT_WEIGHT_ICONS)
    trace=bold.trace_add('write',lambda *_:weight.set('Fett' if bold.get() else 'Normal'))
    def cleanup(event):
        if event.widget is control:
            try:bold.trace_remove('write',trace)
            except tk.TclError:pass
    control.bind('<Destroy>',cleanup,add='+')
    return control,weight


def open_countdown_dialog(app,row=None):
    from studio_ui import SlideSurface, countdown_settings, format_timer
    original=row or {}
    initial=countdown_layout(original.get('countdown_layout'))
    seconds=int(original.get('seconds',300))
    w=app.dialog_window('Countdown bearbeiten' if row is not None else 'Countdown hinzufügen',
                        'Dauer, Hintergrund und Position der Countdown-Zahlen einstellen.',(1060,730))
    w.minsize(min(760,w.winfo_screenwidth()-70),min(500,w.winfo_screenheight()-100))
    content=ttk.Frame(w,padding=(16,12));content.pack(fill='both',expand=True)
    footer=ttk.Frame(content);footer.pack(side='bottom',fill='x',pady=(12,0))
    body=ttk.Frame(content);body.pack(fill='both',expand=True)
    body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2,minsize=300);body.rowconfigure(0,weight=1)
    left=ttk.Frame(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,12))
    ttk.Label(left,text='FOLIENVORSCHAU',style='DialogSection.TLabel').pack(anchor='w',pady=(0,5))
    preview_host=tk.Frame(left,bg=app.ui_palette['panel'])
    preview_host.pack(fill='both',expand=True)
    preview=SlideSurface(preview_host,preview=True,width=450,height=254)
    preview.pack(fill='both',expand=True)
    ttk.Label(left,text='Position ändern: Zahlen in der Vorschau mit der Maus verschieben.',
              style='DialogMuted.TLabel',wraplength=390).pack(anchor='w',pady=(5,10))
    timing=ttk.LabelFrame(left,text='Countdown-Zeit',padding=9);timing.pack(fill='x')
    timing.columnconfigure(1,weight=1)
    start_mode='target' if original.get('end_time') else 'duration'
    start_duration=f'{seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d}'
    start_target=original.get('end_time') or '10:00'
    mode=tk.StringVar(master=w,value=start_mode)
    duration=tk.StringVar(master=w,value=start_duration)
    target=tk.StringVar(master=w,value=start_target)
    ttk.Radiobutton(timing,text='Dauer (hh:mm:ss)',variable=mode,value='duration').grid(row=0,column=0,sticky='w',padx=(0,8),pady=3)
    d=ttk.Entry(timing,textvariable=duration,width=12);d.grid(row=0,column=1,sticky='ew',pady=3)
    ttk.Radiobutton(timing,text='Zielzeit (hh:mm)',variable=mode,value='target').grid(row=1,column=0,sticky='w',padx=(0,8),pady=3)
    t=ttk.Entry(timing,textvariable=target,width=12);t.grid(row=1,column=1,sticky='ew',pady=3)

    holder=ttk.Frame(body);holder.grid(row=0,column=1,sticky='nsew')
    scroll=tk.Canvas(holder,bg=app.ui_palette['panel'],highlightthickness=0,width=330)
    scrollbar=ttk.Scrollbar(holder,orient='vertical',command=scroll.yview)
    scrollbar.pack(side='right',fill='y');scroll.pack(side='left',fill='both',expand=True)
    scroll.configure(yscrollcommand=scrollbar.set)
    right=ttk.Frame(scroll,padding=(2,0,9,0));window=scroll.create_window((0,0),anchor='nw',window=right)
    right.bind('<Configure>',lambda e:scroll.configure(scrollregion=scroll.bbox('all')))
    scroll.bind('<Configure>',lambda e:scroll.itemconfigure(window,width=e.width))
    def wheel(e):
        step=wheel_step(e)
        if step:scroll.yview_scroll(step*2,'units')
    # Bind only widgets within the scrolling pane (not the whole application).
    protect_wheel(scroll,wheel)

    values={key:(tk.BooleanVar(master=w,value=value) if isinstance(value,bool) else
                 tk.StringVar(master=w,value=str(value))) for key,value in initial.items()}
    fit=tk.StringVar(master=w,value=FIT_LABELS[initial['fit']])
    font_choice=tk.StringVar(master=w,value=initial['font'] or 'Designschrift')
    file_label=tk.StringVar(master=w)
    preview_error=tk.StringVar(master=w)
    status=ttk.Label(footer,textvariable=preview_error,foreground=app.ui_palette['red'],wraplength=420)
    status.pack(side='left',fill='x',expand=True)
    job=[None]
    theme=original.get('theme','Studio')
    bg,fg=(app.bg.get(),app.fg.get()) if theme=='Eigenes' else app.theme_colors.get(theme,app.theme_colors['Studio'])
    family=app.font.get()

    def timing_value():
        # A visual-only edit must not change the date or reset a running timer.
        unchanged=(row is not None and mode.get()==start_mode and
                   (duration.get().strip()==start_duration if start_mode=='duration' else target.get().strip()==start_target))
        if unchanged:return dict(original)
        return countdown_settings(row,mode.get(),duration.get(),target.get())

    def draft(validate=False):
        result={key:var.get() for key,var in values.items()}
        result['fit']=next((key for key,label in FIT_LABELS.items() if label==fit.get()),'cover')
        result['font']='' if font_choice.get()=='Designschrift' else font_choice.get()
        return validate_countdown_layout(result) if validate else countdown_layout(result)

    def update_file_label():
        path=values['image'].get()
        file_label.set(app.media_title(Path(path)) if path else 'Kein Hintergrundbild')

    def render():
        job[0]=None
        if not w.winfo_exists():return
        d.configure(state='normal' if mode.get()=='duration' else 'disabled')
        t.configure(state='normal' if mode.get()=='target' else 'disabled')
        try:
            candidate=timing_value()
            body=format_timer(candidate['seconds'])
            if row is not None and all(candidate.get(k)==original.get(k) for k in ('seconds','end_time','end_date')):
                saved=getattr(app,'countdown_deadlines',{}).get(id(row))
                if saved is not None:
                    import time
                    body=format_timer(max(0,saved[1]-time.monotonic()))
        except ValueError:body=format_timer(seconds)
        style=draft()
        try:
            image=countdown_image(style)
            preview_error.set('')
        except ValueError as exc:
            image=None;preview_error.set(str(exc))
        preview.countdown_slide(body,bg,fg,family,style,image)

    def schedule(*args):
        if job[0] is None:job[0]=w.after_idle(render)
    def cancel_job(e):
        if e.widget is w and job[0] is not None:
            w.after_cancel(job[0]);job[0]=None
    w.bind('<Destroy>',cancel_job,add='+')

    def choose_image():
        path=fd.askopenfilename(parent=w,title='Countdown-Hintergrundbild wählen',
            initialdir=str(working_home(app)/'media'),
            filetypes=[('Bilddateien','*.png *.jpg *.jpeg *.bmp *.webp *.gif')])
        if not path:return
        try:countdown_image(dict(draft(),image=path))
        except ValueError as exc:mb.showerror('Hintergrundbild',str(exc),parent=w);return
        values['image'].set(path);update_file_label()

    images=ttk.LabelFrame(right,text='Hintergrundbild',padding=9);images.pack(fill='x',pady=(0,8))
    ttk.Label(images,textvariable=file_label,wraplength=270).pack(anchor='w',pady=(0,6))
    image_buttons=ttk.Frame(images);image_buttons.pack(fill='x')
    ttk.Button(image_buttons,text='Bild auswählen …',command=choose_image).pack(side='left',fill='x',expand=True)
    def remove_image():
        values['image'].set('');update_file_label()
    ttk.Button(image_buttons,text='Entfernen',command=remove_image).pack(side='left',padx=(5,0))
    ttk.Label(images,text='Bildanpassung').pack(anchor='w',pady=(8,2))
    ttk.Combobox(images,values=list(FIT_LABELS.values()),textvariable=fit,state='readonly',width=22).pack(fill='x')

    def numeric(parent,label,key):
        line=ttk.Frame(parent);line.pack(fill='x',pady=3)
        ttk.Label(line,text=label).pack(side='left')
        lo,hi=NUMERIC_FIELDS[key]
        control=font_size_dropdown(line,values[key],lo,hi,width=7) if key=='size' else ttk.Spinbox(line,from_=lo,to=hi,increment=1,textvariable=values[key],width=7)
        control.pack(side='right')
    numeric(images,'Abdunklung (%)','dim')

    def color_control(parent,label,key):
        line=ttk.Frame(parent);line.pack(fill='x',pady=3)
        ttk.Label(line,text=label).pack(side='left')
        def choose():
            color=colorchooser.askcolor(initialcolor=values[key].get() or (fg if key=='color' else bg),parent=w,title=label)[1]
            if color:values[key].set(color)
        ttk.Button(line,text='Design',width=7,command=lambda:values[key].set('')).pack(side='right',padx=(5,0))
        button=ttk.Button(line,text=values[key].get() or 'Designfarbe',command=choose,width=12)
        button.pack(side='right')
        values[key].trace_add('write',lambda *_:button.configure(text=values[key].get() or 'Designfarbe'))
    color_control(images,'Hintergrundfarbe','background')

    digits=ttk.LabelFrame(right,text='Countdown-Zahlen',padding=9);digits.pack(fill='x',pady=(0,8))
    numeric(digits,'Position horizontal (%)','x')
    numeric(digits,'Position vertikal (%)','y')
    numeric(digits,'Schriftgröße','size')
    ttk.Label(digits,text='Schriftart').pack(anchor='w',pady=(5,2))
    fonts=['Designschrift',*sorted(set(tkfont.families(w)),key=str.casefold)]
    if font_choice.get() not in fonts:fonts.append(font_choice.get())
    ttk.Combobox(digits,textvariable=font_choice,values=fonts,state='readonly',width=20).pack(fill='x',pady=(0,4))
    color_control(digits,'Textfarbe','color')
    ttk.Label(digits,text='Schriftstärke').pack(anchor='w',pady=(4,0))
    weight_row=ttk.Frame(digits);weight_row.pack(anchor='w')
    weight_control,weight=countdown_weight_buttons(weight_row,values['bold'],app.ui_palette)
    weight_control.pack(side='left')
    ttk.Label(weight_row,textvariable=weight,style='DialogMuted.TLabel').pack(side='left',padx=(8,0))
    ttk.Checkbutton(digits,text='Textschatten',variable=values['shadow']).pack(anchor='w',pady=2)
    def reset():
        for key in ('x','y','size','font','color','bold','shadow'):values[key].set(DEFAULT_COUNTDOWN_LAYOUT[key])
        font_choice.set('Designschrift')
    ttk.Button(digits,text='Zahlen zurücksetzen',command=reset).pack(anchor='w',pady=(6,0))

    def drag(e):
        _,(x,y,pw,ph)=preview.viewport_rects()
        if pw<=0 or ph<=0:return
        values['x'].set(str(round(max(0,min(100,100*(e.x-x)/pw)))))
        values['y'].set(str(round(max(0,min(100,100*(e.y-y)/ph)))))
    preview.bind('<Button-1>',drag);preview.bind('<B1-Motion>',drag)
    protect_scroll_tree(right,wheel)
    for var in (mode,duration,target,fit,font_choice,*values.values()):var.trace_add('write',schedule)

    def save():
        try:
            value=timing_value();style=draft(validate=True)
            countdown_image(style)  # Validate even when merely editing size.
            index=None;apply=False;live=False
            same_time=all(value.get(k)==original.get(k) for k in ('seconds','end_time','end_date'))
            if row is not None:
                index=next((i for i,item in enumerate(app.rows) if item is row),None)
                if index is None:raise ValueError('Countdown ist nicht mehr im Ablauf vorhanden.')
                live=getattr(app,'live_countdown_row',None) is row
                if live:
                    question=('Gestaltung sofort live übernehmen? Der Countdown läuft mit seiner bisherigen Zielzeit weiter.' if same_time
                              else 'Neue Zeit und Gestaltung sofort live übernehmen? Der Countdown startet mit der neuen Zeit.')
                    answer=mb.askyesnocancel('Countdown ist live',question+'\n\nNein: Nur Ablauf ändern; Live-Ausgabe bleibt unverändert.',parent=w,default='no')
                    if answer is None:return
                    apply=answer
            image=style['image']
            if image and image!=initial['image'] and Path(image).resolve().parent!=(working_home(app)/'media').resolve():
                style['image']=str(app.import_image(image))
            value['countdown_layout']=style
            if row is None:app.append(value)
            else:
                app.record_undo('Countdown bearbeitet: '+row.get('title',''))
                app.rows[index]=value
                deadlines=getattr(app,'countdown_deadlines',{})
                saved=deadlines.pop(id(row),None)
                if same_time and saved is not None:deadlines[id(value)]=(value,saved[1])
                app.refresh(index)
                if live:
                    app.live_countdown_row=value
                    app.parts.mark_live(value,0)
                if apply:app.go()
                else:app.status.set('Countdown gespeichert · Live-Ausgabe unverändert')
            w.destroy()
        except (ValueError,OSError,tk.TclError) as exc:mb.showerror('Countdown',str(exc),parent=w)
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right')
    ttk.Button(footer,text='Übernehmen',style='Accent.TButton',command=save).pack(side='right',padx=8)
    update_file_label();schedule()
    (t if mode.get()=='target' else d).focus_set()
