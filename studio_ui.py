"""Independent presentation UI for Worship Studio 0.4."""
import copy
import math
import shutil
import sys
import time
import uuid
from pathlib import Path
import tkinter as tk
from tkinter import ttk, font as tkfont, filedialog as fd, messagebox as mb, simpledialog as sd

BG='#101019'; PANEL='#191925'; WELL='#12121d'; RAISED='#26263a'
EDGE='#34344a'; INK='#f4f3fc'; MUTED='#a5a5bf'; ACCENT='#795be8'; ACTIVE='#6548ca'
GREEN='#65d6a5'; RED='#f18f9c'; VIOLET='#c4b5fd'
KINDS={'song':'LIED','bible_reference':'BIBEL','camera':'KAMERA','note':'TEXT','image':'BILD','countdown':'TIMER','media':'MEDIUM'}
IMAGE_SUFFIXES={'.png','.jpg','.jpeg','.bmp','.webp','.gif'}

def slide_heading(kind, override, default):
    return kind=='bible_reference' or (kind=='song' and (override=='Ein' or (override=='Standard' and default)))

def check_plan(rows, resolve_bible, key):
    """Report known blockers without modifying the plan or opening a device."""
    issues=[]
    for i,row in enumerate(rows):
        kind=row.get('kind')
        try:
            if row.get('warning'): raise ValueError(row['warning'])
            if kind=='song':
                s=row.get('song')
                if not s: raise ValueError('Lieddatei fehlt')
                parts={key(p['label']):p['text'] for p in s['sections']}
                if not s.get('order') or any(not parts.get(key(k),'').strip() for k in s['order']):
                    raise ValueError('Liedabschnitt oder Text fehlt')
            elif kind=='bible_reference': resolve_bible(row['reference'])
            elif kind=='image' and not Path(row.get('path','')).is_file(): raise ValueError('Bilddatei fehlt')
            elif kind=='countdown' and not 1<=int(row.get('seconds',0))<=86400: raise ValueError('Ungültige Timerdauer')
            elif kind=='media': raise ValueError('Medienformat noch nicht unterstützt')
            elif kind not in KINDS: raise ValueError('Unbekannter Programmpunkt')
            if not row.get('outputs',('Beamer','Stage','Zusatz')): raise ValueError('Kein Ausgabebildschirm gewählt')
        except Exception as e:
            issues.append((i,str(e)))
    return issues

def format_timer(seconds):
    n=max(0,math.ceil(seconds))
    return f'{n//3600:02d}:{(n//60)%60:02d}:{n%60:02d}' if n>=3600 else f'{n//60:02d}:{n%60:02d}'

