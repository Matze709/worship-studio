"""One explicit, fail-closed confirmation per remote file transfer.

Network workers never call Tk. A single main-thread broker displays prompts,
one at a time, and cancels outstanding requests when their owner closes.
"""
from dataclasses import dataclass
import queue
import re
import threading
import urllib.parse
import unicodedata

class DownloadSkipped(ValueError):
    def __init__(self):super().__init__('Download abgewählt.')

class DownloadCancelled(ValueError):
    def __init__(self):super().__init__('Download abgebrochen.')

def byte_count(value):
    if isinstance(value,bool):return None
    if isinstance(value,int):return value if value>=0 else None
    if isinstance(value,str) and re.fullmatch(r'[0-9]{1,20}',value.strip()):return int(value)
    return None

def metadata_size(item):
    if not isinstance(item,dict):return None
    for key in ('fileSize','fileSizeInBytes','sizeInBytes','size'):
        size=byte_count(item.get(key))
        if size is not None:return size
    return None

def clean(value,maximum=500):
    # Prevent control characters and bidi overrides in server-provided labels.
    return ''.join(' ' if unicodedata.category(c).startswith('C') else c for c in str(value))[:maximum]

def source_label(url):
    u=urllib.parse.urlsplit(url)
    # Access tokens can be embedded in remote query parameters; never show them.
    return clean(urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,'','')),1000)

def human_size(size):
    if size is None:return 'Unbekannt'
    for unit,scale in (('GiB',1024**3),('MiB',1024**2),('KiB',1024)):
        if size>=scale:return f'{size/scale:.2f}'.replace('.',',')+f' {unit} ({size:,} Bytes)'.replace(',','.')
    return f'{size} Bytes'

@dataclass(frozen=True)
class DownloadInfo:
    name:str
    purpose:str
    source:str
    resolved_source:str
    size:int|None
    limit:int
    size_origin:str=''
    song_title:str=''

    @property
    def display_name(self):
        # A ChurchTools song title is independent of its stored SNG filename.
        return clean(self.song_title).strip() or clean(self.name)

    @property
    def display_purpose(self):
        if clean(self.song_title).strip():return 'SNG-Datei'
        return clean(self.purpose)

    def message(self):
        size=human_size(self.size)
        if self.size is None:size='Unbekannt – Server meldet keine Dateigröße'
        elif self.size_origin=='metadata':size+=' (Angabe aus Dateiliste)'
        source=source_label(self.source)
        resolved=source_label(self.resolved_source)
        text=f'Datei: {clean(self.name)}\nZweck: {clean(self.purpose)}\nQuelle: {source}'
        if resolved and resolved!=source:text+='\nDownloadziel des Servers: '+resolved
        text+='\nGröße: '+size
        if self.size is None:text+='\nMaximale Downloadgröße: '+human_size(self.limit)
        return text+'\n\nJetzt herunterladen?\nNein bricht ab, ohne die Datei zu laden.'

@dataclass(frozen=True)
class DownloadBatch:
    files:tuple

    def message(self):
        lines=[f'{len(self.files)} Dateien aus ChurchTools herunterladen?']
        for info in self.files:
            lines.append(f'{info.display_name} – {human_size(info.size)} (max. {human_size(info.limit)})\n{info.display_purpose}\n{source_label(info.source)}'+(' → '+source_label(info.resolved_source) if info.resolved_source!=info.source else ''))
        return '\n\n'.join(lines)

def selection_summary(files,indices):
    """Report known bytes separately from files without a reported size."""
    selected=[files[i] for i in indices]
    unknown=sum(f.size is None for f in selected)
    total=sum(f.size for f in selected if f.size is not None)
    if unknown:
        size=(human_size(total)+' + ' if unknown<len(selected) else '')
        size+=f'{unknown} × unbekannte Größe'
    else:
        size=human_size(total)
    return f'{len(selected)} von {len(files)} Dateien ausgewählt',size


def download_type(name):
    """File type labels are informational; actual validation remains in the client."""
    from pathlib import Path
    from media_library import category
    if Path(name).suffix.lower()=='.sng':return 'Lied','song'
    kind=category(name)
    if kind=='Bilder':return 'Bild','image'
    if kind=='PowerPoint':return 'Präsentation','presentation'
    if kind=='Audio':return 'Audio',''
    if kind=='Videos':return 'Video',''
    if kind=='PDF':return 'PDF',''
    return 'Datei',''


