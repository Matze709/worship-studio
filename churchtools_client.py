import datetime
import json
import ssl
import urllib.request
import urllib.parse
import certifi
from download_confirmation import DownloadInfo, DownloadCancelled, byte_count, metadata_size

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

    def song_files(self,item):
        from urllib.error import HTTPError
        song_id=int(item['id'])
        files=[];seen=set();errors=[]
        self.song_file_origins=getattr(self,'song_file_origins',{})
        def collect(entries,label,arrangement_id=None):
            if not isinstance(entries,list):return
            for file in entries:
                if not isinstance(file,dict):continue
                if str(file.get('type','')).casefold() in ('link','url'):continue
                url=file.get('fileUrl') or file.get('url') or file.get('downloadUrl')
                names=[str(file.get(k) or '') for k in ('filename','fileName','name')]
                if isinstance(url,str):names.append(urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit('/',1)[-1]))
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
        embedded(item,'Lied')
        arrangements={}
        def merge(items):
            if isinstance(items,dict):items=items.get('arrangements') or []
            if not isinstance(items,list):return
            for entry in items:
                if not isinstance(entry,dict) or entry.get('id') is None:continue
                identifier=int(entry['id'])
                arrangements[identifier]={**arrangements.get(identifier,{}),**entry}
        merge(item.get('arrangements'))
        merge(get_optional('/songs/'+str(song_id)+'/arrangements','Arrangements'))
        if not arrangements:
            detail=get_optional('/songs/'+str(song_id),'Lieddetails')
            embedded(detail,'Lied')
            if isinstance(detail,dict):merge(detail.get('arrangements'))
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
        if not files:
            collect(get_optional('/files/song/'+str(song_id),'Lieddateien'),'Lied')
        if not files and errors:
            details=', '.join(dict.fromkeys(label+': HTTP '+str(code) for label,code in errors))
            raise ValueError('Keine SNG-Datei abrufbar ('+details+'). Prüfe die Datei im Arrangement und die Leserechte.')
        return files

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

    def agenda_with_sermon(self,event_id,event_name=None):
        agenda=self.agenda(event_id,event_name)
        try:
            groups=self.get('/servicegroups')
            if not isinstance(groups,list):raise ValueError('Ungültige Dienstgruppenliste.')
            sermon_ids={str(g['id']) for g in groups if isinstance(g,dict) and 'id' in g and str(g.get('name','')).strip().casefold()=='predigt'}
            agenda['_sermon_group_ids']=sorted(sermon_ids)
            if not sermon_ids:agenda['_sermon_warning']='Dienstgruppe „Predigt“ nicht gefunden oder nicht sichtbar.'
        except (OSError,ValueError,TypeError,KeyError):
            agenda['_sermon_warning']='Dienstgruppe „Predigt“ konnte nicht gelesen werden.'
        return agenda

    def event_files(self,event_id):
        files=self.get('/files/service/'+str(int(event_id)))
        if not isinstance(files,list):raise ValueError('Unerwartete Antwort für Event-Anhänge.')
        return files

    def download_file(self,url,destination,limit=50*1024*1024,*,name=None,purpose=None,size_hint=None,allow_json=False):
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
        info=DownloadInfo(name,purpose,target,resolved,size,limit,size_origin)
        if confirm(info) is not True:raise DownloadCancelled()
        if not getattr(confirm,'available',lambda:True)():raise DownloadCancelled()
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


IMAGE_EXTENSIONS={'.png','.jpg','.jpeg','.bmp','.webp','.gif'}
PRESENTATION_EXTENSIONS={'.pdf','.pptx','.ppt'}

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
    if suffix not in IMAGE_EXTENSIONS|PRESENTATION_EXTENSIONS:
        suffix=PurePosixPath(display).suffix.lower()
    url=item.get('fileUrl') or item.get('url')
    if not isinstance(url,str) or not url:return None
    return display,suffix,url

