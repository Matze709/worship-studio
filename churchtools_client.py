import datetime
import json
import ssl
import urllib.request
import urllib.parse
import certifi
from download_confirmation import DownloadInfo, DownloadBatch, DownloadCancelled, DownloadSkipped, byte_count, metadata_size
from media_library import (IMAGE_TYPES as IMAGE_EXTENSIONS, PRESENTATION_TYPES as PRESENTATION_EXTENSIONS,
                           AUDIO_TYPES as AUDIO_EXTENSIONS, VIDEO_TYPES as VIDEO_EXTENSIONS,
                           TYPES as MEDIA_EXTENSIONS, MAX_TOTAL as ATTACHMENT_TOTAL_LIMIT)

# Use the existing local-media format registry for both download planning and
# import. SNG files can also be attached directly to an event.
ATTACHMENT_EXTENSIONS=MEDIA_EXTENSIONS|{'.sng'}
def attachment_limit(suffix):
    if suffix=='.sng':return 4*1024*1024
    if suffix in AUDIO_EXTENSIONS|VIDEO_EXTENSIONS:return 200*1024*1024
    return 50*1024*1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class ChurchTools:
    def __init__(self,url,token,confirm_download=None):
        u=urllib.parse.urlsplit(url.strip())
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path.rstrip('/') not in ('','/api'):
            raise ValueError('Bitte die HTTPS-Adresse der ChurchTools-Instanz eingeben.')
        self.base='https://'+u.netloc+'/api'
        self.token=token.strip()
        if not self.token:raise ValueError('Login-Token fehlt.')
        self.confirm_download=confirm_download
        self.file_download_metadata={}
    def get_response(self,path):
        req=urllib.request.Request(self.base+path,headers={'Authorization':'Login '+self.token,'Accept':'application/json'})
        opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
        with opener.open(req,timeout=15) as response:
            raw=response.read(10*1024*1024+1)
        if len(raw)>10*1024*1024:raise ValueError('ChurchTools-Antwort zu groß.')
        return json.loads(raw)
    def get(self,path):
        return self.get_response(path)['data']
    def songs(self):
        result=[];seen=set()
        for page in range(1,201):
            response=self.get_response('/songs?'+urllib.parse.urlencode({'page':page,'limit':100}))
            items=response.get('data')
            if not isinstance(items,list):raise ValueError('Ungültige ChurchTools-Liederliste.')
            if not items:return result
            count=0
            for item in items:
                if not isinstance(item,dict) or item.get('id') is None:continue
                key=str(item['id'])
                if key in seen:continue
                seen.add(key);result.append(item);count+=1
            if not count:raise ValueError('ChurchTools wiederholt eine Ergebnisseite.')
            pagination=(response.get('meta') or {}).get('pagination') or {}
            last=pagination.get('lastPage') or pagination.get('totalPages')
            if last is not None and page>=int(last):return result
        raise ValueError('ChurchTools-Liederliste überschreitet das Seitenlimit.')

    def song_files(self,item,arrangement_id=None):
        from urllib.error import HTTPError
        song_id=int(item['id'])
        files=[];seen=set();errors=[]
        self.song_file_origins=getattr(self,'song_file_origins',{})
        def collect(entries,label,arrangement_id=None):
            if not isinstance(entries,list):return
            for file in entries:
                if not isinstance(file,dict):continue
                if isinstance(file.get('file'),dict):file={**file,**file['file']}
                if str(file.get('type','')).casefold() in ('link','url'):continue
                url=file.get('fileUrl') or file.get('url') or file.get('downloadUrl')
                names=[str(file.get(k) or '') for k in ('filename','fileName','name')]
                if isinstance(url,str):
                    parsed=urllib.parse.urlsplit(url)
                    names.append(urllib.parse.unquote(parsed.path.rsplit('/',1)[-1]))
                    names.extend(urllib.parse.parse_qs(parsed.query).get('filename',[]))
                name=next((n for n in names if n.lower().endswith('.sng')),None)
                if name and isinstance(url,str) and url and url not in seen:
                    origin=urllib.parse.urlsplit(self.base)
                    target=urllib.parse.urlsplit(urllib.parse.urljoin(self.base+'/',url))
                    if (target.scheme,target.hostname,target.port or 443)!=(origin.scheme,origin.hostname,origin.port or 443) or target.username or target.password:continue
                    seen.add(url);files.append((label+' · '+name,url))
                    self.file_download_metadata[url]={'name':name,'size':metadata_size(file)}
                    if arrangement_id is not None:self.song_file_origins[(song_id,url)]={'base':self.base,'song_id':song_id,'arrangement_id':arrangement_id,'filename':name,'file_id':file.get('id')}
        def get_optional(path,label):
            try:return self.get(path)
            except HTTPError as exc:
                if exc.code not in (400,403,404,405,422):raise
                errors.append((label,exc.code));return None
        def embedded(obj,label,arrangement_id=None):
            if isinstance(obj,dict):
                for field in ('files','attachments','links'):
                    collect(obj.get(field),label,arrangement_id)
        # The catalog does not necessarily include arrangements. Fetch them
        # explicitly rather than relying on the optional generic song domain.
        if arrangement_id is None:embedded(item,'Lied')
        arrangements={}
        def merge(items):
            if isinstance(items,dict):items=items.get('arrangements') or []
            if not isinstance(items,list):return
            for entry in items:
                if not isinstance(entry,dict) or entry.get('id') is None:continue
                identifier=int(entry['id'])
                arrangements[identifier]={**arrangements.get(identifier,{}),**entry}
        merge(item.get('arrangements'))
        if isinstance(item.get('arrangement'),dict):merge([item['arrangement']])
        merge(get_optional('/songs/'+str(song_id)+'/arrangements','Arrangements'))
        if not arrangements:
            detail=get_optional('/songs/'+str(song_id),'Lieddetails')
            if arrangement_id is None:embedded(detail,'Lied')
            if isinstance(detail,dict):merge(detail.get('arrangements'))
        if arrangement_id is not None:
            identifier=int(arrangement_id)
            arrangements={identifier:arrangements.get(identifier,{})}
        for identifier,arrangement in arrangements.items():
            label=str(arrangement.get('name') or 'Arrangement')
            before=len(files)
            embedded(arrangement,label,identifier)
            # Some versions expose files on the arrangement detail only.
            if len(files)==before:
                detail=get_optional('/songs/'+str(song_id)+'/arrangements/'+str(identifier),label+' Details')
                embedded(detail,label,identifier)
            # Generic file API is a compatibility fallback, not a prerequisite.
            if len(files)==before:
                collect(get_optional('/files/song_arrangement/'+str(identifier),label+' Dateien'),label,identifier)
        if not files and arrangement_id is None:
            collect(get_optional('/files/song/'+str(song_id),'Lieddateien'),'Lied')
        if not files and errors:
            details=', '.join(dict.fromkeys(label+': HTTP '+str(code) for label,code in errors))
            raise ValueError('Keine SNG-Datei abrufbar ('+details+'). Prüfe die Datei im Arrangement und die Leserechte.')
        return files

    def calendars(self):
        data=self.get('/calendars')
        if not isinstance(data,list):raise ValueError('Ungültige ChurchTools-Kalenderliste.')
        return data

    def calendar_appointments(self,ids,start,end):
        from churchtools_weekly import identifier
        safe=list(dict.fromkeys(identifier(n) for n in ids))
        if not safe or None in safe:raise ValueError('Bitte gültige Kalender auswählen.')
        if start>end:raise ValueError('Ungültiger Kalenderzeitraum.')
        query=[('calendar_ids[]',n) for n in safe]+[('from',start.isoformat()),('to',end.isoformat())]
        result=[]
        for page in range(1,201):
            params=query+([('page',page)] if page>1 else [])
            response=self.get_response('/calendars/appointments?'+urllib.parse.urlencode(params))
            data=response.get('data')
            if not isinstance(data,list):raise ValueError('Ungültige ChurchTools-Terminliste.')
            result.extend(data)
            if len(result)>10000:raise ValueError('Zu viele Kalendertermine.')
            pagination=(response.get('meta') or {}).get('pagination') or {}
            last=pagination.get('lastPage') or pagination.get('totalPages')
            if not data or last is None or page>=int(last):return result
        raise ValueError('ChurchTools-Terminliste überschreitet das Seitenlimit.')

    def events(self):
        today=datetime.date.today()
        data=self.get('/events?'+urllib.parse.urlencode({'from':today.isoformat(),'to':(today+datetime.timedelta(days=60)).isoformat()}))
        return sorted(data,key=lambda e:e.get('startDate') or '')
    def agenda(self,event_id,event_name=None):
        # The selected agenda is imported content, not merely a catalog lookup.
        import tempfile
        from pathlib import Path
        identifier=int(event_id)
        with tempfile.TemporaryDirectory(prefix='worship-ct-agenda-') as tmp:
            path=Path(tmp)/'agenda.json'
            self.download_file(self.base+'/events/'+str(identifier)+'/agenda',path,limit=10*1024*1024,
                               name='Ablaufplan: '+str(event_name or identifier)+' (JSON)',
                               purpose='ChurchTools-Ablauf importieren',allow_json=True)
            return json.loads(path.read_bytes())['data']

    def agenda_with_sermon(self,event_id,event_name=None,*,preview=False):
        agenda=self.agenda_preview(event_id) if preview else self.agenda(event_id,event_name)
        try:
            groups=self.get('/servicegroups')
            if not isinstance(groups,list):raise ValueError('Ungültige Dienstgruppenliste.')
            sermon_ids={str(g['id']) for g in groups if isinstance(g,dict) and 'id' in g and str(g.get('name','')).strip().casefold()=='predigt'}
            agenda['_sermon_group_ids']=sorted(sermon_ids)
            if not sermon_ids:agenda['_sermon_warning']='Dienstgruppe „Predigt“ nicht gefunden oder nicht sichtbar.'
        except (OSError,ValueError,TypeError,KeyError):
            agenda['_sermon_warning']='Dienstgruppe „Predigt“ konnte nicht gelesen werden.'
        return agenda

    def agenda_preview(self,event_id):
        # Reading the selected event metadata discovers the attachment list.
        return self.get('/events/'+str(int(event_id))+'/agenda')

    def event_files(self,event_id):
        files=self.get('/files/service/'+str(int(event_id)))
        if not isinstance(files,list):raise ValueError('Unerwartete Antwort für Event-Anhänge.')
        return files

    def download_file(self,url,destination,limit=50*1024*1024,*,name=None,purpose=None,size_hint=None,allow_json=False):
        info,transfer=self._prepare_download(url,destination,limit,name=name,purpose=purpose,size_hint=size_hint,allow_json=allow_json)
        if self.confirm_download(info) is not True:raise DownloadCancelled()
        return transfer()

    def download_batch(self,requests):
        """Prepare every candidate before displaying one exclusive approval."""
        prepared={};errors={};remaining=ATTACHMENT_TOTAL_LIMIT
        for key,(url,dest,options) in requests.items():
            try:
                info,transfer=self._prepare_download(url,dest,**options)
                budget=info.size if info.size is not None else info.limit
                if budget>remaining:raise ValueError('Gesamtlimit für Downloads erreicht.')
                remaining-=budget;prepared[key]=(info,transfer)
            except DownloadCancelled:raise
            except Exception as exc:errors[key]=exc
        if prepared:
            selection=self.confirm_download(DownloadBatch(tuple(info for info,_ in prepared.values())))
            if selection is True:selection=tuple(range(len(prepared)))
            if not isinstance(selection,tuple) or any(type(i) is not int or not 0<=i<len(prepared) for i in selection):raise DownloadCancelled()
            for i,(key,(_,transfer)) in enumerate(prepared.items()):
                if i not in selection:errors[key]=DownloadSkipped();continue
                try:transfer()
                except DownloadCancelled:raise
                except Exception as exc:errors[key]=exc
        return errors

    def _prepare_download(self,url,destination,limit=50*1024*1024,*,name=None,purpose=None,size_hint=None,allow_json=False,song_title=''):
        """Inspect headers only, obtain explicit user consent, then stream a local file.
        No caller (including automatic verification) can bypass this gate.
        """
        import http.cookiejar
        import os
        import tempfile
        from pathlib import Path
        from urllib.error import HTTPError,URLError
        origin=urllib.parse.urlsplit(self.base)
        root=urllib.parse.urlunsplit((origin.scheme,origin.netloc,'/','',''))
        def checked(url,base):
            target=urllib.parse.urlsplit(urllib.parse.urljoin(base,url))
            if (target.scheme,target.hostname,target.port or 443)!=(origin.scheme,origin.hostname,origin.port or 443) or target.username or target.password:
                raise ValueError('Externer Download oder Weiterleitung blockiert.')
            return target.geturl()
        target=checked(url,root)
        confirm=self.confirm_download
        if not callable(confirm) or not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
        metadata=self.file_download_metadata.get(url,{})
        name=name or metadata.get('name') or urllib.parse.unquote(urllib.parse.urlsplit(target).path.rsplit('/',1)[-1]) or 'Datei'
        fallback=byte_count(size_hint) if size_hint is not None else metadata.get('size')
        purpose=purpose or 'Datei aus ChurchTools'
        cookies=http.cookiejar.CookieJar()
        opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPCookieProcessor(cookies),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
        def request(url,accept,method='GET',trace=None,expected=None):
            visited=[url]
            if trace is not None:trace.append(url)
            for _ in range(6):
                req=urllib.request.Request(url,method=method,headers={'Authorization':'Login '+self.token,'Accept':accept,'Accept-Encoding':'identity'})
                try:return opener.open(req,timeout=30),url
                except HTTPError as exc:
                    if exc.code not in (301,302,303,307,308):raise
                    location=exc.headers.get('Location');exc.close()
                    if not location:raise ValueError('Weiterleitung ohne Ziel.')
                    next_url=checked(location,url)
                    if expected is not None and (len(visited)>=len(expected) or next_url!=expected[len(visited)]):
                        raise ValueError('Downloadziel wurde geändert. Bitte erneut anfordern.')
                    url=next_url;visited.append(url)
                    if trace is not None:trace.append(url)
            raise ValueError('Zu viele Weiterleitungen.')
        def establish_session():
            # Only connection metadata, not the requested file.
            response,_=request(self.base+'/whoami?with_session=true','application/json')
            with response:response.read(1024*1024)
        def error_page(headers):
            kind=headers.get('Content-Type','').lower()
            return 'text/html' in kind or ('application/json' in kind and not allow_json)
        accept='application/json' if allow_json else '*/*'
        def probe():
            route=[]
            response,resolved=request(target,accept,'HEAD',trace=route)
            with response:
                if error_page(response.headers):return None,resolved,True,route
                return byte_count(response.headers.get('Content-Length')),resolved,False,route
        # No body is read, and no GET for the file is issued to discover its size.
        size=None;resolved=target;head_ok=False;session=False;head_route=None
        try:
            size,resolved,needs_session,head_route=probe()
            if needs_session:
                establish_session();session=True;size,resolved,again,head_route=probe()
                head_ok=not again
            else:head_ok=True
        except HTTPError as exc:
            code=exc.code;exc.close()
            if code in (401,403) and not session:
                try:
                    establish_session();session=True;size,resolved,again,head_route=probe();head_ok=not again
                except HTTPError as second:second.close()
                except (URLError,TimeoutError):pass
        except (URLError,TimeoutError):pass
        if not head_ok:resolved=target;head_route=None
        size_origin='header' if size is not None else 'metadata' if fallback is not None else ''
        if size is None:size=fallback
        if size is not None and size>limit:raise ValueError('Datei überschreitet das Downloadlimit.')
        info=DownloadInfo(name,purpose,target,resolved,size,limit,size_origin,song_title)
        allowed=min(limit,size) if size is not None else limit
        def transfer():
            if not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
            total=0;temporary=None
            try:
                response,actual=request(target,accept,expected=head_route)
                with response:
                    if error_page(response.headers):raise ValueError('Server lieferte eine Anmelde- oder Fehlerseite statt der Datei.')
                    if head_ok and actual!=resolved:raise ValueError('Downloadziel wurde geändert. Bitte erneut anfordern.')
                    length=byte_count(response.headers.get('Content-Length'))
                    if length is not None and length>allowed:raise ValueError('Dateigröße überschreitet die bestätigte Größe. Bitte erneut anfordern.')
                    # Never publish an incomplete file; preserve an existing destination.
                    dest=Path(destination)
                    with tempfile.NamedTemporaryFile(mode='wb',dir=dest.parent,prefix='.worship-download-',delete=False) as out:
                        temporary=Path(out.name)
                        while True:
                            if not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
                            chunk=response.read(min(65536,allowed-total+1))
                            if not chunk:break
                            total+=len(chunk)
                            if total>allowed:raise ValueError('Dateigröße überschreitet die bestätigte Größe. Bitte erneut anfordern.')
                            out.write(chunk)
                    if not total:raise ValueError('Datei ist leer.')
                    if length is not None and total!=length:raise ValueError('Download unvollständig.')
                    if not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
                    os.replace(temporary,dest);temporary=None
                return total
            finally:
                if temporary is not None:temporary.unlink(missing_ok=True)
        def approved_transfer():
            try:return transfer()
            except HTTPError as exc:
                if exc.code not in (401,403) or session:raise
                exc.close()
            except ValueError as exc:
                if session or 'Anmelde- oder Fehlerseite' not in str(exc):raise
            # Legacy authorization retry belongs to the same explicitly approved file.
            if not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
            establish_session()
            return transfer()
        return info,approved_transfer


