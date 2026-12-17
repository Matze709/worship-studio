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
