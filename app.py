"""Worship Studio 0.3 preview. Independent offline desktop implementation."""
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog as sd
import json, re, sqlite3, sys, os, xml.etree.ElementTree as ET
from pathlib import Path
from importer import import_path, song, section_key

HOME=Path.home()/'.worship-studio'
BOOKS='1. Mose|2. Mose|3. Mose|4. Mose|5. Mose|Josua|Richter|Rut|1. Samuel|2. Samuel|1. Könige|2. Könige|1. Chronik|2. Chronik|Esra|Nehemia|Ester|Hiob|Psalm|Sprüche|Prediger|Hohelied|Jesaja|Jeremia|Klagelieder|Hesekiel|Daniel|Hosea|Joel|Amos|Obadja|Jona|Micha|Nahum|Habakuk|Zefanja|Haggai|Sacharja|Maleachi|Matthäus|Markus|Lukas|Johannes|Apostelgeschichte|Römer|1. Korinther|2. Korinther|Galater|Epheser|Philipper|Kolosser|1. Thessalonicher|2. Thessalonicher|1. Timotheus|2. Timotheus|Titus|Philemon|Hebräer|Jakobus|1. Petrus|2. Petrus|1. Johannes|2. Johannes|3. Johannes|Judas|Offenbarung'.split('|')
ALIASES={x.casefold():i+1 for i,x in enumerate(BOOKS)}
ALIASES.update({'joh':43,'röm':45,'ps':19,'psalmen':19,'mt':40,'mk':41,'lk':42})
THEMES={'Dunkel':['#101820','#ffffff'],'Hell':['#f3eee4','#242424'],'Blau':['#193b62','#ffffff'],'Grün':['#16483e','#ffffff']}
OUTPUTS=('Beamer','Stage','Zusatz')
def paste(raw):
    lines=raw.strip().splitlines()
    if not lines: raise ValueError('Bitte Liedtext einfügen.')
    meta={'Title':lines[0].strip()}; sections=[]
    keys={'titel':'Title','text':'Author','autor':'Author','musik':'Composer','komponist':'Composer','ccli':'CCLI','ccli-nummer':'CCLI','copyright':'Copyright','verlag':'Publisher','reihenfolge':'VerseOrder'}
    for l in lines[1:]:
        l=l.strip()
        m=re.match(r'^(Titel|Text|Autor|Musik|Komponist|CCLI(?:-Nummer)?|Copyright|Verlag|Reihenfolge)\s*:\s*(.*)$',l,re.I)
        if m: meta[keys[m[1].casefold()]]=m[2]; continue
        if re.fullmatch(r'(Vers|Verse|Strophe|Refrain|Chorus|Bridge|Pre-Chorus|Intro|Outro|Zwischenspiel)(?:\s*\d+)?\s*:?',l,re.I):
            sections.append({'label':l.rstrip(':'),'text':''}); continue
        if not l: continue
        if not sections: sections.append({'label':'Vers 1','text':''})
        sections[-1]['text']+=('\n' if sections[-1]['text'] else '')+l
    if not sections: raise ValueError('Kein Liedtext erkannt.')
    return {'metadata':meta,'sections':sections,'order':[x.strip() for x in meta['VerseOrder'].split(',')] if meta.get('VerseOrder') else [x['label'] for x in sections]}
def bible(db,ref,version):
    result=[]
    for part in ref.split(';'):
        m=re.fullmatch(r'(.+?)\s+(\d+)(?:[,:]\s*(\d+)(?:\s*[-–]\s*(\d+))?)?(?:\s*\(([^)]+)\))?',part.strip())
        if not m or m[1].casefold() not in ALIASES: raise ValueError('Bibelstelle nicht erkannt: '+part)
        v=m[5] or version; b=ALIASES[m[1].casefold()]; c=int(m[2]); a=int(m[3] or 1); z=int(m[4] or m[3] or 999)
        if z<a or z-a>1000: raise ValueError('Ungültiger Versbereich')
        rows=db.execute('SELECT verse,text FROM verses WHERE version=? AND book=? AND chapter=? AND verse BETWEEN ? AND ? ORDER BY verse',(v,b,c,a,z)).fetchall()
        if not rows or (m[3] and [r[0] for r in rows]!=list(range(a,z+1))): raise ValueError('Bibeltext fehlt: '+part+' / '+v)
        result.extend((f'{BOOKS[b-1]} {c},{n} · {v}',t) for n,t in rows)
    return result