class SlideSurface(tk.Canvas):
    """Resizable, letterboxed preview or full-area presentation canvas."""
    def __init__(self,parent,preview=False,**kw):
        super().__init__(parent,bg='#07070b',highlightthickness=0,**kw)
        self.preview_mode=preview
        self.mode='text'
        self.payload=('', '', '#000000','#ffffff','Arial',48,'song','')
        self.original=None
        self.photo=None
        self.bind('<Configure>',lambda e:self.draw())
    def text_slide(self,head,body,bg,fg,family='Arial',size=48,kind='song',footer=''):
        self.mode='text';self.payload=(head,body,bg,fg,family,size,kind,footer);self.original=None;self.draw()
    def clear(self,placeholder=''):
        self.text_slide('',placeholder,'#000000','#a5a5bf','Arial',24,'note')
    def image_slide(self,image):
        self.mode='image';self.original=image;self.draw()
    def draw(self):
        self.delete('all')
        w,h=self.winfo_width(),self.winfo_height()
        if w<10 or h<10:return
        if self.preview_mode:
            vw=min(w,h*16/9);vh=vw*9/16;x=(w-vw)/2;y=(h-vh)/2
        else:vw,vh,x,y=w,h,0,0
        if self.mode=='image' and self.original is not None:
            from PIL import Image,ImageTk
            im=self.original.copy();im.thumbnail((max(1,int(vw)),max(1,int(vh))),Image.Resampling.LANCZOS)
            self.photo=ImageTk.PhotoImage(im,master=self)
            self.create_image(x+vw/2,y+vh/2,image=self.photo)
            return
        self.photo=None
        head,body,bg,fg,family,size,kind,footer=self.payload
        self.create_rectangle(x,y,x+vw,y+vh,fill=bg,outline='')
        if not (head or body or footer):return
        pad=max(8,vw*.085);tw=max(10,vw-2*pad)
        factor=min(vh/540,vw/960)
        base=max(8,min(int(size*factor),int(vh*.25)))
        header_size=max(8,round(16*factor));foot_size=max(7,round(15*factor))
        top=y+vh*.08;bottom=y+vh*.92
        if head:
            self.create_text(x+pad,top,anchor='nw',text=head.upper(),fill=fg,font=(family,-header_size,'bold'),width=tw)
            self.create_rectangle(x+pad,top+header_size*1.6,x+pad+vw*.045,top+header_size*1.6+max(1,vh*.006),fill=fg,outline='')
            top+=header_size*2.7
        if footer:
            bottom-=vh*.19
            self.create_line(x+pad,bottom+vh*.025,x+vw-pad,bottom+vh*.025,fill=fg)
            self.create_text(x+pad,bottom+vh*.05,anchor='nw',text=footer,fill=fg,font=(family,-foot_size),width=tw)
        align='left' if kind=='bible_reference' else 'center'
        font=None
        item=None
        for n in range(base,6,-1):
            font=tkfont.Font(root=self,family=family,size=-n,weight='normal')
            if item is not None:self.delete(item)
            item=self.create_text(x+pad if align=='left' else x+vw/2,(top+bottom)/2,
                anchor='w' if align=='left' else 'center',text=body,fill=fg,font=font,width=tw,justify=align)
            box=self.bbox(item)
            if not box or (box[3]-box[1]<=bottom-top and box[2]-box[0]<=tw+4):break
        # Keep the named font alive for the lifetime of the canvas item.
        self.render_font=font

