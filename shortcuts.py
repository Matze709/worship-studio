"""Local configurable presentation shortcuts; capture actual Tk key events."""
import sys
import re

ACTIONS=(
    ('go','Live anzeigen','F5'),
    ('next','Nächste Folie','F6'),
    ('previous','Vorherige Folie','F7'),
    ('black','Ausgaben schwarz schalten','F8'),
)
DEFAULTS={key:default for key,_,default in ACTIONS}
KEYS={'Nicht belegt':'',**{f'F{i}':f'F{i}' for i in (*range(1,11),12)},
      'Bild ab':'Next','Bild auf':'Prior','Pfeil rechts':'Right','Pfeil links':'Left','Leertaste':'space',
      'Pfeil hoch':'Up','Pfeil runter':'Down','Eingabe':'Return','Entfernen':'Delete','Rücktaste':'BackSpace',
      'Pos1':'Home','Ende':'End','Tab':'Tab'}
MODIFIERS=('Strg','Cmd','Alt','Umschalt')
MODIFIER_KEYS={'Shift_L','Shift_R','Control_L','Control_R','Alt_L','Alt_R','Meta_L','Meta_R','Super_L','Super_R','Command','Option','Caps_Lock','Num_Lock','ISO_Level3_Shift'}
ALIASES={'ctrl':'Strg','control':'Strg','strg':'Strg','cmd':'Cmd','command':'Cmd','alt':'Alt','option':'Alt','shift':'Umschalt','umschalt':'Umschalt'}
REVERSE={v:k for k,v in KEYS.items() if v}
def parse_shortcut(value):
    if not isinstance(value,str):raise ValueError('Ungültiges Tastenkürzel.')
    if value=='Nicht belegt':return (), ''
    parts=[s.strip() for s in value.split('+')]
    mods=[]
    for part in parts[:-1]:
        mod=ALIASES.get(part.casefold())
        if not mod or mod in mods:raise ValueError('Ungültige Tastenkombination: '+value)
        mods.append(mod)
    key=KEYS.get(parts[-1],parts[-1])
    if len(key)==1 and key.isalpha():key=key.lower()
    if not re.fullmatch(r'[A-Za-z0-9_]+',key) or key in MODIFIER_KEYS or key in ('NoSymbol','VoidSymbol','Escape'):
        raise ValueError('Diese Taste kann nicht belegt werden.')
    if key=='F11' or (key=='F12' and 'Umschalt' in mods and ('Strg' in mods or 'Cmd' in mods)):
        raise ValueError('Vollbild und Notfall-Tastenkürzel bleiben reserviert.')
    if key in ('o','s','z','q') and ('Strg' in mods or 'Cmd' in mods):
        raise ValueError('Dieses Tastenkürzel ist für Öffnen, Speichern, Rückgängig oder Beenden reserviert.')
    return tuple(m for m in MODIFIERS if m in mods),key

def display_shortcut(mods,key):
    if not key:return 'Nicht belegt'
    name=REVERSE.get(key,key.upper() if len(key)==1 else key)
    return ' + '.join((*mods,name))

def shortcut_keycap(value):
    """Readable UI-only key label; stored shortcuts and dispatch stay unchanged."""
    try:mods,key=parse_shortcut(value)
    except ValueError:return value
    if not key:return 'Nicht belegt'
    symbols={'comma':',','period':'.','semicolon':';','colon':':','minus':'−',
             'plus':'+','slash':'/','backslash':chr(92),'Left':'←','Right':'→','Up':'↑','Down':'↓',
             'equal':'=','asterisk':'*','less':'<','greater':'>'}
    return ' + '.join((*mods,symbols.get(key,REVERSE.get(key,key.upper() if len(key)==1 else key))))

def capture_shortcut(event,platform=None):
    platform=platform or sys.platform
    key=event.keysym
    if key in MODIFIER_KEYS:return None
    state=event.state
    mods=[]
    if state & 0x4:mods.append('Strg')
    if platform=='darwin':
        if state & 0x8:mods.append('Cmd')
        if state & 0x10:mods.append('Alt')
    elif platform=='win32':
        # Tk/Windows reports Num Lock as Mod1 (0x8) and Scroll Lock
        # as Mod3 (0x20). Only its dedicated ALT_MASK means Alt is held.
        if state & 0x20000:mods.append('Alt')
    else:
        if state & (0x8|0x80|0x20000):mods.append('Alt')
    if state & 0x1:mods.append('Umschalt')
    if len(key)==1 and key.isalpha():key=key.lower()
    return display_shortcut(*parse_shortcut(display_shortcut(mods,key)))

def validate_shortcuts(values):
    result={};used=set()
    for key,label,default in ACTIONS:
        combo=parse_shortcut(values.get(key,default))
        if combo[1]:
            if combo in used:raise ValueError('Das Tastenkürzel '+display_shortcut(*combo)+' ist mehrfach belegt.')
            used.add(combo)
        result[key]=display_shortcut(*combo)
    return result

def load_shortcuts(cfg):
    raw=cfg.get('shortcuts',{})
    try:return validate_shortcuts(raw if isinstance(raw,dict) else {})
    except ValueError:return dict(DEFAULTS)

def shortcut_label(label,key):
    return label if key=='Nicht belegt' else label+' · '+key

def shortcut_mapping(shortcuts):
    mapping={parse_shortcut(value):key for key,value in shortcuts.items() if parse_shortcut(value)[1]}
    # Common USB/Bluetooth presenters emit Page Down and Page Up.
    # Explicit user mappings always take precedence.
    mapping.setdefault(((), 'Next'),'next')
    mapping.setdefault(((), 'Prior'),'previous')
    return mapping

def install_shortcuts(app):
    root=app.r
    tag='WorshipStudioPresentationShortcuts'
    mapping=shortcut_mapping(app.shortcuts)
    def dispatch(event):
        widget=event.widget
        if widget.winfo_toplevel()!=root or root.state() in ('iconic','withdrawn'):return
        grab=root.grab_current()
        if grab is not None and grab.winfo_toplevel()!=root:return
        kind=widget.winfo_class()
        if getattr(widget,'audio_seek_control',False) is True:return
        if kind in ('Entry','TEntry','Text','TCombobox','Spinbox','TSpinbox','Scale','TScale','Treeview','TTreeview'):return
        try:
            value=capture_shortcut(event)
            action=mapping.get(parse_shortcut(value)) if value is not None else None
        except ValueError:return
        if not action:return
        # In one-click mode the operator may still have the checkbox, a
        # button or the presentation tab focused. An explicitly assigned
        # horizontal arrow must advance live rather than navigate the UI.
        # Keep normal Space/Return activation and all text/seek controls.
        if kind in ('TButton','Button','TCheckbutton','Checkbutton','TRadiobutton','Radiobutton','TNotebook'):
            if not (getattr(app,'cfg',{}).get('single_click_live') is True and
                    action in ('next','previous') and event.keysym in ('Right','Left')):return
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
        button.configure(width=button.f.measure(button.text)+30+(22 if getattr(button,'icon',None) else 0))
        button.draw()