def load_json(p,default):
    try:return json.loads(p.read_text(encoding='utf8'))
    except (OSError,ValueError):return default
def atomic(p,data):
    q=p.with_suffix('.tmp'); q.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8'); q.replace(p)
class App:
    def __init__(self,r):
        self.r=r; HOME.mkdir(exist_ok=True)
        self.db=sqlite3.connect(HOME/'library.sqlite')
        self.db.executescript('CREATE TABLE IF NOT EXISTS songs(title TEXT PRIMARY KEY,data TEXT); CREATE TABLE IF NOT EXISTS verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse));')
        self.rows=load_json(HOME/'autosave.json',[]); self.cfg=load_json(HOME/'settings.json',{}); self.slides=[]; self.windows={}; self.cam=None; self.job=None; self.images={}
        r.title('Worship Studio 0.3 – Testversion');r.geometry('1150x740')
        self.version=tk.StringVar(value=self.cfg.get('version','')); self.theme=tk.StringVar(value='Dunkel'); self.status=tk.StringVar(value='Bereit')
        self.targets={n:tk.BooleanVar(value=True) for n in OUTPUTS}
        self.headers={n:tk.BooleanVar(value=self.cfg.get('headers',{}).get(n,n=='Stage')) for n in OUTPUTS}
        self.behavior=tk.StringVar(value=self.cfg.get('behavior','Schwarz'))
        self.font=tk.StringVar(value=self.cfg.get('font','Arial'));self.size=tk.IntVar(value=self.cfg.get('size',48))
        self.bg=tk.StringVar(value=self.cfg.get('bg','#101820'));self.fg=tk.StringVar(value=self.cfg.get('fg','#ffffff'))
        self.geometry={n:tk.StringVar(value=self.cfg.get('geometry',{}).get(n,'960x540+0+0')) for n in OUTPUTS}
        top=ttk.Frame(r,padding=8);top.pack(fill='x')
        for label,fn in [('Öffnen ZIP/COL',self.open),('Speichern',self.save),('Neues Lied',self.new),('Liedbibliothek',self.library),('Bibelstelle',self.add_bible),('Bibelmodule',self.modules),('Kamera',self.add_camera),('Bildschirme',self.settings),('Design',self.design),('Schwarz',self.black)]:
            ttk.Button(top,text=label,command=fn).pack(side='left',padx=2)
        p=ttk.Panedwindow(r,orient='horizontal');p.pack(fill='both',expand=True,padx=10,pady=8)
        l=ttk.Frame(p);right=ttk.Frame(p);p.add(l,weight=1);p.add(right,weight=2)
        ttk.Label(l,text='Ablaufplan').pack(anchor='w')
        self.list=tk.Listbox(l,exportselection=False,font=('Arial',13));self.list.pack(fill='both',expand=True);self.list.bind('<<ListboxSelect>>',self.select)
        bar=ttk.Frame(l);bar.pack(fill='x')
        for label,fn in [('Text',self.note),('Entfernen',self.remove),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1))]:ttk.Button(bar,text=label,command=fn).pack(side='left')
        opts=ttk.Frame(right);opts.pack(fill='x');ttk.Label(opts,text='Ausgabe:').pack(side='left')
        for n,v in self.targets.items():ttk.Checkbutton(opts,text=n,variable=v,command=self.route).pack(side='left')
        self.override=tk.StringVar(value='Standard')
        ttk.Label(opts,text='Überschriften:').pack(side='left',padx=6)
        c=ttk.Combobox(opts,textvariable=self.override,values=['Standard','Ein','Aus'],width=9,state='readonly');c.pack(side='left');c.bind('<<ComboboxSelected>>',lambda e:self.route())
        self.preview=tk.Label(right,text='Vorschau',bg='#152331',fg='white',font=('Arial',22),wraplength=620,height=8);self.preview.pack(fill='x',pady=8)
        self.parts=tk.Listbox(right,exportselection=False,font=('Arial',13));self.parts.pack(fill='both',expand=True);self.parts.bind('<<ListboxSelect>>',self.preview_slide);self.parts.bind('<Double-Button-1>',lambda e:self.go())
        bar=ttk.Frame(right);bar.pack(fill='x')
        ttk.Button(bar,text='Live anzeigen (F5)',command=self.go).pack(side='left');ttk.Button(bar,text='Nächste Folie (F6)',command=self.next).pack(side='left')
        c=ttk.Combobox(bar,textvariable=self.theme,values=list(THEMES)+['Eigenes'],width=12,state='readonly');c.pack(side='right');c.bind('<<ComboboxSelected>>',lambda e:self.route())
        ttk.Label(r,textvariable=self.status,padding=8).pack(fill='x')
        r.bind('<F5>',lambda e:self.go());r.bind('<F6>',lambda e:self.next());r.protocol('WM_DELETE_WINDOW',self.close)
        self.refresh()
        if len(sys.argv)>1 and Path(sys.argv[1]).is_file():self.open_path(sys.argv[1])
    def guarded(self,fn):
        try:return fn()
        except Exception as e:mb.showerror('Worship Studio',str(e),parent=self.r)
    def autosave(self):atomic(HOME/'autosave.json',self.rows)
    def prefs(self):
        atomic(HOME/'settings.json',{'version':self.version.get(),'headers':{n:v.get() for n,v in self.headers.items()},'geometry':{n:v.get() for n,v in self.geometry.items()},'behavior':self.behavior.get(),'font':self.font.get(),'size':self.size.get(),'bg':self.bg.get(),'fg':self.fg.get()})
    def idx(self):return self.list.curselection()[0] if self.list.curselection() else None
    def refresh(self,i=None):
        self.list.delete(0,'end')
        for row in self.rows:self.list.insert('end',('⚠ ' if row.get('warning') else '')+row.get('title',''))
        self.autosave()
        if i is not None and 0<=i<len(self.rows):self.list.selection_set(i)
        self.select()
    def append(self,row):self.rows.append(row);self.refresh(len(self.rows)-1)
    def open(self):
        p=fd.askopenfilename(filetypes=[('Ablaufplan','*.zip *.col *.json')])
        if p:self.open_path(p)
    def open_path(self,p):
        def run():
            rows=json.loads(Path(p).read_text(encoding='utf8')) if p.lower().endswith('.json') else import_path(p)
            if not isinstance(rows,list) or any(not isinstance(x,dict) or 'kind' not in x for x in rows):raise ValueError('Ungültiger Ablauf')
            for row in rows:
                if row.get('song'):self.store(row['song'])
                elif row.get('kind')=='song':
                    title=row.get('title','').removesuffix(' - Standard-Arrangement')
                    hit=self.db.execute('SELECT data FROM songs WHERE title=?',(title,)).fetchone()
                    if hit:row['song']=json.loads(hit[0]);row.pop('warning',None)
            self.rows=rows;self.refresh(0);self.status.set(f'{len(rows)} Positionen geladen')
        self.guarded(run)
    def save(self):
        p=fd.asksaveasfilename(defaultextension='.json')
        if p:self.guarded(lambda:atomic(Path(p),self.rows))
    def remove(self):
        i=self.idx()
        if i is not None:self.rows.pop(i);self.refresh(min(i,len(self.rows)-1))
    def move(self,d):
        i=self.idx()
        if i is not None and 0<=i+d<len(self.rows):self.rows[i],self.rows[i+d]=self.rows[i+d],self.rows[i];self.refresh(i+d)
    def route(self):
        i=self.idx()
        if i is not None:self.rows[i].update(outputs=[n for n,v in self.targets.items() if v.get()],heading=self.override.get(),theme=self.theme.get());self.autosave()
        self.preview_slide()
    def select(self,e=None):
        i=self.idx();self.slides=[];self.parts.delete(0,'end');self.preview.config(text='Vorschau')
        if i is None:return
        row=self.rows[i]
        for n,v in self.targets.items():v.set(n in row.get('outputs',OUTPUTS))
        self.override.set(row.get('heading','Standard'));self.theme.set(row.get('theme','Dunkel'))
        try:
            if row.get('song'):
                s=row['song'];parts={section_key(x['label']):x for x in s['sections']}
                for key in s['order']:
                    x=parts.get(section_key(key))
                    if not x:raise ValueError('Abschnitt fehlt: '+key)
                    lines=x['text'].splitlines();self.slides.extend((x['label'],'\n'.join(lines[j:j+6])) for j in range(0,len(lines),6))
            elif row['kind']=='bible_reference':self.slides=bible(self.db,row['reference'],self.version.get())
            elif row['kind']=='camera':self.slides=[('','Live-Kamera')]
            elif row.get('warning'):raise ValueError(row['warning'])
            elif row['kind']=='media':raise ValueError('Dieses Medienformat ist noch nicht verfügbar.')
            else:self.slides=[('',row['title'])]
            for h,t in self.slides:self.parts.insert('end',h+' · '+t.replace('\n',' ')[:80])
            if self.slides:self.parts.selection_set(0);self.preview_slide()
            self.status.set(row['title'])
        except Exception as e:self.preview.config(text='Nicht verfügbar');self.status.set(str(e))
    def colors(self):return [self.bg.get(),self.fg.get()] if self.theme.get()=='Eigenes' else THEMES.get(self.theme.get(),THEMES['Dunkel'])
    def preview_slide(self,e=None):
        if self.parts.curselection():
            h,t=self.slides[self.parts.curselection()[0]];bg,fg=self.colors();self.preview.config(text=h+'\n\n'+t,bg=bg,fg=fg)
    def window(self,n):
        if n not in self.windows or not self.windows[n][0].winfo_exists():
            w=tk.Toplevel(self.r);w.title(n);w.geometry(self.geometry[n].get());label=tk.Label(w,bg='black',fg='white');label.pack(fill='both',expand=True)
            w.bind('<F11>',lambda e:w.attributes('-fullscreen',not w.attributes('-fullscreen')));w.bind('<Escape>',lambda e:w.attributes('-fullscreen',False));self.windows[n]=(w,label)
        return self.windows[n]
    def stop_camera(self):
        if self.job is not None:self.r.after_cancel(self.job);self.job=None
        if self.cam is not None:self.cam.release();self.cam=None
    def go(self):
        i=self.idx();sel=self.parts.curselection()
        if i is None or not sel:return
        self.stop_camera();row=self.rows[i];h,t=self.slides[sel[0]];active=[n for n,v in self.targets.items() if v.get()];bg,fg=self.colors()
        for n in OUTPUTS:
            if n not in active:
                if n in self.windows and self.windows[n][0].winfo_exists() and self.behavior.get()=='Schwarz':self.windows[n][1].config(text='',image='',bg='black')
                continue
            w,l=self.window(n);w.update_idletasks();show=row['kind']=='bible_reference' or self.override.get()=='Ein' or (self.override.get()=='Standard' and self.headers[n].get())
            l.config(image='',bg=bg,fg=fg,wraplength=max(200,w.winfo_width()-60),font=(self.font.get(),max(14,min(self.size.get(),w.winfo_width()//20))),text=(h+'\n\n' if h and show else '')+t)
        if row['kind']=='camera' and active:self.start_camera(row.get('device',0),active)
    def next(self):
        sel=self.parts.curselection()
        if sel and sel[0]+1<len(self.slides):self.parts.selection_clear(0,'end');self.parts.selection_set(sel[0]+1);self.preview_slide();self.go()
    def black(self):
        self.stop_camera()
        for w,l in self.windows.values():
            if w.winfo_exists():l.config(text='',image='',bg='black')
    def note(self):
        t=sd.askstring('Text','Programmpunkt / Text')
        if t:self.append({'title':t,'kind':'note'})
    def add_bible(self):
        t=sd.askstring('Bibelstelle','z. B. Johannes 3,16-18')
        if t:self.append({'title':t,'kind':'bible_reference','reference':t})
    def add_camera(self):
        t=sd.askstring('Kamera','Kamera-Index (0) oder RTSP-Adresse',initialvalue='0')
        if t:self.append({'title':'Live-Kamera','kind':'camera','device':int(t) if t.isdecimal() else t})
    def start_camera(self,d,active):
        try:
            import cv2
            from PIL import Image,ImageTk
            self.cam=cv2.VideoCapture(d)
            if not self.cam.isOpened():raise ValueError('Kamera nicht verfügbar (ggf. durch OBS belegt)')
            def tick():
                self.job=None;ok,frame=self.cam.read()
                if not ok:self.black();self.status.set('Kamera unterbrochen');return
                for n in active:
                    w,l=self.windows[n]
                    if w.winfo_exists():
                        im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));im.thumbnail((max(1,w.winfo_width()),max(1,w.winfo_height())));self.images[n]=ImageTk.PhotoImage(im);l.config(image=self.images[n],text='',bg='black')
                self.job=self.r.after(40,tick)
            tick()
        except Exception as e:self.black();self.status.set(str(e))
    def settings(self):
        w=tk.Toplevel(self.r);w.title('Bildschirme')
        for n in OUTPUTS:
            f=ttk.Frame(w,padding=8);f.pack(fill='x');ttk.Label(f,text=n,width=12).pack(side='left');ttk.Entry(f,textvariable=self.geometry[n],width=22).pack(side='left');ttk.Checkbutton(f,text='Überschriften',variable=self.headers[n]).pack(side='left');ttk.Button(f,text='Fenster öffnen',command=lambda n=n:self.window(n)).pack(side='left')
        ttk.Label(w,text='Fenster auf den Bildschirm ziehen; F11 = Vollbild.').pack()
        ttk.Combobox(w,textvariable=self.behavior,values=['Schwarz','Beibehalten'],state='readonly').pack()
        ttk.Button(w,text='Speichern',command=lambda:(self.prefs(),w.destroy())).pack(pady=8)
    def design(self):
        from tkinter import colorchooser
        w=tk.Toplevel(self.r);w.title('Design')
        for label,v in [('Hintergrund',self.bg),('Textfarbe',self.fg)]:
            def choose(v=v):
                c=colorchooser.askcolor(v.get(),parent=w)[1]
                if c:v.set(c)
            ttk.Button(w,text=label,command=choose).pack(pady=4)
        ttk.Label(w,text='Schriftart').pack();ttk.Entry(w,textvariable=self.font).pack()
        ttk.Label(w,text='Maximale Schriftgröße').pack();ttk.Spinbox(w,from_=18,to=90,textvariable=self.size).pack()
        ttk.Button(w,text='Anwenden',command=lambda:(self.theme.set('Eigenes'),self.route(),self.prefs(),w.destroy())).pack(pady=8)
    def store(self,s):
        title=s['metadata'].get('Title','').strip()
        if not title:raise ValueError('Titel fehlt')
        with self.db:self.db.execute('INSERT OR REPLACE INTO songs VALUES(?,?)',(title,json.dumps(s,ensure_ascii=False)))
    def new(self):
        w=tk.Toplevel(self.r);w.title('Lied einfügen');t=tk.Text(w,width=75,height=22);t.pack(padx=10,pady=10)
        ttk.Label(w,text='Titel in erster Zeile, dann Abschnitte und Metadaten.').pack()
        ttk.Button(w,text='Erkennen und prüfen',command=lambda:self.guarded(lambda:self.edit_song(paste(t.get('1.0','end')),w))).pack(pady=8)
    def edit_song(self,s,parent):
        w=tk.Toplevel(self.r);w.title('Lied prüfen und korrigieren')
        keys=['Title','Author','Composer','CCLI','Copyright','Publisher'];variables={}
        for k in keys:
            f=ttk.Frame(w);f.pack(fill='x',padx=8);ttk.Label(f,text=k,width=15).pack(side='left');v=tk.StringVar(value=s['metadata'].get(k,''));variables[k]=v;ttk.Entry(f,textvariable=v).pack(side='left',fill='x',expand=True)
        t=tk.Text(w,width=65,height=16);t.pack(padx=8,pady=8);t.insert('1.0','\n\n'.join(x['label']+'\n'+x['text'] for x in s['sections']))
        order=tk.StringVar(value=', '.join(s['order']));ttk.Label(w,text='Reihenfolge (mit Komma)').pack();ttk.Entry(w,textvariable=order,width=65).pack()
        def save():
            x=paste(variables['Title'].get()+'\n'+t.get('1.0','end'));x['metadata'].update(s['metadata']);x['metadata'].update({k:v.get() for k,v in variables.items()});x['order']=[a.strip() for a in order.get().split(',') if a.strip()]
            self.store(x);self.append({'title':x['metadata']['Title'],'kind':'song','song':x});w.destroy();parent.destroy()
        ttk.Button(w,text='Speichern & hinzufügen',command=lambda:self.guarded(save)).pack(pady=8)
    def library(self):
        w=tk.Toplevel(self.r);w.title('Liedbibliothek');q=tk.StringVar();ttk.Entry(w,textvariable=q).pack(fill='x');l=tk.Listbox(w,width=65,height=18);l.pack();data=[]
        def refresh(*a):
            data[:]=self.db.execute('SELECT title,data FROM songs WHERE title LIKE ? ORDER BY title',('%'+q.get()+'%',)).fetchall();l.delete(0,'end')
            for x in data:l.insert('end',x[0])
        def imp():
            for p in fd.askopenfilenames(filetypes=[('SongBeamer','*.sng')]):
                s=song(Path(p).read_bytes());s['metadata'].setdefault('Title',Path(p).stem);self.store(s)
            refresh()
        def add():
            if l.curselection():
                title,d=data[l.curselection()[0]];self.append({'title':title,'kind':'song','song':json.loads(d)});w.destroy()
        ttk.Button(w,text='SNG importieren',command=lambda:self.guarded(imp)).pack();ttk.Button(w,text='Zum Ablauf hinzufügen',command=add).pack();q.trace_add('write',refresh);refresh()
    def modules(self):
        w=tk.Toplevel(self.r);w.title('Bibelbibliothek')
        def versions():return [x[0] for x in self.db.execute('SELECT DISTINCT version FROM verses ORDER BY version')]
        c=ttk.Combobox(w,textvariable=self.version,values=versions(),state='readonly');c.pack(padx=12,pady=12);ttk.Label(w,text='Standardübersetzung – rechtmäßig nutzbare Zefania-XML importieren.').pack()
        def imp():
            p=fd.askopenfilename(filetypes=[('Zefania XML','*.xml')])
            if not p:return
            v=sd.askstring('Übersetzung','Name / Kürzel (z. B. LUT1912)')
            if not v:return
            rows=[]
            for b in ET.parse(p).getroot().iter('BIBLEBOOK'):
                for ch in b.findall('CHAPTER'):
                    for ve in ch.findall('VERS'):rows.append((v,int(b.attrib['bnumber']),int(ch.attrib['cnumber']),int(ve.attrib['vnumber']),''.join(ve.itertext()).strip()))
            if not rows:raise ValueError('Keine Verse gefunden')
            with self.db:self.db.execute('DELETE FROM verses WHERE version=?',(v,));self.db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',rows)
            c['values']=versions();self.version.set(v);self.prefs();self.select()
        ttk.Button(w,text='Übersetzung importieren',command=lambda:self.guarded(imp)).pack(pady=8);ttk.Button(w,text='Übernehmen',command=lambda:(self.prefs(),self.select(),w.destroy())).pack()
    def close(self):self.stop_camera();self.autosave();self.prefs();self.db.close();self.r.destroy()
if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