class StudioUI:
    def build_ui(self):
        self.r.configure(bg=BG);self.r.title('Worship Studio 0.4 – Testversion')
        sw,sh=self.r.winfo_screenwidth(),self.r.winfo_screenheight()
        self.r.geometry(f'{min(1440,max(900,sw-80))}x{min(900,max(640,sh-100))}')
        self.r.minsize(1000,680)
        self.r.option_add('*Listbox.background',WELL)
        self.r.option_add('*Listbox.foreground',INK)
        self.r.option_add('*Text.background',WELL)
        self.r.option_add('*Text.foreground',INK)
        self.r.option_add('*Text.insertBackground',INK)
        self.r.option_add('*Toplevel.background',BG)
        self.undo_rows=None;self.timer_job=None
        self.live_name=tk.StringVar(value='Keine Ausgabe')
        self.plan_count=tk.StringVar(value='0 Positionen')
        self.selection_title=tk.StringVar(value='Wähle einen Programmpunkt')
        self.slide_count=tk.StringVar(value='0 Folien')
        self.override=tk.StringVar(value='Standard')
        style=ttk.Style(self.r);style.theme_use('clam')
        style.configure('.',background=PANEL,foreground=INK,font=('TkDefaultFont',10))
        style.configure('TFrame',background=PANEL)
        style.configure('TLabel',background=PANEL,foreground=INK)
        style.configure('TButton',background=RAISED,foreground=INK,borderwidth=0,padding=(11,8),relief='flat')
        style.map('TButton',background=[('active',EDGE),('pressed',ACTIVE)])
        style.configure('Accent.TButton',background=ACCENT,foreground='white',font=('TkDefaultFont',11,'bold'),padding=(14,9))
        style.map('Accent.TButton',background=[('active',ACTIVE),('pressed',ACTIVE)])
        style.configure('Danger.TButton',background='#482936',foreground='#ffe1e7',padding=(11,8))
        style.map('Danger.TButton',background=[('active','#693546')])
        style.configure('Rail.TButton',anchor='w',background=PANEL,foreground=INK,padding=(12,9))
        style.map('Rail.TButton',background=[('active',RAISED)])
        style.configure('TCheckbutton',background=PANEL,foreground=INK,padding=(4,4))
        style.map('TCheckbutton',background=[('active',RAISED)])
        style.configure('TCombobox',fieldbackground=RAISED,background=RAISED,foreground=INK,arrowcolor=INK)
        style.map('TCombobox',fieldbackground=[('readonly',RAISED)],foreground=[('readonly',INK)],selectbackground=[('readonly',RAISED)],selectforeground=[('readonly',INK)])
        style.configure('TEntry',fieldbackground=WELL,foreground=INK,insertcolor=INK)
        style.configure('TSpinbox',fieldbackground=WELL,foreground=INK,arrowcolor=INK)
        style.configure('Vertical.TScrollbar',background=RAISED,troughcolor=WELL,bordercolor=WELL,arrowcolor=MUTED)
        self.r.option_add('*TCombobox*Listbox.background',WELL)
        self.r.option_add('*TCombobox*Listbox.foreground',INK)

        root=tk.Frame(self.r,bg=BG);root.pack(fill='both',expand=True,padx=15,pady=14)
        root.grid_columnconfigure(1,weight=1);root.grid_rowconfigure(1,weight=1)
        head=tk.Frame(root,bg=BG);head.grid(row=0,column=0,columnspan=2,sticky='ew',pady=(0,12))
        self.logo_slot=tk.Label(head,bg=BG,fg=VIOLET,font=('TkDefaultFont',19,'bold'),text='WS',padx=8)
        self.logo_slot.pack(side='left',padx=(0,8))
        brand=tk.Frame(head,bg=BG);brand.pack(side='left')
        tk.Label(brand,text='Worship Studio',bg=BG,fg=INK,font=('TkDefaultFont',20,'bold')).pack(anchor='w')
        tk.Label(brand,text='Gottesdienst vorbereiten & präsentieren',bg=BG,fg=MUTED,font=('TkDefaultFont',10)).pack(anchor='w')
        tk.Label(head,text='0.4   /   TESTVERSION',bg=BG,fg=MUTED,font=('TkDefaultFont',10,'bold')).pack(side='right',padx=8)
        self.update_logo()

        rail=tk.Frame(root,bg=PANEL,padx=10,pady=10);rail.grid(row=1,column=0,sticky='ns',padx=(0,12))
        def group(title,actions):
            tk.Label(rail,text=title,bg=PANEL,fg=MUTED,font=('TkDefaultFont',9,'bold'),anchor='w').pack(fill='x',pady=(10,4))
            for label,fn in actions:ttk.Button(rail,text=label,command=fn,style='Rail.TButton',width=19).pack(fill='x',pady=1)
        ttk.Button(rail,text='Ablauf öffnen',command=self.open,style='Accent.TButton').pack(fill='x',pady=(0,3))
        group('VORBEREITEN',[('Neuer Ablauf',self.new_plan),('Speichern',self.save),('Liedbibliothek',self.library),('Neues Lied',self.new),('Bibelstelle',self.add_bible),('Bild hinzufügen',self.add_image),('Countdown',self.add_countdown),('Live-Kamera',self.add_camera)])
        group('EINRICHTEN',[('Bildschirme',self.settings),('Design',self.design),('Bibelmodule',self.modules),('Eigenes Logo',self.choose_logo)])
        ttk.Button(rail,text='Ablauf prüfen',command=self.preflight).pack(side='bottom',fill='x',pady=(10,0))

        body=tk.Frame(root,bg=BG);body.grid(row=1,column=1,sticky='nsew')
        body.grid_columnconfigure(0,weight=1,minsize=230);body.grid_columnconfigure(1,weight=3,minsize=470);body.grid_rowconfigure(0,weight=1)
        plan=tk.Frame(body,bg=PANEL,padx=13,pady=13);plan.grid(row=0,column=0,sticky='nsew',padx=(0,12))
        tk.Label(plan,text='Ablaufplan',bg=PANEL,fg=INK,font=('TkDefaultFont',15,'bold')).pack(anchor='w')
        tk.Label(plan,textvariable=self.plan_count,bg=PANEL,fg=MUTED).pack(anchor='w',pady=(2,10))
        self.list=self.make_list(plan,12)
        self.list.bind('<<ListboxSelect>>',self.select)
        self.list.bind('<Double-Button-1>',lambda e:self.go())
        actions=tk.Frame(plan,bg=PANEL);actions.pack(fill='x',pady=(10,0))
        for label,fn in [('+ Text',self.note),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),('−',self.remove),('↶',self.undo)]:
            ttk.Button(actions,text=label,command=fn).pack(side='left',padx=(0,3))
        tk.Label(plan,text='Doppelklick: ausgewählte Folie senden',bg=PANEL,fg=MUTED,wraplength=230,justify='left').pack(anchor='w',pady=(10,0))

        work=tk.Frame(body,bg=BG);work.grid(row=0,column=1,sticky='nsew');work.grid_columnconfigure(0,weight=1);work.grid_rowconfigure(1,weight=3);work.grid_rowconfigure(3,weight=2)
        top=tk.Frame(work,bg=PANEL,padx=12,pady=10);top.grid(row=0,column=0,sticky='ew',pady=(0,10))
        tk.Label(top,textvariable=self.selection_title,bg=PANEL,fg=INK,font=('TkDefaultFont',13,'bold'),anchor='w').pack(fill='x')
        opts=tk.Frame(top,bg=PANEL);opts.pack(fill='x',pady=(6,0))
        tk.Label(opts,text='Ausgabe',bg=PANEL,fg=MUTED).pack(side='left')
        for n,v in self.targets.items():ttk.Checkbutton(opts,text=n,variable=v,command=self.route).pack(side='left',padx=3)
        opts2=tk.Frame(top,bg=PANEL);opts2.pack(fill='x',pady=(3,0))
        tk.Label(opts2,text='Überschrift',bg=PANEL,fg=MUTED).pack(side='left',padx=(0,6))
        c=ttk.Combobox(opts2,textvariable=self.override,values=['Standard','Ein','Aus'],width=9,state='readonly');c.pack(side='left');c.bind('<<ComboboxSelected>>',lambda e:self.route())
        tk.Label(opts2,text='Design',bg=PANEL,fg=MUTED).pack(side='left',padx=(14,6))
        c=ttk.Combobox(opts2,textvariable=self.theme,values=list(self.theme_names)+['Eigenes'],width=12,state='readonly');c.pack(side='left');c.bind('<<ComboboxSelected>>',lambda e:self.route())
        views=tk.Frame(work,bg=BG);views.grid(row=1,column=0,sticky='nsew',pady=(0,10));views.grid_columnconfigure(0,weight=1);views.grid_columnconfigure(1,weight=1);views.grid_rowconfigure(0,weight=1)
        for idx,heading,color in [(0,'VORSCHAU',VIOLET),(1,'LIVE · BEAMER',GREEN)]:
            p=tk.Frame(views,bg=PANEL,padx=10,pady=9);p.grid(row=0,column=idx,sticky='nsew',padx=(0,5) if idx==0 else (5,0))
            tk.Label(p,text=heading,bg=PANEL,fg=color,font=('TkDefaultFont',10,'bold')).pack(anchor='w',pady=(0,6))
            v=SlideSurface(p,preview=True,width=250,height=150);v.pack(fill='both',expand=True)
            if idx==0:self.preview=v;v.clear('Vorschau')
            else:
                self.live=v;v.clear()
                tk.Label(p,textvariable=self.live_name,bg=PANEL,fg=MUTED,anchor='w').pack(fill='x',pady=(5,0))
        control=tk.Frame(work,bg=BG);control.grid(row=2,column=0,sticky='ew',pady=(0,10))
        ttk.Button(control,text='Live anzeigen  ·  F5',command=self.go,style='Accent.TButton').pack(side='left')
        ttk.Button(control,text='Nächste Folie  ·  F6',command=self.next).pack(side='left',padx=7)
        ttk.Button(control,text='Schwarz',command=self.black,style='Danger.TButton').pack(side='right')
        fol=tk.Frame(work,bg=PANEL,padx=12,pady=10);fol.grid(row=3,column=0,sticky='nsew')
        h=tk.Frame(fol,bg=PANEL);h.pack(fill='x',pady=(0,5))
        tk.Label(h,text='Folien',bg=PANEL,fg=INK,font=('TkDefaultFont',13,'bold')).pack(side='left')
        tk.Label(h,textvariable=self.slide_count,bg=PANEL,fg=MUTED).pack(side='right')
        self.parts=self.make_list(fol,11);self.parts.bind('<<ListboxSelect>>',self.preview_slide);self.parts.bind('<Double-Button-1>',lambda e:self.go())
        status=tk.Frame(root,bg=BG);status.grid(row=2,column=0,columnspan=2,sticky='ew',pady=(10,0))
        tk.Label(status,textvariable=self.status,bg=BG,fg=MUTED,anchor='w').pack(side='left',fill='x',expand=True)
        tk.Label(status,text='LOKAL  /  OBS SEPARAT',bg=BG,fg=GREEN,font=('TkDefaultFont',9,'bold')).pack(side='right')
        self.r.bind('<Control-o>',lambda e:self.open())
        self.r.bind('<Control-s>',lambda e:self.save())
        self.r.bind('<Control-z>',lambda e:self.undo())

    def make_list(self,parent,size):
        f=tk.Frame(parent,bg=WELL);f.pack(fill='both',expand=True)
        l=tk.Listbox(f,bg=WELL,fg=INK,selectbackground=ACTIVE,selectforeground='white',borderwidth=0,
                     highlightthickness=0,exportselection=False,activestyle='none',font=('TkDefaultFont',size),height=4,width=15)
        l.pack(side='left',fill='both',expand=True)
        sb=ttk.Scrollbar(f,orient='vertical',command=l.yview);sb.pack(side='right',fill='y');l.configure(yscrollcommand=sb.set)
        return l

    def update_logo(self):
        """Use the exact original image once supplied, not a redrawn substitute."""
        from PIL import Image,ImageTk
        user=self.data_home/'logo.png'
        bundled=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'/'logo.png'
        p=user if user.is_file() else bundled
        if not p.is_file():return
        try:
            with Image.open(p) as im:im=im.convert('RGBA')
            icon=im.copy();icon.thumbnail((128,128))
            self.brand_icon=ImageTk.PhotoImage(icon,master=self.r);self.r.iconphoto(True,self.brand_icon)
            im.thumbnail((100,55));self.brand_image=ImageTk.PhotoImage(im,master=self.r)
            self.logo_slot.config(image=self.brand_image,text='')
        except Exception as e:self.status.set('Logo konnte nicht geladen werden: '+str(e))

    def choose_logo(self):
        p=fd.askopenfilename(parent=self.r,title='Original-Logo auswählen',filetypes=[('Bilddatei','*.png *.jpg *.jpeg *.webp *.bmp')])
        if not p:return
        def save():
            from PIL import Image
            with Image.open(p) as im:
                im=im.convert('RGBA');im.thumbnail((2048,2048));im.save(self.data_home/'logo.png')
            self.update_logo();self.status.set('Logo gespeichert')
        self.guarded(save)

    def new_plan(self):
        if self.rows and not mb.askyesno('Neuer Ablauf','Aktuellen Ablauf durch einen leeren Ablauf ersetzen? Vorher ggf. speichern.',parent=self.r):return
        self.undo_rows=copy.deepcopy(self.rows);self.rows=[];self.refresh();self.status.set('Neuer Ablauf')

    def undo(self):
        if self.undo_rows is None:return
        self.rows,self.undo_rows=self.undo_rows,None;self.refresh(0);self.status.set('Letzte Entfernung rückgängig gemacht')

    def add_image(self):
        p=fd.askopenfilename(parent=self.r,title='Bild hinzufügen',filetypes=[('Bilddatei','*.png *.jpg *.jpeg *.bmp *.webp *.gif')])
        if not p:return
        def add():
            from PIL import Image
            src=Path(p)
            if src.suffix.lower() not in IMAGE_SUFFIXES:raise ValueError('Bildformat nicht unterstützt')
            with Image.open(src) as im:im.verify()
            media=self.data_home/'media';media.mkdir(exist_ok=True)
            dst=media/(uuid.uuid4().hex+src.suffix.lower());shutil.copy2(src,dst)
            self.append({'title':src.stem,'kind':'image','path':str(dst)})
        self.guarded(add)

    def add_countdown(self):
        n=sd.askinteger('Countdown','Dauer in Minuten',initialvalue=5,minvalue=1,maxvalue=1440,parent=self.r)
        if n is not None:self.append({'title':f'Countdown · {n} Min.','kind':'countdown','seconds':n*60})

    def preflight(self):
        w=tk.Toplevel(self.r);w.title('Ablaufprüfung');w.geometry('640x420')
        issues=check_plan(self.rows,self.resolve_bible,self.section_key)
        h=tk.Label(w,text=f'{len(issues)} Hinweise bei {len(self.rows)} Positionen',font=('TkDefaultFont',15,'bold'),bg=PANEL,fg=INK)
        h.pack(anchor='w',padx=14,pady=12)
        l=self.make_list(w,11)
        for i,msg in issues:l.insert('end',f'{i+1:02d}  {self.rows[i].get("title","")}  —  {msg}')
        if not issues:l.insert('end','Keine bekannten Inhaltsprobleme gefunden.')
        def jump(e=None):
            if issues and l.curselection():
                i=issues[l.curselection()[0]][0];self.list.selection_clear(0,'end');self.list.selection_set(i);self.list.see(i);self.select();w.destroy()
        l.bind('<Double-Button-1>',jump)
        tk.Label(w,text='Kamera, Bildschirme und OBS müssen separat praktisch geprüft werden.',bg=PANEL,fg=MUTED,wraplength=580).pack(padx=10,pady=10)
        ttk.Button(w,text='Position öffnen',command=jump).pack(pady=(0,10))

    def stop_timer(self):
        if self.timer_job is not None:self.r.after_cancel(self.timer_job);self.timer_job=None

    def start_timer(self,seconds,active,bg,fg):
        deadline=time.monotonic()+seconds
        def tick():
            self.timer_job=None;n=max(0,deadline-time.monotonic());s=format_timer(n)
            for name in active:
                if name in self.windows and self.windows[name][0].winfo_exists():
                    self.windows[name][1].text_slide('',s,bg,fg,self.font.get(),92,'countdown')
            if 'Beamer' in active and 'Beamer' in self.windows and self.windows['Beamer'][0].winfo_exists():self.live.text_slide('',s,bg,fg,self.font.get(),92,'countdown')
            if n>0:self.timer_job=self.r.after(200,tick)
        tick()

    def draw_image(self,view,path):
        from PIL import Image,ImageOps
        with Image.open(path) as im:
            image=ImageOps.exif_transpose(im).convert('RGB');image.thumbnail((4096,4096))
        view.image_slide(image)
