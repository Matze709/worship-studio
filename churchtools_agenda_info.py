"""Read-only ChurchTools agenda modification metadata for the event picker."""
import datetime
import queue
import threading
from urllib.error import HTTPError


def agenda_modified_label(agenda, tz=None):
    """Use only the agenda's own meta.modifiedDate, not event/song timestamps."""
    meta=agenda.get('meta') if isinstance(agenda,dict) else None
    raw=meta.get('modifiedDate') if isinstance(meta,dict) else None
    if isinstance(raw,str):
        try:
            stamp=datetime.datetime.fromisoformat(raw.replace('Z','+00:00'))
            if stamp.tzinfo is not None:
                return 'Zuletzt geändert: '+stamp.astimezone(tz).strftime('%d.%m.%Y · %H:%M Uhr')
        except (ValueError,OverflowError,OSError):
            pass
    return 'Letzte Änderung: nicht verfügbar'


def read_agenda_label(client,event_id):
    try:
        return agenda_modified_label(client.agenda_preview(event_id))
    except HTTPError as exc:
        if exc.code==404:return 'Kein Ablaufplan verfügbar'
        if exc.code in (401,403):return 'Letzte Änderung: keine Leseberechtigung'
    except Exception:
        pass
    return 'Letzte Änderung: nicht abrufbar'


class AgendaInfoLoader:
    """Bounded daemon workers; results are consumed by the GUI thread only."""
    def __init__(self,client,events,workers=3):
        self.results=queue.Queue()
        self.cancelled=threading.Event()
        self.jobs=queue.Queue()
        self.total=len(events)
        for index,event in enumerate(events):
            self.jobs.put((index,event.get('id')))
        for _ in range(min(self.total,max(1,workers))):
            threading.Thread(target=self._work,args=(client,),daemon=True).start()

    def cancel(self):
        self.cancelled.set()

    def _work(self,client):
        while not self.cancelled.is_set():
            try:index,event_id=self.jobs.get_nowait()
            except queue.Empty:return
            label=read_agenda_label(client,event_id)
            if not self.cancelled.is_set():
                self.results.put((index,label))