def import_event_attachments(client,event_id,data_home,import_image,import_presentation):
    """Fetch supported uploads into local media; isolate per-file failures."""
    import tempfile
    from pathlib import Path
    rows=[];warnings=[];remaining=200*1024*1024
    try:files=client.event_files(event_id)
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
        if suffix not in IMAGE_EXTENSIONS|PRESENTATION_EXTENSIONS:
            warnings.append(name+': Dateiformat nicht unterstützt.');continue
        if remaining<=0:
            warnings.append(name+': Gesamtlimit erreicht.');continue
        try:
            with tempfile.TemporaryDirectory(prefix='worship-ct-') as temp:
                # The actual temporary name is independent of untrusted metadata.
                source=Path(temp)/('Anhang'+suffix)
                remaining-=client.download_file(url,source,limit=min(50*1024*1024,remaining),name=str(item.get('filename') or item.get('fileName') or name),purpose='Veranstaltungsanhang: '+name,size_hint=metadata_size(item))
                title=Path(name.replace(chr(92),'/')).stem or 'Event-Anhang'
                if suffix in IMAGE_EXTENSIONS:
                    dest=import_image(source)
                    row={'kind':'image','title':title,'path':str(dest)}
                    meta_path=Path(str(dest)+'.json')
                    meta_path.write_text(json.dumps({'title':title},ensure_ascii=False),encoding='utf-8')
                else:
                    # Reject VBA-containing PowerPoint packages before conversion.
                    if suffix=='.pptx':
                        import zipfile
                        with zipfile.ZipFile(source) as archive:
                            if any('vbaproject' in member.casefold() for member in archive.namelist()):
                                raise ValueError('Makros werden nicht importiert.')
                    row=import_presentation(source,data_home)
                    row.update(title=title,source_name=name)
                row['churchtools_attachment']=True
                rows.append(row)
        except Exception as exc:
            from urllib.error import HTTPError,URLError
            if isinstance(exc,DownloadCancelled):detail=str(exc)
            elif isinstance(exc,HTTPError):detail=f'HTTP {exc.code} (Download verweigert oder Datei nicht erreichbar)'
            elif isinstance(exc,URLError):detail='Netzwerk- oder TLS-Fehler'
            elif isinstance(exc,ValueError) and str(exc) in ('Externer Download oder Weiterleitung blockiert.','Server lieferte eine Anmelde- oder Fehlerseite statt der Datei.','Datei überschreitet das Downloadlimit.','Datei ist leer.','Zu viele Weiterleitungen.','Weiterleitung ohne Ziel.','Downloadziel wurde geändert. Bitte erneut anfordern.','Dateigröße überschreitet die bestätigte Größe. Bitte erneut anfordern.','Download unvollständig.'):detail=str(exc)
            else:detail='Datei konnte nicht verarbeitet werden ('+type(exc).__name__+')'
            warnings.append(name+': '+detail)
    if rows:
        rows.insert(0,{'kind':'heading','title':'Event-Anhänge','project':False,'churchtools_attachment_group':True,
                       'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56})
    return rows,warnings


def sermon_references(note,book_aliases,versions):
    """Parse explicit scripture lines only; never turn sermon prose into slides."""
    import re
    from html.parser import HTMLParser
    class Text(HTMLParser):
        def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
        def handle_data(self,data):self.parts.append(data)
        def handle_starttag(self,tag,attrs):
            if tag in ('br','p','div','li'):self.parts.append('\n')
        def handle_endtag(self,tag):
            if tag in ('p','div','li'):self.parts.append('\n')
    parser=Text();parser.feed(note)
    lines=[line.strip() for line in ''.join(parser.parts).splitlines() if line.strip()]
    def key(value):return ''.join(ch for ch in value.casefold() if ch.isalnum())
    version_map={key(v):v for v in versions}
    if 'schlachter2000' in version_map:version_map['sch2000']=version_map['schlachter2000']
    pending=[];result=[];warnings=[]
    for line in lines:
        match=re.fullmatch(r'Aus\s+(.+)',line,re.I)
        if match and pending:
            raw=match[1].strip()
            version=version_map.get(key(raw))
            if version:result.extend(ref+' ('+version+')' if not ref.endswith(')') else ref for ref in pending)
            else:
                warnings.append('Bibelübersetzung nicht installiert: '+raw)
                result.extend(ref+' ('+raw+')' if not ref.endswith(')') and not any(ch in raw for ch in '();') else ref for ref in pending)
            pending=[];continue
        refs=[]
        for part in line.split(';'):
            part=re.sub(r'^Bibel:\s*','',part.strip(),flags=re.I)
            m=re.fullmatch(r'(.+?)\s+(\d+)(?:[,:]\s*(\d+)(?:\s*[-–]\s*(\d+))?)?(?:\s*\(([^()]+)\))?',part)
            if not m or m[1].casefold() not in book_aliases or (m[4] and int(m[4])<int(m[3])):
                refs=[];break
            explicit=m[5]
            ref=part
            if explicit:
                version=version_map.get(key(explicit))
                if version:ref=part[:part.rfind('(')]+'('+version+')'
                else:warnings.append('Bibelübersetzung nicht installiert: '+explicit)
            refs.append(ref)
        if refs:pending.extend(refs)
        else:
            result.extend(pending);pending=[]
    result.extend(pending)
    return list(dict.fromkeys(result)),list(dict.fromkeys(warnings))

def agenda_rows(agenda,lookup=lambda title:None,*,book_aliases=None,versions=(),sermon_warnings=None):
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
            aid=item.get('arrangementId') or (arrangement.get('id') if isinstance(arrangement,dict) else None)
            sid=song.get('id') or item.get('songId')
            if sid and aid:row['churchtools_origin']={'song_id':sid,'arrangement_id':aid}
            if not parsed:row['warning']='Lied aus ChurchTools noch nicht zugeordnet'
        elif title.casefold().startswith('bibel:'):
            row={'kind':'bible_reference','title':title,'reference':title.split(':',1)[1].strip()}
        else:
            row={'kind':'heading','title':title,'project':False,'outputs':['Beamer'],'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56}
        if row.get('kind') == 'heading':
            row['churchtools_section'] = kind == 'header'
        rows.append(row)
        if book_aliases is None:continue
        seen={row['reference'].casefold()} if row.get('kind')=='bible_reference' else set()
        for note in item.get('serviceGroupNotes') or []:
            if not isinstance(note,dict) or str(note.get('serviceGroupId')) not in sermon_ids or not isinstance(note.get('note'),str):continue
            refs,warnings=sermon_references(note['note'],book_aliases,versions)
            if sermon_warnings is not None:sermon_warnings.extend(warnings)
            for ref in refs:
                if ref.casefold() not in seen:
                    rows.append({'kind':'bible_reference','title':ref,'reference':ref})
                    seen.add(ref.casefold())
    if not rows:raise ValueError('Kein Ablauf vorhanden.')
    return rows
