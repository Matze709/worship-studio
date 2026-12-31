"""Retention for new, application-owned working data, never user save locations."""
import json
import shutil
import time
from pathlib import Path

DEFAULT_DAYS=30
RETENTION_CHOICES={'7 Tage':7,'14 Tage':14,'30 Tage':30,'60 Tage':60,'90 Tage':90,'180 Tage':180,'365 Tage':365,'Nie automatisch löschen':0}
DIRS=('media','presentations','plan-imports','native-presentations')
MARKER='.worship-temporary-v1'

def retention_days(cfg):
    value=cfg.get('temporary_retention_days',DEFAULT_DAYS)
    return value if type(value) is int and value in RETENTION_CHOICES.values() else DEFAULT_DAYS

def working_home(app):
    home=getattr(app,'temporary_home',None)
    return home if isinstance(home,Path) else getattr(app,'data_home',None)

def legacy_home(home):
    home=Path(home)
    if home.name=='temporary' and (home/MARKER).is_file() and not (home/MARKER).is_symlink() and not home.is_symlink():return home.parent
    return None

def prepare_workspace(home):
    home=Path(home)
    temp=home/'temporary'
    if temp.is_symlink():raise OSError('Der temporäre Ordner darf keine Verknüpfung sein.')
    temp.mkdir(parents=True,exist_ok=True)
    marker=temp/MARKER
    if not marker.exists():
        # Migrate only the automatic recovery file. Legacy media can be
        # referenced by older manually saved JSON files and stay untouched.
        original=home/'autosave.json';target=temp/'autosave.json'
        if original.is_file() and not original.is_symlink() and not target.exists():
            original.replace(target)
        marker.touch()
    return temp

def read_recovery(home,cfg,now=None):
    path=Path(home)/'autosave.json'
    if path.is_symlink():raise OSError('Ungültige automatische Sicherung.')
    if not path.is_file():return []
    days=retention_days(cfg)
    if days and path.stat().st_mtime < (time.time() if now is None else now)-days*86400:
        path.unlink();return []
    value=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value,list) or any(not isinstance(row,dict) for row in value):
        raise ValueError('Ungültige automatische Sicherung.')
    return value

def references(value,root):
    """Conservatively preserve any absolute path in rows, retained metadata or settings."""
    if isinstance(value,dict):
        for item in value.values():yield from references(item,root)
    elif isinstance(value,(list,tuple)):
        for item in value:yield from references(item,root)
    elif isinstance(value,str):
        # Ignore giant embedded image/lyric strings, URLs and relative names.
        if len(value)>4096 or '\x00' in value:return
        try:
            path=Path(value)
            if path.is_absolute():
                path=path.resolve()
                if path.is_relative_to(root):yield path
        except (OSError,ValueError,RuntimeError):pass

def cleanup(home,cfg,rows,now=None):
    """Run before the UI starts. Keep live/recovery rows, favorites and their dependencies.
    Only remove app-generated items in the marked workspace, never legacy or external files.
    """
    from media_library import category,library_state,metadata,sidecar,thumbnail_path
    home=Path(home)
    days=retention_days(cfg)
    if not days or legacy_home(home) is None:return 0
    root=home.resolve();cutoff=(time.time() if now is None else now)-days*86400
    protected=set(references([rows,cfg],root))
    # A damaged favorites index must never cause protected assets to be removed.
    from settings_store import load_settings
    raw,_=load_settings(home.parent/'media-library.json')
    if 'favorites' in raw and not isinstance(raw['favorites'],list):raise ValueError('Favoritenindex ungültig.')
    state=library_state(home)
    from media_library import catalog
    for p in catalog(home):
        if p.name in state['favorites']:
            protected.update(references([str(p),metadata(p)],root))
    def needed(path):
        resolved=path.resolve()
        return any(p==resolved or p.is_relative_to(resolved) for p in protected)
    def old(path):
        if path.is_symlink():return False
        if path.is_dir():
            children=list(path.rglob('*'))
            if any(p.is_symlink() for p in children):return False
            return max([path.stat().st_mtime]+[p.stat().st_mtime for p in children])<cutoff
        return path.stat().st_mtime<cutoff
    candidates=[]
    media=home/'media'
    if media.is_dir() and not media.is_symlink():
        for path in media.iterdir():
            if not path.is_file() or path.is_symlink() or path.name.endswith('.preview.jpg') or not category(path):continue
            members=[p for p in (path,sidecar(path),thumbnail_path(path)) if p.exists() or p.is_symlink()]
            if any(p.is_symlink() for p in members) or needed(path) or not all(old(p) for p in members):
                protected.update(references(metadata(path),root))
            else:candidates.extend(members)
    # A retained media sidecar may point to a complete rendered deck, including native previews.
    for name in DIRS[1:]:
        folder=home/name
        if not folder.is_dir() or folder.is_symlink():continue
        for path in folder.iterdir():
            if not path.is_symlink() and not needed(path) and old(path):candidates.append(path)
    count=0
    for path in candidates:
        if path.is_symlink() or not path.resolve().is_relative_to(root):continue
        if path.is_dir():shutil.rmtree(path)
        else:path.unlink(missing_ok=True)
        count+=1
    return count

