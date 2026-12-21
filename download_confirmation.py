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
            lines.append(f'{clean(info.name)} – {human_size(info.size)} (max. {human_size(info.limit)})\n{clean(info.purpose)}\n{source_label(info.source)}'+(' → '+source_label(info.resolved_source) if info.resolved_source!=info.source else ''))
        return '\n\n'.join(lines)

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
    def _ask(parent,info):
        from tkinter import messagebox as mb
        if isinstance(info,DownloadBatch):
            import tkinter as tk
            from tkinter import ttk
            previous_grab=parent.grab_current()
            dialog=tk.Toplevel(parent);dialog.title('ChurchTools-Downloads bestätigen')
            dialog.transient(parent);dialog.geometry('720x480')
            frame=ttk.Frame(dialog,padding=12);frame.pack(fill='both',expand=True)
            count=tk.StringVar(master=dialog)
            ttk.Label(frame,textvariable=count).pack(anchor='w')
            controls=ttk.Frame(frame);controls.pack(fill='x')
            body=ttk.Frame(frame);body.pack(fill='both',expand=True,pady=8)
            canvas=tk.Canvas(body,highlightthickness=0)
            scroll=ttk.Scrollbar(body,command=canvas.yview)
            canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y')
            canvas.pack(side='left',fill='both',expand=True)
            listing=ttk.Frame(canvas);window=canvas.create_window((0,0),window=listing,anchor='nw')
            listing.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
            choices=[tk.BooleanVar(master=dialog,value=True) for _ in info.files]
            def refresh():
                n=sum(v.get() for v in choices)
                count.set(f'{n} von {len(choices)} Dateien ausgewählt')
                download.configure(text=f'Auswahl herunterladen ({n})' if n else 'Ohne Downloads fortfahren')
            def select_all(value):
                for v in choices:v.set(value)
                refresh()
            ttk.Button(controls,text='Alle auswählen',command=lambda:select_all(True)).pack(side='left')
            ttk.Button(controls,text='Alle abwählen',command=lambda:select_all(False)).pack(side='left',padx=6)
            for file,var in zip(info.files,choices):
                ttk.Checkbutton(listing,text=clean(file.name)+' – '+human_size(file.size),variable=var,command=refresh).pack(anchor='w',pady=(6,0))
                ttk.Label(listing,text=clean(file.purpose)+' · max. '+human_size(file.limit)+'\n'+source_label(file.source)+(' → '+source_label(file.resolved_source) if file.resolved_source!=file.source else ''),wraplength=620).pack(anchor='w',padx=24)
            answer=[]
            def accept():
                answer.append(tuple(i for i,v in enumerate(choices) if v.get()));dialog.destroy()
            download=ttk.Button(frame,command=accept);download.pack(side='right')
            cancel=ttk.Button(frame,text='Abbrechen',command=dialog.destroy);cancel.pack(side='right',padx=8)
            refresh()
            dialog.bind('<Escape>',lambda e:dialog.destroy());dialog.grab_set();cancel.focus_set()
            parent.wait_window(dialog)
            if previous_grab is not None and previous_grab.winfo_exists():previous_grab.grab_set()
            return answer[0] if answer else False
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
        broker=DownloadApprovalBroker(app.r)
        app.download_approval_broker=broker
    return broker.for_parent(parent)
