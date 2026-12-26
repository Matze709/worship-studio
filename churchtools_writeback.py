"""Opt-in ChurchTools SNG writeback with exact arrangement identity and backup."""
import hashlib
import http.cookiejar
import json
import re
import ssl
import tempfile
import uuid
import urllib.request
import urllib.parse
from urllib.error import HTTPError
from pathlib import Path
import certifi
from importer import song,section_key,normalize_song_sections
from churchtools_client import NoRedirect
from download_confirmation import metadata_size

def digest(data):
    return hashlib.sha256(data).hexdigest()

def positive_id(value):
    if not re.fullmatch(r'[1-9][0-9]*',str(value)):raise ValueError('ChurchTools-ID fehlt oder ist ungültig.')
    return int(value)

def api_error(exc,stage,method,path,*,secrets=()):
    """Report the exact operation, not the instance URL or authentication data."""
    detail=''
    try:
        payload=json.loads(exc.read(65536))
        if isinstance(payload,dict):
            detail=str(payload.get('translatedMessage') or payload.get('message') or '')[:400]
            fields=payload.get('errors')
            if isinstance(fields,list):
                detail+=' '+ '; '.join(str(f.get('message',''))[:200] for f in fields[:3] if isinstance(f,dict))
    except (ValueError,OSError):pass
    for secret in secrets:
        if isinstance(secret,str) and secret:detail=detail.replace(secret,'[ausgeblendet]')
    hint={401:'ChurchTools-Anmeldung prüfen.',403:'Schreib- bzw. Leserechte in ChurchTools prüfen.',
          404:'API-Endpunkt oder Arrangement/Datei nicht gefunden.',405:'API-Methode wird nicht unterstützt.'}.get(exc.code,'ChurchTools-Antwort prüfen.')
    return ValueError(f'ChurchTools: {stage} – HTTP {exc.code} ({method} /api{path}). {hint} {detail.strip()}'.strip())

def read_api(client,path,stage):
    try:return client.get(path)
    except HTTPError as exc:raise api_error(exc,stage,'GET',path,secrets=(getattr(client,'token',None),)) from exc

def sng_bytes(value):
    value=normalize_song_sections(value)
    metadata=dict(value['metadata'])
    metadata['VerseOrder']=','.join(value['order'])
    # SongBeamer metadata can include punctuation, spaces and non-ASCII
    # characters in keys (for example copyright and custom fields). The
    # actual format uses the first "=" as a separator, not an identifier.
    for k,v in metadata.items():
        if not isinstance(k,str) or not k.strip() or re.search(r'[=\x00-\x1f\x7f-\x9f\u2028\u2029]',k):
            raise ValueError('Ungültiger SNG-Metadatenname. Lokal speichern ist weiterhin möglich.')
        if re.search(r'[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029]',str(v)):
            raise ValueError(f'SNG-Metadatenfeld „{k}“ enthält einen Zeilenumbruch oder ein Steuerzeichen. Lokal speichern ist weiterhin möglich.')
    lines=['#'+k+'='+str(v) for k,v in metadata.items()]
    for part in value['sections']:
        label=part['label'].strip()
        if not label or '\n' in label or '\r' in label or ',' in label:raise ValueError('Ungültiger SNG-Abschnittsname.')
        lines.extend(['---',label,part['text'].replace('\r\n','\n').replace('\r','\n')])
    data=('\r\n'.join('\n'.join(lines).split('\n'))+'\r\n').encode('utf-8-sig')
    if len(data)>4*1024*1024:raise ValueError('SNG-Datei zu groß.')
    if signature(song(data))!=signature(value):raise ValueError('SNG-Export würde Liedabschnitte oder Reihenfolge verändern.')
    return data

def signature(value):
    v=normalize_song_sections(value)
    return ([(section_key(p['label']),p['text'].replace('\r\n','\n').strip('\n')) for p in v['sections']],
            [section_key(x) for x in v['order']])