def attachment_metadata(item):
    """Normalize ChurchTools file metadata without trusting paths or URLs."""
    from pathlib import PurePosixPath
    if not isinstance(item,dict):return None
    raw=str(item.get('filename') or item.get('fileName') or item.get('name') or '')
    if not raw or urllib.parse.urlsplit(raw).scheme in ('http','https') or str(item.get('type','')).lower() in ('link','url'):
        return None
    name=PurePosixPath(raw.replace(chr(92),'/')).name
    display=str(item.get('name') or name)
    suffix=PurePosixPath(name).suffix.lower()
    if suffix not in ATTACHMENT_EXTENSIONS:
        # Some instances send a display title and a filename separately.
        # Inspect both filename spellings before falling back to the title.
        for value in (item.get('filename'),item.get('fileName'),display):
            candidate=PurePosixPath(str(value or '').replace(chr(92),'/')).suffix.lower()
            if candidate in ATTACHMENT_EXTENSIONS:
                suffix=candidate;break
    url=item.get('fileUrl') or item.get('downloadUrl') or item.get('url')
    if not isinstance(url,str) or not url:return None
    return display,suffix,url

def attachment_download_name(item,name,suffix):
    """Use the metadata filename which actually supplied the supported extension."""
    from pathlib import PurePosixPath
    for value in (item.get('filename'),item.get('fileName'),name):
        basename=PurePosixPath(str(value or '').replace(chr(92),'/')).name
        if basename and PurePosixPath(basename).suffix.lower()==suffix:return basename
    return name

