"""Local, configurable presentation shortcuts (no system-wide keyboard hooks)."""
import sys

ACTIONS=(
    ('go','Live anzeigen','F5'),
    ('next','Nächste Folie','F6'),
    ('previous','Vorherige Folie','F7'),
    ('black','Ausgaben schwarz schalten','F8'),
)
DEFAULTS={key:default for key,_,default in ACTIONS}
KEYS={'Nicht belegt':'',**{f'F{i}':f'F{i}' for i in (*range(1,11),12)},
      'Bild ab':'Next','Bild auf':'Prior','Pfeil rechts':'Right','Pfeil links':'Left','Leertaste':'space'}

def validate_shortcuts(values):
    result={key:values.get(key,default) for key,_,default in ACTIONS}
    used=set()
    for key,label,_ in ACTIONS:
        value=result[key]
        if not isinstance(value,str) or value not in KEYS:raise ValueError('Ungültige Taste für '+label)
        if value!='Nicht belegt':
            if value in used:raise ValueError('Die Taste '+value+' ist mehrfach belegt.')
            used.add(value)
    return result

def load_shortcuts(cfg):
    raw=cfg.get('shortcuts',{})
    try:return validate_shortcuts(raw if isinstance(raw,dict) else {})
    except ValueError:return dict(DEFAULTS)

def shortcut_label(label, key):
    return label if key=='Nicht belegt' else label+' · '+key

def install_shortcuts(app):
    root=app.r
    tag='WorshipStudioPresentationShortcuts'
    mapping={KEYS[value]:key for key,value in app.shortcuts.items() if KEYS[value]}
    def dispatch(event):
        action=mapping.get(event.keysym)
        if not action:return
        # Do not intercept shortcuts with modifiers or text entry.
        mask=0x1|0x4|0x8|0x40|0x80|0x20000
        if sys.platform=='darwin':mask|=0x10
        if event.state & mask:return
        widget=event.widget
        if widget.winfo_toplevel()!=root:return
        grab=root.grab_current()
        if grab is not None and grab.winfo_toplevel()!=root:return
        if widget.winfo_class() in ('Entry','TEntry','Text','TCombobox','Spinbox','TSpinbox','TButton','Button','TCheckbutton','Checkbutton','TRadiobutton','Radiobutton','Scale','TScale'):return
        if event.keysym=='space' and callable(getattr(widget,'command',None)):return
        app.guarded(getattr(app,action))
        return 'break'
    root.bind_class(tag,'<KeyPress>',dispatch)
    def attach(widget):
        if widget.winfo_toplevel()!=root:return
        tags=widget.bindtags()
        if tag not in tags:widget.bindtags((tag,)+tags)
        for child in widget.winfo_children():attach(child)
    attach(root)
    for action,button in getattr(app,'shortcut_buttons',{}).items():
        label=next(label for key,label,_ in ACTIONS if key==action)
        if action=='black':label='Ausblenden'
        button.text=shortcut_label(label,app.shortcuts[action])
        button.configure(width=button.f.measure(button.text)+30)
        button.draw()