def file_entries(client,aid):
    entries=read_api(client,'/files/song_arrangement/'+str(aid),'Dateien des Arrangements abrufen')
    if not isinstance(entries,list):raise ValueError('Dateiliste des Arrangements nicht verfügbar.')
    result=[]
    for f in entries:
        if not isinstance(f,dict):continue
        if isinstance(f.get('file'),dict):f={**f,**f['file']}
        if str(f.get('type','')).lower() in ('link','url'):continue
        url=f.get('fileUrl') or f.get('url') or f.get('downloadUrl')
        names=[str(f.get(k) or '') for k in ('name','filename','fileName')]
        if isinstance(url,str):
            parsed=urllib.parse.urlsplit(url)
            names.append(urllib.parse.unquote(parsed.path.rsplit('/',1)[-1]))
            names.extend(urllib.parse.parse_qs(parsed.query).get('filename',[]))
        name=next((x for x in names if x.lower().endswith('.sng')),None)
        if name and url:
            result.append((positive_id(f.get('id') or f.get('fileId')),name,url))
            if isinstance(getattr(client,'file_download_metadata',None),dict):
                client.file_download_metadata[url]={'name':name,'size':metadata_size(f)}
    return result

def download(client,url,name=None,purpose=None):
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'song.sng'
        client.download_file(url,path,limit=4*1024*1024,name=name,purpose=purpose)
        return path.read_bytes()

def request(client,path,method,data=None,content_type=None):
    """Authenticate in one cookie session, use the documented CSRF route, write once."""
    headers={'Authorization':'Login '+client.token,'Accept':'application/json'}
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
    def exchange(route,verb,stage,body=None,limit=1024*1024,timeout=15):
        req=urllib.request.Request(client.base+route,data=body,headers=headers,method=verb)
        try:
            with opener.open(req,timeout=timeout) as response:
                raw=response.read(limit+1)
        except HTTPError as exc:
            raise api_error(exc,stage,verb,route,secrets=(client.token,headers.get('CSRF-Token'))) from exc
        if len(raw)>limit:raise ValueError(f'ChurchTools: {stage} – Antwort zu groß.')
        return raw
    exchange('/whoami?with_session=true','GET','Sitzung aufbauen')
    # Current ChurchTools API: GET /api/csrftoken. The historical /csrf route
    # is only a read-only compatibility fallback, never a repeated upload.
    for route in ('/csrftoken','/csrf'):
        try:
            raw=exchange(route,'GET','CSRF-Token abrufen',limit=65536)
            break
        except ValueError as exc:
            if route=='/csrftoken' and isinstance(exc.__cause__,HTTPError) and exc.__cause__.code in (404,405):
                continue
            raise
    try:
        payload=json.loads(raw)
        token=payload.get('data') if isinstance(payload,dict) else payload
        if isinstance(token,dict):token=token.get('token') or token.get('csrfToken')
        if not isinstance(token,str) or not token.strip() or any(c in token for c in ('\r','\n')):
            raise ValueError()
    except ValueError:
        raise ValueError('ChurchTools: CSRF-Token fehlt oder ist ungültig. Bitte die Anmeldung prüfen. Keine Datei wurde übertragen.') from None
    headers['CSRF-Token']=token
    if content_type:headers['Content-Type']=content_type
    stage={'POST':'SNG-Datei hochladen','PATCH':'Dateinamen wiederherstellen','DELETE':'Alte SNG-Datei entfernen'}.get(method,method)
    return exchange(path,method,stage,body=data,timeout=30)

def upload(client,aid,name,data):
    name=Path(name.replace(chr(92),'/')).name
    if not name.lower().endswith('.sng') or any(ch in name for ch in ('\r','\n','"')):raise ValueError('Ungültiger Dateiname.')
    boundary='WorshipStudio'+uuid.uuid4().hex
    header=f'--{boundary}\r\nContent-Disposition: form-data; name="files[]"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode('utf-8')
    return request(client,'/files/song_arrangement/'+str(aid),'POST',header+data+f'\r\n--{boundary}--\r\n'.encode(), 'multipart/form-data; boundary='+boundary)

def arrangement_target(client,origin):
    if origin.get('base')!=client.base:raise ValueError('Die ChurchTools-Instanz stimmt nicht mit der Liedherkunft überein.')
    sid=positive_id(origin.get('song_id'))
    arrangements=read_api(client,'/songs/'+str(sid)+'/arrangements','Song-Arrangement prüfen')
    if isinstance(arrangements,dict):arrangements=arrangements.get('arrangements',[])
    if not isinstance(arrangements,list):raise ValueError('Arrangements konnten nicht abgerufen werden.')
    ids=[positive_id(a['id']) for a in arrangements if isinstance(a,dict) and a.get('id')]
    if origin.get('arrangement_id'):aid=positive_id(origin['arrangement_id'])
    elif len(ids)==1:aid=ids[0]
    else:raise ValueError('Das Arrangement ist nicht eindeutig. Bitte importiere den Ablauf mit einem ausgewählten Arrangement erneut.')
    if aid not in ids:raise ValueError('Das ursprüngliche Arrangement konnte nicht bestätigt werden.')
    return sid,aid

