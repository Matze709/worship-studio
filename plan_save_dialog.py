"""Cross-platform save picker with a visible list of existing service plans."""
from dataclasses import dataclass
from pathlib import Path
import datetime as dt
import tkinter as tk
from tkinter import ttk,filedialog as fd,messagebox as mb

SAVE_FORMATS={'zip':'Ablaufpaket (.zip) · inklusive Lieder und Medien','json':'Nur Ablaufplan (.json) · lokale Dateien'}
PLAN_TYPES={'.zip':'Ablaufpaket / ZIP','.json':'Lokaler Ablauf / JSON','.col':'Import-Ablauf / COL'}


@dataclass(frozen=True)
class ExistingPlan:
    path:Path
    modified:float


def list_existing_plans(folder):
    """List all supported plan extensions independently of the save format."""
    result=[]
    for path in Path(folder).iterdir():
        if path.name.startswith('.') or path.suffix.casefold() not in PLAN_TYPES:continue
        try:
            if path.is_file():result.append(ExistingPlan(path,path.stat().st_mtime))
        except OSError:continue
    return sorted(result,key=lambda item:(-item.modified,item.path.name.casefold()))


def initial_save_folder(cfg):
    for value in (cfg.get('plan_save_directory'),Path.home()/'Documents',Path.home()):
        if not value:continue
        try:
            folder=Path(value).expanduser()
            if folder.is_dir():return folder
        except (OSError,ValueError,TypeError):continue
    return Path.cwd()


def save_destination(folder,name,format_id):
    name=name.strip();folder=Path(folder)
    if format_id not in SAVE_FORMATS:raise ValueError('Bitte ein Speicherformat wählen.')
    if not name or name in ('.','..') or any(c in name for c in '/\\:*?"<>|\x00') or name.endswith('.'):
        raise ValueError('Bitte einen gültigen Dateinamen ohne Ordnerpfad eingeben.')
    suffix='.'+format_id;given=Path(name).suffix.casefold()
    if given in PLAN_TYPES and given!=suffix:raise ValueError('Dateiendung und Speicherformat stimmen nicht überein.')
    if given!=suffix:name+=suffix
    if not folder.is_dir():raise ValueError('Der Zielordner ist nicht verfügbar.')
    path=folder/name
    if path.is_symlink() or path.is_dir():raise ValueError('Dieser Name gehört zu einer Verknüpfung oder einem Ordner. Bitte einen anderen Namen wählen.')
    return path


