import datetime
import json
import ssl
import urllib.request
import urllib.parse
import certifi

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class ChurchTools:
    def __init__(self,url,token):
        u=urllib.parse.urlsplit(url.strip())
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path.rstrip('/') not in ('','/api'):
            raise ValueError('Bitte die HTTPS-Adresse der ChurchTools-Instanz eingeben.')
        self.base='https://'+u.netloc+'/api'
        self.token=token.strip()
        if not self.token:raise ValueError('Login-Token fehlt.')
    def get(self,path):
        req=urllib.request.Request(self.base+path,headers={'Authorization':'Login '+self.token,'Accept':'application/json'})
        opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
        with opener.open(req,timeout=15) as response:
            raw=response.read(10*1024*1024+1)
        if len(raw)>10*1024*1024:raise ValueError('ChurchTools-Antwort zu groß.')
        return json.loads(raw)['data']
    def events(self):
        today=datetime.date.today()
        data=self.get('/events?'+urllib.parse.urlencode({'from':today.isoformat(),'to':(today+datetime.timedelta(days=60)).isoformat()}))
        return sorted(data,key=lambda e:e.get('startDate') or '')
    def agenda(self,event_id):
        return self.get('/events/'+str(int(event_id))+'/agenda')

    def event_files(self,event_id):
        files=self.get('/files/service/'+str(int(event_id)))
        if not isinstance(files,list):raise ValueError('Unerwartete Antwort für Event-Anhänge.')
        return files

    def download_file(self,url,destination,limit=50*1024*1024):
        # File URLs can also be arbitrary external links. Never forward the login
        # token to other hosts, follow redirects, or execute remote content.
        origin=urllib.parse.urlsplit(self.base)
        target=urllib.parse.urlsplit(urllib.parse.urljoin(self.base+'/',url))
        if (target.scheme,target.hostname,target.port or 443)!=(origin.scheme,origin.hostname,origin.port or 443) or target.username or target.password:
            raise ValueError('Externer Link wird nicht automatisch heruntergeladen.')
        req=urllib.request.Request(target.geturl(),headers={'Authorization':'Login '+self.token,'Accept':'*/*'})
        opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
        total=0
        with opener.open(req,timeout=30) as response:
            size=response.headers.get('Content-Length')
            if size and int(size)>limit:raise ValueError('Datei überschreitet das Downloadlimit.')
            with open(destination,'wb') as out:
                while True:
                    chunk=response.read(65536)
                    if not chunk:break
                    total+=len(chunk)
                    if total>limit:raise ValueError('Datei überschreitet das Downloadlimit.')
                    out.write(chunk)
        if not total:raise ValueError('Datei ist leer.')
        return total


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
                remaining-=client.download_file(url,source,limit=min(50*1024*1024,remaining))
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
        except Exception:
            warnings.append(name+': Download oder Import fehlgeschlagen.')
    if rows:
        rows.insert(0,{'kind':'heading','title':'Event-Anhänge','project':False,
                       'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56})
    return rows,warnings


def agenda_rows(agenda,lookup=lambda title:None):
    rows=[]
    for item in agenda['items']:
        kind=item.get('type','')
        song=item.get('song') or {}
        if not isinstance(song,dict):song={}
        title=str(song.get('name') or song.get('title') or item.get('title') or item.get('name') or item.get('text') or 'Unbenannter Programmpunkt')
        if kind=='song':
            parsed=lookup(title)
            row={'kind':'song','title':title,'song':parsed}
            if not parsed:row['warning']='Lied aus ChurchTools noch nicht zugeordnet'
        elif title.casefold().startswith('bibel:'):
            row={'kind':'bible_reference','title':title,'reference':title.split(':',1)[1].strip()}
        else:
            row={'kind':'heading','title':title,'project':False,'outputs':['Beamer'],'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56}
        rows.append(row)
    if not rows:raise ValueError('Kein Ablauf vorhanden.')
    return rows
