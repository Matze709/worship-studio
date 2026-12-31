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

def cleanup_candidates(home,cfg,rows,now=None,*,all_unused=False,include_legacy=False):
    """Plan a cleanup without changing any files. Legacy media needs explicit review."""
    from media_library import category,library_state,metadata,sidecar,thumbnail_path,catalog
    from settings_store import load_settings
    home=Path(home)
    legacy=legacy_home(home)
    days=retention_days(cfg)
    if legacy is None or (not days and not all_unused):return []
    root=(legacy if include_legacy else home).resolve()
    folders=[home]+([legacy] if include_legacy else [])
    cutoff=(time.time() if now is None else now)-days*86400
    protected=set(references([rows,cfg],root))
    if include_legacy:
        # A previous JSON save may refer to a legacy absolute media path.
        # Check the last known save location, not arbitrary paths on the device.
        folder=cfg.get('plan_save_directory')
        if isinstance(folder,str) and folder:
            folder=Path(folder)
            if folder.is_dir():
                from plan_transfer import MAX_PLAN,valid_rows
                for path in folder.glob('*.json'):
                    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_PLAN:continue
                    try:value=json.loads(path.read_text(encoding='utf-8-sig'))
                    except (OSError,ValueError):continue
                    if valid_rows(value):protected.update(references(value,root))
    raw,_=load_settings(legacy/'media-library.json')
    if 'favorites' in raw and not isinstance(raw['favorites'],list):raise ValueError('Favoritenindex ungültig.')
    state=library_state(home)
    for p in catalog(home):
        if p.name in state['favorites']:
            protected.update(references([str(p),metadata(p)],root))
    def needed(path):
        resolved=path.resolve()
        return any(p==resolved or p.is_relative_to(resolved) for p in protected)
    def old(path):
        if path.is_symlink() or not path.resolve().is_relative_to(root):return False
        if path.is_dir():
            children=list(path.rglob('*'))
            if any(p.is_symlink() or not p.resolve().is_relative_to(root) for p in children):return False
            if all_unused:return True
            return max([path.stat().st_mtime]+[p.stat().st_mtime for p in children])<cutoff
        return all_unused or path.stat().st_mtime<cutoff
    candidates=[]
    # Distinguish files from metadata and rendered deck folders; all retained
    # originals protect their dependencies before any deck is considered.
    for base in folders:
        media=base/'media'
        if media.is_dir() and not media.is_symlink():
            for path in media.iterdir():
                if not path.is_file() or path.is_symlink() or path.name.endswith('.preview.jpg') or not category(path):continue
                members=[p for p in (path,sidecar(path),thumbnail_path(path)) if p.exists() or p.is_symlink()]
                if any(p.is_symlink() for p in members) or needed(path) or not all(old(p) for p in members):
                    protected.update(references(metadata(path),root))
                else:candidates.extend(members)
    # Legacy originals can also refer to newer working data.
    if not include_legacy:
        for path in catalog(home):
            if path.parent!=home/'media':protected.update(references(metadata(path),root))
    for base in folders:
        for name in DIRS[1:]:
            folder=base/name
            if not folder.is_dir() or folder.is_symlink():continue
            for path in folder.iterdir():
                if not needed(path) and old(path):candidates.append(path)
    return [p for p in candidates if not needed(p)]

def delete_candidates(home,candidates,*,include_legacy=False):
    """Delete only direct entries from known app-owned storage folders."""
    home=Path(home)
    legacy=legacy_home(home)
    if legacy is None:return 0
    roots=[home]+([legacy] if include_legacy else [])
    allowed={base/name for base in roots for name in DIRS}
    count=0
    for path in candidates:
        path=Path(path)
        if path.parent not in allowed or path.parent.is_symlink() or path.is_symlink():continue
        if path.is_dir():
            if any(p.is_symlink() for p in path.rglob('*')):continue
            shutil.rmtree(path)
        else:path.unlink(missing_ok=True)
        count+=1
    return count

def cleanup(home,cfg,rows,now=None):
    """Normal retention runs before the UI starts; never clears legacy files."""
    return delete_candidates(home,cleanup_candidates(home,cfg,rows,now))

def startup_cleanup_review(home,cfg,rows,parent):
    """One-time upgrade cleanup: ask before removing old files with uncertain references."""
    from tkinter import messagebox as mb
    if cfg.get('initial_cleanup_reviewed') and not cfg.get('temporary_cleanup_pending'):return 0
    candidates=cleanup_candidates(home,cfg,rows,all_unused=True,include_legacy=True)
    count=0
    if candidates:
        size=sum(p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob('*') if f.is_file() and not f.is_symlink()) for p in candidates)
        if mb.askyesno('Temporäre Altbestände bereinigen?',
                       f'{len(candidates)} nicht mehr benötigte Einträge ({size/1024**2:.1f} MB) im lokalen Medien- und Arbeitsordner wurden gefunden.\n\n'
                       'Favoriten, der wiederhergestellte Ablauf und erkannte Dateien aus dem zuletzt gewählten Speicherordner bleiben erhalten. Externe Originale, Lieder und Bibeln werden nicht gelöscht.\n\n'
                       'Ältere JSON-Abläufe an anderen Speicherorten können noch auf diese Altbestände verweisen. Bitte sichere solche Abläufe vorher als ZIP-Paket.\n\n'
                       'Jetzt endgültig löschen?',parent=parent,default=mb.NO):
            count=delete_candidates(home,candidates,include_legacy=True)
    cfg['initial_cleanup_reviewed']=True
    cfg.pop('temporary_cleanup_pending',None)
    return count

def retention_dialog(app,parent=None):
    import tkinter as tk
    from tkinter import ttk
    w=app.dialog_window('Temporäre Dateien','Aufbewahrungsdauer für automatische Sicherungen und Arbeitsdateien festlegen.',(720,550),parent=parent)
    f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
    value=tk.StringVar(master=w,value=next(k for k,v in RETENTION_CHOICES.items() if v==retention_days(app.cfg)))
    def save():
        app.cfg['temporary_retention_days']=RETENTION_CHOICES[value.get()]
        app.prefs();w.destroy()
    footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(10,0))
    def schedule_cleanup():
        from tkinter import messagebox as mb
        app.cfg['temporary_cleanup_pending']=True
        app.prefs()
        mb.showinfo('Altbestände bereinigen','Beim nächsten Programmstart wird die Bereinigung mit Speicherbedarf und Sicherheitsabfrage angeboten.',parent=w)
    ttk.Button(footer,text='Altbestände bereinigen …',command=lambda:app.guarded(schedule_cleanup)).pack(side='left')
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