def ask_download_batch(parent,info,p=None):
    """Branded, scrollable batch selector. Cancel is distinct from an empty selection."""
    import tkinter as tk
    from tkinter import ttk
    from dialog_tools import DialogTools
    from workspace_style import Action,palette
    p=p if isinstance(p,dict) and 'plan_colors' in p else palette('light')
    previous_grab=parent.grab_current()
    chrome=DialogTools();chrome.r=parent;chrome.ui_palette=p
    dialog=chrome.dialog_window('ChurchTools-Downloads',
        'Wähle die Dateien aus, die für diesen Ablauf heruntergeladen werden sollen.',
        size=(840,660),parent=parent)
    dialog.minsize(min(540,dialog.winfo_screenwidth()-70),
                   min(430,dialog.winfo_screenheight()-100))
    choices=[tk.BooleanVar(master=dialog,value=True) for _ in info.files]
    count=tk.StringVar(master=dialog);size=tk.StringVar(master=dialog)
    answer=[]
    def selected():
        return tuple(i for i,v in enumerate(choices) if v.get())
    def refresh():
        indices=selected()
        n=len(indices)
        labels=selection_summary(info.files,indices)
        count.set(labels[0]);size.set(labels[1])
        download.set_text(f'{n} Dateien herunterladen' if n>1 else
                          '1 Datei herunterladen' if n else 'Ohne Downloads fortfahren')
        all_button.set_enabled(n<len(choices))
        none_button.set_enabled(n>0)
    def select_all(value):
        for v in choices:v.set(value)
        refresh()
    def accept():
        answer.append(selected());dialog.destroy()

    frame=tk.Frame(dialog,bg=p['panel'],padx=20,pady=14)
    frame.pack(fill='both',expand=True)
    summary=tk.Frame(frame,bg=p['selected'],padx=12,pady=10)
    summary.pack(fill='x')
    tk.Label(summary,textvariable=count,bg=p['selected'],fg=p['ink'],
             font=('TkDefaultFont',11,'bold'),anchor='w').pack(anchor='w')
    tk.Label(summary,textvariable=size,bg=p['selected'],fg=p['ink'],
             anchor='w').pack(anchor='w',pady=(3,0))
    controls=tk.Frame(frame,bg=p['panel']);controls.pack(fill='x',pady=(10,8))
    all_button=Action(controls,'Alle auswählen',lambda:select_all(True),p,height=34)
    all_button.pack(side='left')
    none_button=Action(controls,'Alle abwählen',lambda:select_all(False),p,height=34)
    none_button.pack(side='left',padx=(6,0))

    # Pack the fixed footer before the expanding list, so small windows
    # never hide the action buttons behind the list.
    footer=tk.Frame(frame,bg=p['panel']);footer.pack(side='bottom',fill='x',pady=(12,0))
    download=Action(footer,'Ohne Downloads fortfahren',accept,p,
                    variant='primary',height=42,icon='download')
    cancel=Action(footer,'Abbrechen',dialog.destroy,p,height=42)
    cancel.pack(side='right',padx=(8,0))
    download.pack(side='right')
    body=tk.Frame(frame,bg=p['edge'],padx=1,pady=1)
    body.pack(fill='both',expand=True)
    canvas=tk.Canvas(body,bg=p['well'],highlightthickness=0,height=100)
    scroll=ttk.Scrollbar(body,orient='vertical',command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
    listing=tk.Frame(canvas,bg=p['well'],padx=7,pady=7)
    window=canvas.create_window((0,0),window=listing,anchor='nw')
    rows=[]
    def resize(event):
        canvas.itemconfigure(window,width=event.width)
        for check,purpose_label,details,amount in rows:
            check.configure(wraplength=max(100,event.width-amount.winfo_reqwidth()-100))
            details.configure(wraplength=max(100,event.width-75))
            purpose_label.configure(wraplength=max(100,event.width-75))
    listing.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',resize)
    def reveal(event):
        widget=event.widget
        top=widget.winfo_rooty()-listing.winfo_rooty()
        extent=max(1,listing.winfo_height())
        if top<canvas.canvasy(0):
            canvas.yview_moveto(top/extent)
        elif top+widget.winfo_height()>canvas.canvasy(canvas.winfo_height()):
            canvas.yview_moveto((top+widget.winfo_height()-canvas.winfo_height())/extent)
    for file,var in zip(info.files,choices):
        kind,color=download_type(clean(file.name))
        colors=p['plan_colors'].get(color)
        row=tk.Frame(listing,bg=p['panel'],highlightbackground=p['edge'],highlightthickness=1)
        row.pack(fill='x',pady=(0,7))
        row.columnconfigure(1,weight=1)
        tk.Frame(row,bg=colors[3] if colors else p['accent'],width=4).grid(row=0,column=0,rowspan=3,sticky='ns')
        check=tk.Checkbutton(row,text=file.display_name,variable=var,command=refresh,
            bg=p['panel'],fg=p['ink'],activebackground=p['panel'],activeforeground=p['ink'],
            selectcolor=p['panel'],font=('TkDefaultFont',10,'bold'),anchor='w',
            justify='left',wraplength=400,highlightthickness=1,highlightbackground=p['panel'],
            highlightcolor=p['accent'],takefocus=True)
        check.grid(row=0,column=1,sticky='ew',padx=(8,4),pady=(8,0))
        check.bind('<FocusIn>',reveal,add='+')
        amount=tk.Label(row,text=human_size(file.size),bg=p['panel'],fg=p['ink'],
                        font=('TkDefaultFont',10,'bold'),justify='right')
        amount.grid(row=0,column=2,sticky='ne',padx=(4,12),pady=(10,0))
        purpose=kind+' · '+file.display_purpose
        if file.size_origin=='metadata':purpose+=' · Größe laut Dateiliste'
        purpose_label=tk.Label(row,text=purpose,bg=p['panel'],fg=colors[2] if colors else p['muted'],
                 anchor='w',justify='left',wraplength=460)
        purpose_label.grid(row=1,column=1,columnspan=2,sticky='w',padx=(30,12))
        source=source_label(file.source);resolved=source_label(file.resolved_source)
        details=tk.Label(row,text='Quelle: '+source+
            ('\nDownloadziel: '+resolved if resolved and resolved!=source else '')+
            '\nMax. '+human_size(file.limit),
            bg=p['panel'],fg=p['muted'],anchor='w',justify='left',wraplength=600,
            font=('TkDefaultFont',9))
        details.grid(row=2,column=1,columnspan=2,sticky='w',padx=(30,12),pady=(3,9))
        rows.append((check,purpose_label,details,amount))
    def wheel(event):
        if getattr(event,'num',None)==4:units=-1
        elif getattr(event,'num',None)==5:units=1
        elif event.delta:units=-max(1,abs(event.delta)//120)*(1 if event.delta>0 else -1)
        else:return
        canvas.yview_scroll(units,'units')
        return 'break'
    # Toplevel bindings apply to its descendants without hijacking other windows.
    dialog.bind('<MouseWheel>',wheel)
    if dialog.tk.call('tk','windowingsystem')=='x11':
        dialog.bind('<Button-4>',wheel);dialog.bind('<Button-5>',wheel)
    refresh()
    dialog.protocol('WM_DELETE_WINDOW',dialog.destroy)
    try:
        dialog.grab_set();cancel.focus_set()
        parent.wait_window(dialog)
    finally:
        if previous_grab is not None and previous_grab.winfo_exists():
            previous_grab.grab_set()
    return answer[0] if answer else False


class DownloadApprovalBroker:
    def __init__(self,root,ask=None):
        self.root=root;self.owner=threading.get_ident();self.ask=ask or self._ask
        self.closed=threading.Event();self.requests=queue.Queue();self.job=None
        root.bind('<Destroy>',self._destroyed,add='+')
        self.job=root.after(80,self.poll)

    def _destroyed(self,event):
        if event.widget is self.root:
            self.closed.set()
            if self.job is not None:
                try:self.root.after_cancel(self.job)
                except Exception:pass
                self.job=None

    @staticmethod
    def _ask(parent,info,p=None):
        from tkinter import messagebox as mb
        if isinstance(info,DownloadBatch):
            return ask_download_batch(parent,info,p)
        return mb.askyesno('Download bestätigen',info.message(),parent=parent,default=mb.NO,icon=mb.QUESTION)

    def for_parent(self,parent):
        cancelled=threading.Event()
        parent.bind('<Destroy>',lambda event:cancelled.set() if event.widget is parent else None,add='+')
        def confirm(info):
            if self.closed.is_set() or cancelled.is_set():return False
            if threading.get_ident()==self.owner:return self._decide(parent,info,cancelled)
            result=[];done=threading.Event()
            self.requests.put((parent,info,cancelled,result,done))
            while not done.wait(.1):
                if self.closed.is_set() or cancelled.is_set():return False
            return result[0] if result and not cancelled.is_set() and not self.closed.is_set() else False
        # Download code can decline before making even a metadata request.
        confirm.available=lambda:not self.closed.is_set() and not cancelled.is_set()
        return confirm

    def _decide(self,parent,info,cancelled):
        if self.closed.is_set() or cancelled.is_set():return False
        try:
            answer=self.ask(parent,info)
            if cancelled.is_set() or self.closed.is_set():return False
            return answer if isinstance(info,DownloadBatch) and isinstance(answer,tuple) else bool(answer)
        except Exception:return False

    def poll(self):
        self.job=None
        if self.closed.is_set():return
        try:
            parent,info,cancelled,result,done=self.requests.get_nowait()
        except queue.Empty:pass
        else:
            try:result.append(self._decide(parent,info,cancelled))
            finally:done.set()
        if not self.closed.is_set():self.job=self.root.after(80,self.poll)

def approval_for(app,parent):
    """Create on the GUI thread; share a single broker across all source dialogs."""
    broker=getattr(app,'download_approval_broker',None)
    if broker is None:
        broker=DownloadApprovalBroker(app.r,ask=lambda owner,info:DownloadApprovalBroker._ask(
            owner,info,getattr(app,'ui_palette',None)))
        app.download_approval_broker=broker
    return broker.for_parent(parent)
