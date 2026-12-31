"""Opt-in experimental modules; independent of licensing and normal playback."""
import tkinter as tk
from tkinter import ttk

SETTINGS_KEY='developer_features'
FEATURES=(
    ('bible_live','Bibel-Live-Erkennung',
     'Erkennt gesprochene Bibelstellen über das Mikrofon und schlägt sie zur Vorbereitung oder Live-Anzeige vor. Du entscheidest, welche Stelle angezeigt wird.'),
    ('song_ai','KI-Liedassistent',
     'Verfolgt den Gesang des aktuellen Live-Liedes über das Mikrofon, markiert die erkannte Textposition und schlägt Folienwechsel vor. Auf Wunsch schaltet er automatisch weiter.'),
)


def developer_features(cfg):
    raw=cfg.get(SETTINGS_KEY,{})
    raw=raw if isinstance(raw,dict) else {}
    return {key:raw.get(key) is True for key,_,_ in FEATURES}


def save_developer_features(app,values):
    old=app.cfg.get(SETTINGS_KEY)
    had_key=SETTINGS_KEY in app.cfg
    # Preserve possible future experimental options, just update these two.
    new=dict(old) if isinstance(old,dict) else {}
    new.update(developer_features({SETTINGS_KEY:values}))
    app.cfg[SETTINGS_KEY]=new
    try:app.prefs()
    except Exception:
        if had_key:app.cfg[SETTINGS_KEY]=old
        else:app.cfg.pop(SETTINGS_KEY,None)
        raise
    app.sync_developer_features()


def developer_settings_dialog(app,parent=None):
    w=app.dialog_window('Entwicklermodus',
        'Experimentelle Module einzeln aktivieren. Die Aktivierung allein startet kein Mikrofon.',
        (610,420),parent=parent)
    f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
    enabled=developer_features(app.cfg)
    variables={}
    for key,title,description in FEATURES:
        block=ttk.Frame(f);block.pack(fill='x',pady=(0,16))
        var=variables[key]=tk.BooleanVar(master=w,value=enabled[key])
        ttk.Checkbutton(block,text=title,variable=var).pack(anchor='w')
        ttk.Label(block,text=description,style='DialogMuted.TLabel',wraplength=510,
                  justify='left').pack(fill='x',padx=(24,0),pady=(4,0))
    buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x')
    def save():
        save_developer_features(app,{key:var.get() for key,var in variables.items()})
        w.destroy()
    ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(buttons,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
