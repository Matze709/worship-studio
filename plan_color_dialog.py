"""Operator-only plan appearance, independent of all projection styling."""
import tkinter as tk
from tkinter import ttk, colorchooser
from workspace_style import (PLAN_COLOR_LABELS, PLAN_COLOR_MODES, SourceSwitch,
                             palette, plan_color_settings, plan_color_sample)


def save_plan_colors(app,draft):
    key='plan_color_overrides'
    had=key in app.cfg
    previous=app.cfg.get(key)
    clean=plan_color_settings(draft)
    if clean:app.cfg[key]=clean
    else:app.cfg.pop(key,None)
    try:app.prefs()
    except Exception:
        if had:app.cfg[key]=previous
        else:app.cfg.pop(key,None)
        raise
    # Keep the existing palette object (PlanBrowser holds its reference).
    # No plan edits, no autosave, no change to the live presentation.
    app.ui_palette.update(palette(app.appearance,clean))
    app.list.schedule()


def open_plan_color_dialog(app,parent=None):
    w=app.dialog_window('Ablaufplan-Farben','Farben der Ablaufpositionen im Arbeitsbereich anpassen.',(840,650),parent=parent)
    w.minsize(min(660,w.winfo_screenwidth()-60),min(500,w.winfo_screenheight()-90))
    p=app.ui_palette
    root=ttk.Frame(w,padding=(16,12));root.pack(fill='both',expand=True)
    draft=plan_color_settings(app.cfg.get('plan_color_overrides'))
    modes={'Helle Ansicht':'light','Dunkle Ansicht':'dark'}
    selected=tk.StringVar(master=w,value='Dunkle Ansicht' if app.appearance=='dark' else 'Helle Ansicht')
    top=ttk.Frame(root);top.pack(fill='x',pady=(0,12))
    ttk.Label(top,text='Farbpalette').pack(side='left',padx=(0,12))
    switch=SourceSwitch(top,selected,tuple(modes),lambda:draw(),p);switch.pack(side='left')
    footer=ttk.Frame(root);footer.pack(side='bottom',fill='x',pady=(12,0))
    ttk.Label(footer,text='Zurücksetzen gilt für die gewählte Ansicht.',style='DialogMuted.TLabel').pack(anchor='w',pady=(0,8))
    actions=ttk.Frame(footer);actions.pack(fill='x')
    ttk.Button(actions,text='Standardfarben zurücksetzen',command=lambda:reset()).pack(side='left')
    ttk.Button(actions,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    def save():
        save_plan_colors(app,draft);w.destroy()
    ttk.Button(actions,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    ttk.Label(root,text='Die Präsentationsausgaben bleiben unverändert.',style='DialogMuted.TLabel').pack(side='bottom',anchor='w',pady=(8,0))
    cards=ttk.Frame(root);cards.pack(fill='both',expand=True)
    cards.columnconfigure(0,weight=1,uniform='colors');cards.columnconfigure(1,weight=1,uniform='colors')
    samples={};selected_samples={}
    for index,(key,label) in enumerate(PLAN_COLOR_LABELS.items()):
        cell=ttk.Frame(cards);cell.grid(row=index//2,column=index%2,sticky='ew',padx=(0,8) if index%2==0 else (8,0),pady=4)
        sample=tk.Label(cell,text=label,anchor='w',padx=9,pady=8,font=('TkDefaultFont',10,'bold'))
        sample.pack(side='left',fill='x',expand=True);samples[key]=sample
        active=tk.Label(cell,text='✓',width=2,pady=8,font=('TkDefaultFont',10,'bold'))
        active.pack(side='left',padx=(2,6));selected_samples[key]=active
        ttk.Button(cell,text='Farbe …',command=lambda k=key:pick(k)).pack(side='right')
    def draw():
        mode=modes[selected.get()];preview=palette(mode,draft)
        for key in samples:
            bg,fg=plan_color_sample(preview,key)
            samples[key].configure(bg=bg,fg=fg)
            bg,fg=plan_color_sample(preview,key,True)
            selected_samples[key].configure(bg=bg,fg=fg,highlightthickness=1,highlightbackground=preview['accent'])
    def pick(key):
        mode=modes[selected.get()]
        bg,_=plan_color_sample(palette(mode,draft),key)
        color=colorchooser.askcolor(color=bg,parent=w,title=PLAN_COLOR_LABELS[key])[1]
        if color:
            draft.setdefault(mode,{})[key]=color.upper();draw()
    def reset():
        draft.pop(modes[selected.get()],None);draw()
    draw()