def save_song_file(client,origin,edited,backup_dir,*,original=None,assignment=False,filename=None):
    """Create a missing file or replace a verified existing SNG in the same arrangement."""
    sid,aid=arrangement_target(client,origin)
    data=sng_bytes(edited)
    files=file_entries(client,aid)
    previous_ids={f[0] for f in files}
    fid=origin.get('file_id')
    if fid is not None:files=[f for f in files if f[0]==positive_id(fid)]
    elif origin.get('filename'):files=[f for f in files if f[1]==origin['filename']]
    if len(files)>1 or (not files and (not assignment or fid is not None or origin.get('filename'))):
        raise ValueError('Die ursprüngliche SNG-Datei ist nicht eindeutig. Bitte das Lied erneut aus ChurchTools laden.')
    old_id=None;old=None;backup=None
    if files:
        old_id,name,url=files[0]
        old=download(client,url,name,'Original-Lieddatei für Sicherung vor ChurchTools-Upload')
        if origin.get('sha256'):
            if digest(old)!=origin['sha256']:raise ValueError('Die Datei wurde inzwischen in ChurchTools geändert. Bitte neu laden.')
        elif not assignment and (original is None or signature(song(old))!=signature(original)):
            raise ValueError('Lokaler Liedtext weicht von ChurchTools ab. Bitte das Original aus der ChurchTools-Liedbibliothek laden.')
        backup_dir=Path(backup_dir);backup_dir.mkdir(parents=True,exist_ok=True)
        backup=backup_dir/(str(aid)+'-'+uuid.uuid4().hex+'.sng')
        with backup.open('xb') as f:f.write(old)
        if digest(old)==digest(data):return dict(origin,arrangement_id=aid,filename=name,file_id=old_id,sha256=digest(data))
    else:
        stem=re.sub(r'[\\/:*?"<>|\x00-\x1f]+','_',str(filename or edited.get('metadata',{}).get('Title') or 'Lied')).strip(' .')[:100]
        name=(stem or 'Lied') if stem.lower().endswith('.sng') else (stem or 'Lied')+'.sng'
    # Never delete an old attachment until a new upload has been verified.
    upload(client,aid,name,data)
    after=file_entries(client,aid)
    matches=[]
    for entry in after:
        if entry[0] not in previous_ids or entry[0]==old_id:
            if digest(download(client,entry[2],entry[1],'Lieddatei zur Überprüfung des ChurchTools-Uploads'))==digest(data):matches.append(entry)
    if len(matches)!=1:raise ValueError('Upload konnte nicht eindeutig bestätigt werden. Keine alte Datei gelöscht.'+(' Sicherung: '+str(backup) if backup else ''))
    new_id,new_name,_=matches[0]
    if new_name!=name:
        request(client,'/files/'+str(new_id),'PATCH',json.dumps({'name':name},ensure_ascii=False).encode('utf-8'),'application/json')
        after=file_entries(client,aid)
        if not any(f[0]==new_id and f[1]==name for f in after):
            raise ValueError('Dateiname konnte nicht bestätigt werden. Keine alte Datei gelöscht.')
        new_name=name
    if old_id is not None and new_id!=old_id:
        previous=next((f for f in after if f[0]==old_id),None)
        if previous:
            if digest(download(client,previous[2],previous[1],'Original-Lieddatei vor dem Ersetzen überprüfen'))!=digest(old):raise ValueError('Originaldatei wurde zwischenzeitlich geändert; keine Datei gelöscht.')
            request(client,'/files/'+str(old_id),'DELETE')
    final=file_entries(client,aid)
    if not any(f[0]==new_id and f[1]==name for f in final) or (old_id is not None and new_id!=old_id and any(f[0]==old_id for f in final)):
        raise ValueError('Speichern konnte nicht bestätigt werden.'+(' Sicherung: '+str(backup) if backup else ''))
    return dict(origin,arrangement_id=aid,filename=new_name,file_id=new_id,sha256=digest(data))

def replace_song_file(client,origin,original,edited,backup_dir):
    return save_song_file(client,origin,edited,backup_dir,original=original)
