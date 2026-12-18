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
            return bool(result and result[0]) and not cancelled.is_set() and not self.closed.is_set()
        # Download code can decline before making even a metadata request.
        confirm.available=lambda:not self.closed.is_set() and not cancelled.is_set()
        return confirm

    def _decide(self,parent,info,cancelled):
        if self.closed.is_set() or cancelled.is_set():return False
        try:return bool(self.ask(parent,info)) and not cancelled.is_set() and not self.closed.is_set()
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
