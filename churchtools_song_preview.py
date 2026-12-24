"""Selection-scoped ChurchTools SNG previews; no persistent local import."""
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from download_confirmation import DownloadCancelled
from importer import song
from churchtools_writeback import digest

PREVIEW_LIMIT=4*1024*1024


class PreviewRequests:
    """Track only the current selection and one in-flight request.

    Tk owns selection and deferred actions. The worker sees only an Event,
    never a widget; an obsolete selection cannot complete a UI action.
    """
    def __init__(self):
        self.key=None
        self.active=None
        self.pending=None
        self.closed=False

    def select(self,key):
        if key!=self.key:
            if self.active is not None:self.active.set()
            self.pending=None
            self.key=key

    def begin(self,key):
        if self.closed or key!=self.key or self.active is not None:
            raise DownloadCancelled()
        self.active=Event()
        return self.active

    def finish(self,request):
        if self.active is request:self.active=None

    def defer(self,key,done,force):
        if not self.closed and key==self.key:self.pending=(key,done,force)

    def take_pending(self):
        if self.closed or self.active is not None:return None
        pending=self.pending;self.pending=None
        return pending if pending and pending[0]==self.key else None

    def close(self):
        self.closed=True;self.pending=None
        if self.active is not None:self.active.set()


def preferred_file(client,item,files):
    """Use a declared default arrangement when present, otherwise CT's first SNG."""
    default=item.get('defaultArrangementId')
    if default is None:
        value=item.get('defaultArrangement')
        default=value.get('id') if isinstance(value,dict) else value
    if default is not None:
        origins=getattr(client,'song_file_origins',{})
        for index,(_,url) in enumerate(files):
            origin=origins.get((int(item['id']),url),{})
            if str(origin.get('arrangement_id'))==str(default):return index
    return 0


def read_song_preview(client,item,entry,title,request):
    """Read the SNG discovered for the selected song into a temporary file.

    Selection grants only this one read-only preview. Retain the exact same
    origin/redirect, size, session, and cancellation checks as normal downloads.
    The original client's approval callback is never changed.
    """
    label,url=entry
    name=client.file_download_metadata.get(url,{}).get('name')
    if not isinstance(name,str) or not name.lower().endswith('.sng'):
        raise ValueError('Keine SNG-Datei abrufbar für die Liedvorschau.')
    if request.is_set():raise DownloadCancelled()
    scoped=copy(client)
    def confirm(info):
        return not request.is_set() and info.name==name and info.limit==PREVIEW_LIMIT
    confirm.available=lambda:not request.is_set()
    scoped.confirm_download=confirm
    with TemporaryDirectory(prefix='worship-ct-preview-') as temp:
        dest=Path(temp)/'song.sng'
        scoped.download_file(url,dest,limit=PREVIEW_LIMIT,name=name,purpose='Liedvorschau: '+title+' · '+label)
        if request.is_set():raise DownloadCancelled()
        raw=dest.read_bytes()
        parsed=song(raw)
        if not any(x.get('text','').strip() for x in parsed.get('sections',[])):
            raise ValueError('Kein Liedtext in der SongBeamer-Datei.')
        origin=getattr(client,'song_file_origins',{}).get((int(item['id']),url))
        if origin:parsed['churchtools_origin']=dict(origin,sha256=digest(raw))
        parsed['metadata'].setdefault('Title',title)
        return parsed