def import_event_attachments(client,event_id,data_home,import_image,import_presentation,*,files=None,download=None,presentation_modes=None):
    """Fetch supported uploads into local media; isolate per-file failures."""
    import tempfile
    from pathlib import Path
    rows=[];warnings=[];remaining=ATTACHMENT_TOTAL_LIMIT
    try:files=client.event_files(event_id) if files is None else files
    except Exception:
        return rows,['Event-Anhänge konnten nicht abgerufen werden (Verbindung oder Berechtigung prüfen).']
    if len(files)>30:warnings.append('Nur die ersten 30 Anhänge werden geprüft.')
    for item in files[:30]:
        try:
            meta=attachment_metadata(item)
        except (ValueError,TypeError):
            meta=None
        if not meta:
            warnings.append('Ein Link oder Anhang ohne Dateiinformationen wurde übersprungen.');continue
        name,suffix,url=meta
        if suffix not in ATTACHMENT_EXTENSIONS:
            warnings.append(name+': Dateiformat nicht unterstützt.');continue
        if remaining<=0:
            warnings.append(name+': Gesamtlimit erreicht.');continue
        try:
            with tempfile.TemporaryDirectory(prefix='worship-ct-') as temp:
                # The actual temporary name is independent of untrusted metadata.
                source=Path(temp)/('Anhang'+suffix)
                remaining-=(download or client.download_file)(url,source,limit=min(attachment_limit(suffix),remaining),name=attachment_download_name(item,name,suffix),purpose='Veranstaltungsanhang: '+name,size_hint=metadata_size(item))
                display=Path(name.replace(chr(92),'/')).name
                title=(Path(display).stem if Path(display).suffix.lower()==suffix else display) or 'Event-Anhang'
                if suffix in IMAGE_EXTENSIONS:
                    dest=import_image(source)
                    row={'kind':'image','title':title,'path':str(dest)}
                    meta_path=Path(str(dest)+'.json')
                    meta_path.write_text(json.dumps({'title':title},ensure_ascii=False),encoding='utf-8')
                elif suffix in AUDIO_EXTENSIONS|VIDEO_EXTENSIONS:
                    # Copy the original to the normal media library. The
                    # temporary download is deleted; the plan needs a durable path.
                    from media_library import import_medium,media_row
                    dest=import_medium(source,data_home,import_image,import_presentation,title=title)
                    row=media_row(dest)
                    row['source_name']=name
                elif suffix=='.sng':
                    from importer import song
                    parsed=song(source.read_bytes())
                    if not any(sec.get('text','').strip() for sec in parsed.get('sections',[])):
                        raise ValueError('Kein Liedtext in der .sng-Datei.')
                    title=parsed['metadata'].get('Title') or title
                    parsed['metadata']['Title']=title
                    row={'kind':'song','title':title,'song':parsed,'source_name':name}
                else:
                    # Reject VBA-containing PowerPoint packages before conversion.
                    if suffix=='.pptx':
                        import zipfile
                        with zipfile.ZipFile(source) as archive:
                            if any('vbaproject' in member.casefold() for member in archive.namelist()):
                                raise ValueError('Makros werden nicht importiert.')
                    if presentation_modes is not None and suffix in ('.ppt','.pptx'):
                        from presentation_import import import_with_mode
                        row=import_with_mode(source,data_home,presentation_modes.get(url),import_presentation)
                    else:row=import_presentation(source,data_home)
                    row.update(title=title,source_name=name)
                row['churchtools_attachment']=True
                rows.append(row)
        except DownloadSkipped:
            # A deliberately deselected file is not an import error.
            continue
        except Exception as exc:
            from urllib.error import HTTPError,URLError
            if isinstance(exc,DownloadCancelled):detail=str(exc)
            elif isinstance(exc,HTTPError):detail=f'HTTP {exc.code} (Download verweigert oder Datei nicht erreichbar)'
            elif isinstance(exc,URLError):detail='Netzwerk- oder TLS-Fehler'
            elif isinstance(exc,ValueError) and str(exc) in ('Externer Download oder Weiterleitung blockiert.','Server lieferte eine Anmelde- oder Fehlerseite statt der Datei.','Datei überschreitet das Downloadlimit.','Datei ist leer.','Zu viele Weiterleitungen.','Weiterleitung ohne Ziel.','Downloadziel wurde geändert. Bitte erneut anfordern.','Dateigröße überschreitet die bestätigte Größe. Bitte erneut anfordern.','Download unvollständig.','Gesamtlimit für Downloads erreicht.','Kein Liedtext in der .sng-Datei.','Makros werden nicht importiert.'):detail=str(exc)
            else:detail='Datei konnte nicht verarbeitet werden ('+type(exc).__name__+')'
            warnings.append(name+': '+detail)
    if rows:
        rows.insert(0,{'kind':'heading','title':'Event-Anhänge','project':False,'churchtools_attachment_group':True,
                       'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56})
    return rows,warnings


def import_agenda_files(client,rows,event_id,with_files,data_home,import_image,import_presentation,*,attachment_files=None,presentation_modes=None):
    """Use only the current ChurchTools files, never a local title match."""
    import tempfile, shutil
    from pathlib import Path
    from importer import song
    from churchtools_writeback import digest
    warnings=[];requests={};song_rows={};attachments=[]
    with tempfile.TemporaryDirectory(prefix='worship-ct-import-') as tmp:
        def add(url,name,purpose,limit,size=None,*,song_title=''):
            # One transfer even if the same song occurs twice.
            if url not in requests:
                requests[url]=(url,Path(tmp)/str(len(requests)),dict(name=name,purpose=purpose,limit=limit,size_hint=size,song_title=song_title))
            return url
        for row in rows:
            if row.get('kind')!='song':continue
            row['song']=None
            origin=row.get('churchtools_origin') or {}
            try:
                sid=origin.get('song_id') or row.get('churchtools_song_id')
                if not sid:raise ValueError('Lied-ID fehlt in ChurchTools.')
                files=client.song_files({'id':sid},origin.get('arrangement_id'))
                if not files:raise ValueError('Keine .sng-Datei im ChurchTools-Arrangement gefunden.')
                if len(files)!=1:raise ValueError('Mehrere .sng-Dateien vorhanden – bitte in ChurchTools eindeutig zuordnen.')
                label,url=files[0];meta=client.file_download_metadata.get(url,{})
                key=add(url,meta.get('name') or label,'Lied: '+row['title'],4*1024*1024,meta.get('size'),song_title=row['title'])
                song_rows.setdefault(key,[]).append(row)
            except Exception as exc:
                row['warning']='ChurchTools: '+str(exc) if isinstance(exc,ValueError) else 'ChurchTools-Lieddatei nicht abrufbar.'
                warnings.append(row['title']+': '+row['warning'])
        if with_files:
            try:attachments=client.event_files(event_id) if attachment_files is None else attachment_files
            except Exception:warnings.append('Event-Anhänge konnten nicht abgerufen werden.')
            for item in attachments[:30]:
                try:meta=attachment_metadata(item)
                except (TypeError,ValueError):continue
                if not meta:continue
                name,suffix,url=meta
                if suffix in ATTACHMENT_EXTENSIONS:
                    add(url,attachment_download_name(item,name,suffix),'Veranstaltungsanhang: '+name,attachment_limit(suffix),metadata_size(item))
        errors=client.download_batch(requests)
        for key,linked_rows in song_rows.items():
            for row in linked_rows:
                if isinstance(errors.get(key),DownloadSkipped):
                    row['warning']='ChurchTools-Lieddatei nicht heruntergeladen (abgewählt).';continue
                try:
                    if key in errors:raise errors[key]
                    raw=requests[key][1].read_bytes();parsed=song(raw)
                    if not any(sec.get('text','').strip() for sec in parsed.get('sections',[])):raise ValueError('Kein Liedtext in der .sng-Datei.')
                    parsed['metadata'].setdefault('Title',row['title'])
                    origin=getattr(client,'song_file_origins',{}).get((int(row.get('churchtools_song_id') or row['churchtools_origin']['song_id']),key))
                    if origin:
                        parsed['churchtools_origin']=dict(origin,sha256=digest(raw))
                        row['churchtools_origin']=dict(parsed['churchtools_origin'])
                    row['song']=parsed;row['resolved_source']='churchtools';row.pop('warning',None)
                except Exception as exc:
                    row['warning']='ChurchTools-Lieddatei konnte nicht geladen werden: '+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__)
                    warnings.append(row['title']+': '+row['warning'])
        def downloaded(url,dest,limit,**kwargs):
            if url in errors:raise errors[url]
            source=requests[url][1];size=source.stat().st_size
            if size>limit:raise ValueError('Datei überschreitet das Downloadlimit.')
            shutil.copyfile(source,dest);return size
        extra,attachment_warnings=import_event_attachments(client,event_id,data_home,import_image,import_presentation,files=attachments,download=downloaded,presentation_modes=presentation_modes)
        return extra,warnings+attachment_warnings


def sermon_references(note,book_aliases,versions,*,default_translation=""):
    """Parse explicit scripture lines only; never turn sermon prose into slides."""
    import re
    import unicodedata
    from bible_import import match_translation, translation_identity, BIBLE_VERSE_RANGE, has_partial_verse
    from html.parser import HTMLParser
    class Text(HTMLParser):
        def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
        def handle_data(self,data):self.parts.append(data)
        def handle_starttag(self,tag,attrs):
            if tag in ('br','p','div','li'):self.parts.append('\n')
        def handle_endtag(self,tag):
            if tag in ('p','div','li'):self.parts.append('\n')
    parser=Text();parser.feed(note)
    # CT rich-text and pasted references may contain nonbreaking spaces,
    # soft hyphens, zero-width marks, brackets or Unicode range punctuation.
    normalized=unicodedata.normalize('NFKC',''.join(parser.parts))
    normalized=normalized.translate({ord(c):None for c in '\u00ad\u200b\u200e\u200f\ufeff'})
    normalized=normalized.translate(str.maketrans('—–−','---'))
    lines=[' '.join(line.split()) for line in normalized.splitlines() if line.strip()]
    def resolve(raw):return match_translation(raw,versions)
    # Normalize common compact book abbreviations for the existing Bible renderer.
    short_books={'offb':66,'off':66,'offenb':66,'apok':66,'rev':66,'matth':40,'mat':40,'mark':41,'luk':42,'jn':43,'jhn':43,
                 'apg':44,'röm':45,'roem':45,'rom':45,'gal':48,'eph':49,'phil':50,'kol':51,'hebr':58,'heb':58,'jak':59,
                 'ps':19,'spr':20,'pred':21,'jes':23,'jer':24,'hes':26,'ez':26,'dan':27,'hos':28,'mal':39,
                 '1kor':46,'2kor':47,'1thess':52,'2thess':53,'1tim':54,'2tim':55,'1petr':60,'2petr':61,
                 '1joh':62,'2joh':63,'3joh':64,'1mos':1,'2mos':2,'3mos':3,'4mos':4,'5mos':5}
    def book_key(value):return re.sub(r'[.\s-]+','',value.casefold())
    canonical={}
    for name,number in book_aliases.items():canonical.setdefault(number,name)
    compact={book_key(name):number for name,number in book_aliases.items()}
    compact.update({name:number for name,number in short_books.items() if number in canonical})
    def book_name(value):
        if value.casefold() in book_aliases:return value
        number=compact.get(book_key(value))
        if number is None:return None
        name=canonical[number]
        return name[0].upper()+name[1:] if not name[0].isdigit() else name[:3]+name[3:4].upper()+name[4:]
    def explicit_suffix(value):
        # Unknown bare identifiers are retained if they look like version codes,
        # never guessed from normal prose.
        return bool(resolve(value) or translation_identity(value,strict=True) or re.fullmatch(r'[A-ZÄÖÜ]{2,12}|[A-Za-zÄÖÜäöü]{2,12}[ .-]?\d{2,4}',value))
    pending=[];result=[];warnings=[]
    for line in lines:
        match=re.fullmatch(r'Aus\s+(.+)',line,re.I)
        standalone=line.strip('()[] ')
        if pending and (match or resolve(standalone) or translation_identity(standalone,strict=True) or (line.startswith(('(', '[')) and line.endswith((')', ']')) and explicit_suffix(standalone))):
            raw=match[1].strip() if match else standalone
            version=resolve(raw)
            if version:result.extend(ref+' ('+version+')' if not ref.endswith(')') else ref for ref in pending)
            else:
                warnings.append(('Bibelübersetzung nicht installiert oder nicht eindeutig: ' if translation_identity(raw,strict=True) else 'Bibelübersetzung nicht installiert: ')+raw)
                # Do not silently substitute the default for an explicit but
                # unavailable (or syntactically invalid) translation.
                if any(ch in raw for ch in '();'):
                    result.extend(ref for ref in pending if ref.endswith(')'))
                else:result.extend(ref+' ('+raw+')' if not ref.endswith(')') else ref for ref in pending)
            pending=[];continue
        refs=[]
        for part in line.split(';'):
            part=re.sub(r'^Bibel:\s*','',part.strip(),flags=re.I)
            part=re.sub(r'\[([^\[\]]+)\]$',r'(\1)',part)
            part=re.sub(r'\s*([,:])\s*(?=\d)',r'\1',part)
            base=r'(.+?)\s*(\d+)'+BIBLE_VERSE_RANGE
            m=re.fullmatch(base+r'(?:\s*\(([^()]+)\))?',part)
            if not m or not book_name(m[1]):
                inline=re.fullmatch(base+r'(?:\s*[,/-]\s*|\s+)(?:Aus\s+)?([^();]+)',part,re.I)
                if inline and book_name(inline[1]):
                    suffix=inline[5].strip()
                    # A trailing known version or explicitly introduced "Aus"
                    # is a version, not sermon prose.
                    if explicit_suffix(suffix) or re.search(r'\sAus\s*$',part[:inline.start(5)],re.I):
                        part=part[:inline.start(5)].rstrip(' ,/-')
                        part=re.sub(r'\s+Aus$','',part,flags=re.I)+' ('+suffix+')'
                        m=re.fullmatch(base+r'\s*\(([^()]+)\)',part)
            if not m or not book_name(m[1]) or (m[4] and int(m[4])<int(m[3])):
                refs=[];break
            explicit=m[5]
            ref=book_name(m[1])+' '+part[m.start(2):]
            if explicit:
                version=resolve(explicit)
                if version:ref=ref[:ref.rfind('(')].rstrip()+' ('+version+')'
                else:
                    ref=ref[:ref.rfind('(')].rstrip()+' ('+explicit.strip()+')'
                    warnings.append(('Bibelübersetzung nicht installiert oder nicht eindeutig: ' if translation_identity(explicit,strict=True) else 'Bibelübersetzung nicht installiert: ')+explicit)
            refs.append(ref)
        if refs:pending.extend(refs)
        else:
            result.extend(pending);pending=[]
    result.extend(pending)
    result=[reference_with_import_default(ref,default_translation) for ref in result]
    for ref in result:
        if has_partial_verse(ref):warnings.append('Versabschnitt '+ref+': Es werden vollständige Verse angezeigt (Bibelmodul ohne Unterteilung in a/b).')
    return list(dict.fromkeys(result)),list(dict.fromkeys(warnings))


def reference_with_import_default(reference,translation):
    """Pin only references with no explicit version to the chosen CT default."""
    import re
    if not translation or any(c in translation for c in '();'):return reference
    from bible_import import BIBLE_VERSE_RANGE
    plain=r'(?:[1-5]\.?\s*)?[^\W\d_]+(?:[ .-]+[^\W\d_]+)*\s+\d+'+BIBLE_VERSE_RANGE
    return '; '.join(part+' ('+translation+')' if re.fullmatch(plain,part) else part
                     for part in (raw.strip() for raw in reference.split(';')))

def agenda_rows(agenda,lookup=lambda title:None,*,book_aliases=None,versions=(),sermon_warnings=None,default_translation="",include_sermon=True):
    rows=[]
    sermon_ids=set(agenda.get('_sermon_group_ids',[]))
    for item in agenda['items']:
        kind=item.get('type','')
        song=item.get('song') or {}
        if not isinstance(song,dict):song={}
        title=str(song.get('name') or song.get('title') or item.get('title') or item.get('name') or item.get('text') or 'Unbenannter Programmpunkt')
        if kind=='song':
            parsed=lookup(title)
            row={'kind':'song','title':title,'song':parsed}
            arrangement=item.get('arrangement') or song.get('arrangement') or {}
            aid=item.get('arrangementId') or song.get('arrangementId') or (arrangement.get('id') if isinstance(arrangement,dict) else arrangement or None)
            sid=item.get('songId') or song.get('songId') or song.get('id')
            row['churchtools_song']=True
            if sid:row['churchtools_song_id']=sid
            if sid:row['churchtools_origin']={'song_id':sid,'arrangement_id':aid}
            if not parsed:row['warning']='Lied aus ChurchTools noch nicht zugeordnet'
        elif title.casefold().startswith('bibel:'):
            ref=title.split(':',1)[1].strip()
            parsed,warnings=sermon_references(ref,book_aliases,versions,default_translation=default_translation) if book_aliases is not None else ([],[])
            if sermon_warnings is not None:sermon_warnings.extend(warnings)
            row={'kind':'bible_reference','title':title,'reference':'; '.join(parsed) if parsed else reference_with_import_default(ref,default_translation)}
        else:
            row={'kind':'heading','title':title,'project':False,'outputs':['Beamer'],'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56}
        if row.get('kind') == 'heading':
            row['churchtools_section'] = kind == 'header'
        rows.append(row)
        if book_aliases is None or not include_sermon:continue
        seen={row['reference'].casefold()} if row.get('kind')=='bible_reference' else set()
        for note in item.get('serviceGroupNotes') or []:
            if not isinstance(note,dict) or str(note.get('serviceGroupId')) not in sermon_ids or not isinstance(note.get('note'),str):continue
            refs,warnings=sermon_references(note['note'],book_aliases,versions,default_translation=default_translation)
            if sermon_warnings is not None:sermon_warnings.extend(warnings)
            for ref in refs:
                if ref.casefold() not in seen:
                    rows.append({'kind':'bible_reference','title':ref,'reference':ref})
                    seen.add(ref.casefold())
    if not rows:raise ValueError('Kein Ablauf vorhanden.')
    return rows