def retention_dialog(app,parent=None):
    import tkinter as tk
    from tkinter import ttk
    w=app.dialog_window('Temporäre Dateien','Aufbewahrungsdauer für automatische Sicherungen und Arbeitsdateien festlegen.',(720,520),parent=parent)
    f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
    value=tk.StringVar(master=w,value=next(k for k,v in RETENTION_CHOICES.items() if v==retention_days(app.cfg)))
    def save():
        app.cfg['temporary_retention_days']=RETENTION_CHOICES[value.get()]
        app.prefs();w.destroy()
    footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(10,0))
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:app.guarded(save)).pack(side='right')
    ttk.Label(f,text='Automatisch löschen nach',font=('TkDefaultFont',10,'bold')).pack(anchor='w')
    ttk.Combobox(f,textvariable=value,values=list(RETENTION_CHOICES),state='readonly',width=28).pack(anchor='w',pady=(4,8))
    ttk.Label(f,text='Die Bereinigung erfolgt beim Programmstart. Bei „Nie automatisch löschen“ findet keine automatische Bereinigung statt.',style='DialogMuted.TLabel',wraplength=650,justify='left').pack(anchor='w',pady=(0,10))
    groups=ttk.Frame(f);groups.pack(fill='x')
    for column,(title,items) in enumerate((
        ('Wird nach Ablauf gelöscht',(
            'Automatische Ablaufsicherung – danach ist dieser ungespeicherte Ablauf nicht mehr wiederherstellbar.',
            'Nicht mehr benötigte temporäre Bilder, Videos und Audiodateien, auch aus ChurchTools.',
            'Temporäre PowerPoint- und PDF-Dateien, gerenderte Folien und Vorschaubilder.')),
        ('Bleibt erhalten',(
            'Manuell gespeicherte Abläufe (ZIP oder JSON) und deren Medien am gewählten Speicherort.',
            'Favoriten und Dateien, die der noch gültige automatisch wiederhergestellte Ablauf benötigt.',
            'Bibel- und Liedbibliothek, Vorlagen und Einstellungen.',
            'Ältere Dateien außerhalb des temporären Ordners sowie ursprüngliche Quelldateien.')))):
        groups.columnconfigure(column,weight=1,uniform='retention')
        card=ttk.LabelFrame(groups,text=title,padding=(10,8))
        card.grid(row=0,column=column,sticky='nsew',padx=(0,5) if column==0 else (5,0))
        for item in items:
            row=ttk.Frame(card);row.pack(fill='x',pady=(0,6))
            ttk.Label(row,text='•').pack(side='left',anchor='n',padx=(0,6))
            ttk.Label(row,text=item,wraplength=290,justify='left').pack(side='left',anchor='n')
    ttk.Label(f,text='Temporärer Ordner: '+str(working_home(app)),style='DialogMuted.TLabel',wraplength=650,justify='left').pack(anchor='w',pady=(10,0))
