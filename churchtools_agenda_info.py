"""Read-only ChurchTools agenda modification metadata for the event picker."""
import datetime
from concurrent.futures import Future
import queue
import threading
from urllib.error import HTTPError


def _person_name(person):
    if not isinstance(person,dict):return None
    def clean(value):return ' '.join(value.split())[:160] if isinstance(value,str) else ''
    name=' '.join(filter(None,(clean(person.get('firstName')),clean(person.get('lastName')))))
    return name or clean(person.get('displayName')) or clean(person.get('name')) or None


def _person_id(person):
    if isinstance(person,dict):person=person.get('id')
    if isinstance(person,bool):return None
    if isinstance(person,(int,str)):
        try:
            identifier=int(person)
            if identifier>0 and str(person).isdigit():return identifier
        except (ValueError,TypeError):pass
    return None


def agenda_modified_label(agenda, tz=None, resolve_person=None):
    """Use only the agenda's own modification metadata, never event/song editors."""
    meta=agenda.get('meta') if isinstance(agenda,dict) else None
    raw=meta.get('modifiedDate') if isinstance(meta,dict) else None
    if isinstance(raw,str):
        try:
            stamp=datetime.datetime.fromisoformat(raw.replace('Z','+00:00'))
            if stamp.tzinfo is not None:
                label='Zuletzt geändert: '+stamp.astimezone(tz).strftime('%d.%m.%Y · %H:%M Uhr')
                person=meta.get('modifiedPerson')
                name=_person_name(person)
                identifier=_person_id(person) or _person_id(meta.get('modifiedPersonId'))
                if not name and identifier and resolve_person:
                    try:name=resolve_person(identifier)
                    except Exception:pass
                return label+(' · von '+name if name else ' · Bearbeiter nicht verfügbar')
        except (ValueError,OverflowError,OSError):
            pass
    return 'Letzte Änderung: nicht verfügbar'


def read_agenda_label(client,event_id,resolve_person=None):
    try:
        if resolve_person is None:resolve_person=lambda identifier:_person_name(client.get('/persons/'+str(identifier)))
        return agenda_modified_label(client.agenda_preview(event_id),resolve_person=resolve_person)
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
        self._people={};self._people_lock=threading.Lock()
        self.total=len(events)
        for index,event in enumerate(events):
            self.jobs.put((index,event.get('id')))
        for _ in range(min(self.total,max(1,workers))):
            threading.Thread(target=self._work,args=(client,),daemon=True).start()

    def cancel(self):
        self.cancelled.set()

    def _resolve_person(self,client,identifier):
        # Share lookups across agenda workers, including failures, for this
        # refresh only. Do not fetch the complete membership directory or
        # retain personal information across refreshes.
        with self._people_lock:
            future=self._people.get(identifier)
            first=future is None
            if first:future=self._people[identifier]=Future()
        if first:
            name=None
            try:
                if not self.cancelled.is_set():name=_person_name(client.get('/persons/'+str(identifier)))
            except Exception:pass
            finally:future.set_result(name)
        return future.result()

    def _work(self,client):
        while not self.cancelled.is_set():
            try:index,event_id=self.jobs.get_nowait()
            except queue.Empty:return
            label=read_agenda_label(client,event_id,lambda identifier:self._resolve_person(client,identifier))
            if not self.cancelled.is_set():
                self.results.put((index,label))
