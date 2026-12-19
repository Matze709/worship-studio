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

def sng_bytes(value):
    value=normalize_song_sections(value)
    metadata=dict(value['metadata'])
    metadata['VerseOrder']=','.join(value['order'])
    if any(not re.fullmatch(r'[A-Za-z0-9_]+',str(k)) or '\r' in str(v) or '\n' in str(v) for k,v in metadata.items()):
        raise ValueError('Mehrzeilige oder ungültige SNG-Metadaten können nicht übertragen werden.')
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
    entries=client.get('/files/song_arrangement/'+str(aid))
    if not isinstance(entries,list):raise ValueError('Dateiliste des Arrangements nicht verfügbar.')
    result=[]
    for f in entries:
        if not isinstance(f,dict):continue
        if isinstance(f.get('file'),dict):f={**f,**f['file']}
        if str(f.get('type','')).lower() in ('link','url'):continue
        url=f.get('fileUrl') or f.get('url') or f.get('downloadUrl')
        names=[str(f.get(k) or '') for k in ('filename','fileName','name')]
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
    """Use a real session for multipart uploads; never blindly repeat a write."""
    from urllib.error import HTTPError
    headers={'Authorization':'Login '+client.token,'Accept':'application/json'}
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
    session=urllib.request.Request(client.base+'/whoami?with_session=true',headers=headers)
    try:
        with opener.open(session,timeout=15) as response:
            if len(response.read(1024*1024+1))>1024*1024:raise ValueError('ChurchTools-Sitzungsantwort zu groß.')
        if content_type and content_type.startswith('multipart/form-data'):
            # ChurchTools form uploads may require CSRF protection even with a login token.
            csrf_req=urllib.request.Request(client.base+'/csrf',headers=headers)
            with opener.open(csrf_req,timeout=15) as response:
                raw=response.read(65536+1)
            if len(raw)>65536:raise ValueError('ChurchTools-CSRF-Antwort zu groß.')
            token=json.loads(raw).get('data')
            if isinstance(token,dict):token=token.get('token') or token.get('csrfToken')
            if not isinstance(token,str) or not token.strip() or any(c in token for c in ('\r','\n')):
                raise ValueError('ChurchTools lieferte keinen gültigen CSRF-Token.')
            headers['CSRF-Token']=token
        if content_type:headers['Content-Type']=content_type
        req=urllib.request.Request(client.base+path,data=data,headers=headers,method=method)
        with opener.open(req,timeout=30) as response:
            raw=response.read(1024*1024+1)
            if len(raw)>1024*1024:raise ValueError('ChurchTools-Antwort zu groß.')
            return raw
    except HTTPError as exc:
        # Keep server-side validation details, but never echo request headers or URLs.
        detail=''
        try:
            payload=json.loads(exc.read(65536))
            if isinstance(payload,dict):
                detail=str(payload.get('translatedMessage') or payload.get('message') or '')[:400]
                fields=payload.get('errors')
                if isinstance(fields,list):
                    detail+=' '+ '; '.join(str(f.get('message',''))[:200] for f in fields[:3] if isinstance(f,dict))
        except (ValueError,OSError):pass
        raise ValueError(f'ChurchTools HTTP {exc.code}: '+(detail.strip() or 'Schreibrechte oder Dateibeschränkung prüfen.')) from exc

def upload(client,aid,name,data):
    name=Path(name.replace(chr(92),'/')).name
    if not name.lower().endswith('.sng') or any(ch in name for ch in ('\r','\n','"')):raise ValueError('Ungültiger Dateiname.')
    boundary='WorshipStudio'+uuid.uuid4().hex
    header=f'--{boundary}\r\nContent-Disposition: form-data; name="files[]"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode('utf-8')
    return request(client,'/files/song_arrangement/'+str(aid),'POST',header+data+f'\r\n--{boundary}--\r\n'.encode(), 'multipart/form-data; boundary='+boundary)

def arrangement_target(client,origin):
    if origin.get('base')!=client.base:raise ValueError('Die ChurchTools-Instanz stimmt nicht mit der Liedherkunft überein.')
    sid=positive_id(origin.get('song_id'))
    arrangements=client.get('/songs/'+str(sid)+'/arrangements')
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
    if old_id is not None and new_id!=old_id:
        previous=next((f for f in after if f[0]==old_id),None)
        if previous:
            if digest(download(client,previous[2],previous[1],'Original-Lieddatei vor dem Ersetzen überprüfen'))!=digest(old):raise ValueError('Originaldatei wurde zwischenzeitlich geändert; keine Datei gelöscht.')
            request(client,'/files/'+str(old_id),'DELETE')
    final=file_entries(client,aid)
    if not any(f[0]==new_id for f in final) or (old_id is not None and new_id!=old_id and any(f[0]==old_id for f in final)):
        raise ValueError('Speichern konnte nicht bestätigt werden.'+(' Sicherung: '+str(backup) if backup else ''))
    return dict(origin,arrangement_id=aid,filename=new_name,file_id=new_id,sha256=digest(data))

def replace_song_file(client,origin,original,edited,backup_dir):
    return save_song_file(client,origin,edited,backup_dir,original=original)