def choose_plan_save_path(app):
    w=app.dialog_window('Ablauf speichern','Zielordner auswählen und einen vorhandenen Ablauf oder einen neuen Dateinamen wählen.',(760,560))
    w.minsize(540,420)
    f=ttk.Frame(w,padding=(18,12));f.pack(fill='both',expand=True)
    folder=initial_save_folder(app.cfg);folder_value=tk.StringVar(master=w,value=str(folder))
    name=tk.StringVar(master=w);format_value=tk.StringVar(master=w,value=SAVE_FORMATS['zip'])
    status=tk.StringVar(master=w);error=tk.StringVar(master=w);result=[None]
    top=ttk.Frame(f);top.pack(fill='x',pady=(0,12));top.columnconfigure(0,weight=1)
    ttk.Label(top,text='Speicherort').grid(row=0,column=0,sticky='w',pady=(0,3))
    ttk.Entry(top,textvariable=folder_value,state='readonly').grid(row=1,column=0,sticky='ew')
    ttk.Label(f,text='Vorhandene Ablaufpläne',style='DialogSection.TLabel').pack(anchor='w',pady=(0,4))
    area=ttk.Frame(f);area.pack(fill='both',expand=True);area.columnconfigure(0,weight=1);area.rowconfigure(0,weight=1)
    tree=ttk.Treeview(area,columns=('name','type','modified'),show='headings',selectmode='browse',height=7)
    for key,label,width,minwidth in [('name','Dateiname',320,160),('type','Format',145,100),('modified','Geändert',125,100)]:
        tree.heading(key,text=label);tree.column(key,width=width,minwidth=minwidth,stretch=key=='name')
    scroll=ttk.Scrollbar(area,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set)
    tree.grid(row=0,column=0,sticky='nsew');scroll.grid(row=0,column=1,sticky='ns')
    ttk.Label(f,textvariable=status,style='DialogMuted.TLabel').pack(anchor='w',pady=(4,9))
    fields=ttk.Frame(f);fields.pack(fill='x');fields.columnconfigure(1,weight=1)
    ttk.Label(fields,text='Dateiname').grid(row=0,column=0,sticky='w',padx=(0,10),pady=4)
    entry=ttk.Entry(fields,textvariable=name);entry.grid(row=0,column=1,sticky='ew',pady=4)
    ttk.Label(fields,text='Format').grid(row=1,column=0,sticky='w',padx=(0,10),pady=4)
    format_box=ttk.Combobox(fields,textvariable=format_value,values=list(SAVE_FORMATS.values()),state='readonly')
    format_box.grid(row=1,column=1,sticky='ew',pady=4)
    ttk.Label(f,textvariable=error,foreground=app.ui_palette['red'],wraplength=620).pack(anchor='w',pady=(4,0))
    entries={}
    def selected_format():return next(k for k,v in SAVE_FORMATS.items() if v==format_value.get())
    def refresh():
        entries.clear();children=tree.get_children()
        if children:tree.delete(*children)
        try:items=list_existing_plans(folder)
        except OSError as exc:status.set('Ordner konnte nicht gelesen werden: '+str(exc));return
        for i,item in enumerate(items):
            key=str(i);entries[key]=item.path
            stamp=dt.datetime.fromtimestamp(item.modified).strftime('%d.%m.%Y %H:%M')
            tree.insert('', 'end',iid=key,values=(item.path.name,PLAN_TYPES[item.path.suffix.casefold()],stamp))
        status.set(f'{len(items)} vorhandene Ablaufdateien' if items else 'Keine Ablaufdatei in diesem Ordner')
    def choose_folder():
        nonlocal folder
        picked=fd.askdirectory(parent=w,title='Zielordner für Ablauf auswählen',initialdir=str(folder),mustexist=True)
        if picked:
            folder=Path(picked);folder_value.set(str(folder));error.set('');refresh()
    ttk.Button(top,text='Ordner wählen …',command=choose_folder).grid(row=1,column=1,padx=(8,0))
    ttk.Button(top,text='Aktualisieren',command=refresh).grid(row=1,column=2,padx=(6,0))
    def choose(event=None):
        selected=tree.selection()
        if not selected or selected[0] not in entries:return
        path=entries[selected[0]];suffix=path.suffix.casefold()
        if suffix=='.col':
            name.set(path.stem);format_value.set(SAVE_FORMATS['zip']);error.set('COL-Dateien werden nicht überschrieben; der Ablauf wird als ZIP gespeichert.')
        else:
            name.set(path.name);format_value.set(SAVE_FORMATS[suffix[1:]]);error.set('')
    def change_format(event=None):
        value=name.get().strip();suffix=Path(value).suffix.casefold()
        if suffix in PLAN_TYPES:name.set(value[:-len(suffix)]+'.'+selected_format())
        error.set('')
    tree.bind('<<TreeviewSelect>>',choose);format_box.bind('<<ComboboxSelected>>',change_format)
    def accept(event=None):
        try:path=save_destination(folder,name.get(),selected_format())
        except (ValueError,OSError) as exc:error.set(str(exc));return 'break'
        if path.exists() and not mb.askyesno('Ablauf ersetzen?',f'„{path.name}“ ist bereits vorhanden.\n\nDiese Datei wirklich ersetzen?',parent=w,default=mb.NO):return 'break'
        result[0]=path;w.destroy();return 'break'
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(8,0))
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right')
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=accept).pack(side='right',padx=(0,8))
    entry.bind('<Return>',accept);tree.bind('<Double-Button-1>',lambda e:(choose(e),entry.focus_set()))
    refresh();w.update_idletasks()
    if not w.winfo_viewable():w.wait_visibility()
    w.grab_set();entry.focus_set();w.wait_window()
    return result[0]
