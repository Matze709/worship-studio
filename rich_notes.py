"""Rich text notes, with JSON-compatible styles and shared canvas renderer."""
import copy
import re
import tkinter as tk
from tkinter import ttk, font as tkfont
from importer import normalize_text

def normalize_runs(runs, text='', size=48):
    result=[]
    for r in runs or [{'text':text,'size':size}]:
        t=str(r.get('text',''))
        if not t:continue
        style={'bold':bool(r.get('bold')),'strike':bool(r.get('strike')),'italic':bool(r.get('italic')),
               'size':max(12,min(120,int(r.get('size',size))))}
        if result and all(result[-1][k]==v for k,v in style.items()):result[-1]['text']+=t
        else:result.append(dict(style,text=t))
    return result

def render_rich(canvas,runs,x,y,width,height,fg,family,factor,tags=(),display_scale=1.):
    """Wrap styled text at word boundaries, fit to the available rectangle."""
    runs=normalize_runs(runs)
    if not runs:return []
    width/=display_scale;height/=display_scale
    tokens=[(token,r) for r in runs for token in re.findall(r'\n|[^\S\n]+|[^\s]+',normalize_text(r['text']))]
    def layout(scale):
        fonts={};lines=[];line=[];used=0;lineheight=0
        def font(r):
            key=(r['bold'],r['strike'],r['italic'],max(6,round(r['size']*factor*scale)))
            if key not in fonts:
                fonts[key]=tkfont.Font(root=canvas,family=family,size=-key[3],weight='bold' if key[0] else 'normal',overstrike=key[1],slant='italic' if key[2] else 'roman')
            return fonts[key]
        def finish(f):
            nonlocal line,used,lineheight
            lines.append((line,used,max(lineheight,f.metrics('linespace'))))
            line=[];used=0;lineheight=0
        for token,r in tokens:
            f=font(r)
            if token=='\n':finish(f);continue
            if token.isspace() and not line:continue
            tw=f.measure(token)
            if used+tw>width and line:
                finish(f)
                if token.isspace():continue
            if tw>width:
                for ch in token:
                    cw=f.measure(ch)
                    if used+cw>width and line:finish(f)
                    line.append((ch,f,used));used+=cw;lineheight=max(lineheight,f.metrics('linespace'))
            else:
                line.append((token,f,used));used+=tw;lineheight=max(lineheight,f.metrics('linespace'))
        if line or not lines or tokens[-1][0]=='\n':finish(font(runs[-1]))
        total=sum(h for _,_,h in lines)
        return lines,total,fonts
    scale=1.
    while True:
        lines,total,fonts=layout(scale)
        if total<=height or scale<=.12:break
        scale*=.85
    if total>height:
        # Do not silently crop text on the projector. Thumbnails can show a hint.
        canvas.create_text(x+width*display_scale/2,y+height*display_scale/2,text='Text zu lang – bitte auf mehrere Folien verteilen.',fill=fg,width=width*display_scale,font=(family,-max(1,round(16*factor*display_scale))),justify='center',tags=tags)
        return []
    scaled={}
    for f in fonts.values():
        actual=f.actual()
        scaled[str(f)]=tkfont.Font(root=canvas,family=family,size=-max(1,round(abs(actual['size'])*display_scale)),weight=actual['weight'],overstrike=actual['overstrike'],slant=actual['slant'])
        # Tk actual size can be expressed in points; use configured pixel size.
        scaled[str(f)].configure(size=-max(1,round(abs(int(f.cget('size')))*display_scale)))
    yy=max(0,(height-total)/2)
    for line,used,h in lines:
        for token,f,offset in line:
            canvas.create_text(x+((width-used)/2+offset)*display_scale,y+(yy+h/2)*display_scale,text=token,anchor='w',font=scaled[str(f)],fill=fg,tags=tags)
        yy+=h
    return list(scaled.values())

class RichNoteTools:
    def note_editor(self,row=None):
        p=self.ui_palette
        w=self.dialog_window('Text bearbeiten' if row else 'Text hinzufügen','Mehrzeiliger Text mit Formatierungen für die Präsentation.',(820,680))
        w.minsize(540,440)
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        title=tk.StringVar(master=w,value=row.get('title','') if row else '')
        ttk.Label(f,text='TITEL IM ABLAUF (OPTIONAL)',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Entry(f,textvariable=title).pack(fill='x',pady=(5,12))
        toolbar=ttk.Frame(f);toolbar.pack(fill='x',pady=(0,8))
        size=tk.StringVar(master=w,value=str(self.size.get()))
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        text=tk.Text(holder,wrap='word',undo=True,height=14,padx=12,pady=10,exportselection=False,font=('TkDefaultFont',14))
        scroll=ttk.Scrollbar(holder,command=text.yview);scroll.pack(side='right',fill='y')
        text.pack(side='left',fill='both',expand=True);text.configure(yscrollcommand=scroll.set)
        styles={};fonts={}
        def tag_for(r):
            key=(bool(r.get('bold')),bool(r.get('strike')),bool(r.get('italic')),int(r.get('size',self.size.get())))
            tag='fmt'+str(key).replace(' ','')
            if tag not in styles:
                styles[tag]=dict(bold=key[0],strike=key[1],italic=key[2],size=key[3])
                fonts[tag]=tkfont.Font(root=w,family='TkDefaultFont',size=max(10,round(key[3]*.36)),weight='bold' if key[0] else 'normal',overstrike=key[1],slant='italic' if key[2] else 'roman')
                text.tag_configure(tag,font=fonts[tag])
            return tag
        default=dict(bold=False,strike=False,italic=False,size=self.size.get())
        def style_at(idx):
            return next((styles[t] for t in text.tag_names(idx) if t in styles),default)
        for r in normalize_runs(row.get('rich_runs') if row else None,row.get('body',row.get('title','')) if row else '',self.size.get()):
            text.insert('end',r['text'],tag_for(r))
        def format_text(key,value=None):
            # With no selection apply to the entire current note.
            bounds=text.tag_ranges('sel')
            a,b=(bounds[0],bounds[1]) if bounds else ('1.0','end-1c')
            if not text.compare(a,'<',b):return
            if value is None:value=not style_at(a)[key]
            positions=[];idx=text.index(a)
            while text.compare(idx,'<',b):
                nxt=text.index(idx+'+1c');r=dict(style_at(idx));r[key]=value
                tag=tag_for(r)
                if positions and positions[-1][2]==tag:positions[-1]=(positions[-1][0],nxt,tag)
                else:positions.append((idx,nxt,tag))
                idx=nxt
            for tag in styles:text.tag_remove(tag,a,b)
            for start,end,tag in positions:text.tag_add(tag,start,end)
            text.focus_set()
        def apply_size(e=None):
            try:
                n=int(size.get())
                if not 12<=n<=120:raise ValueError()
            except ValueError:
                from tkinter import messagebox
                messagebox.showerror('Schriftgröße','Bitte 12 bis 120 eingeben.',parent=w);return
            format_text('size',n)
        for label,key in [('Fett','bold'),('Kursiv','italic'),('Durchgestrichen','strike')]:
            ttk.Button(toolbar,text=label,command=lambda k=key:format_text(k)).pack(side='left',padx=(0,5))
        ttk.Label(toolbar,text='Größe').pack(side='left',padx=(8,4))
        combo=ttk.Combobox(toolbar,textvariable=size,values=[18,24,32,40,48,56,64,80,96,120],width=5);combo.pack(side='left')
        combo.bind('<<ComboboxSelected>>',apply_size);combo.bind('<Return>',apply_size)
        ttk.Button(toolbar,text='Anwenden',command=apply_size).pack(side='left',padx=5)
        ttk.Label(f,text='Text markieren, um nur die Auswahl zu formatieren. Ohne Markierung gilt die Formatierung für den gesamten Text.',style='DialogMuted.TLabel',wraplength=700).pack(anchor='w',pady=8)
        def save():
            body=text.get('1.0','end-1c')
            if not body.strip():raise ValueError('Bitte Text eingeben.')
            if len(body)>6000:raise ValueError('Bitte den Text auf mehrere Folien verteilen (max. 6000 Zeichen je Text).')
            runs=[];idx='1.0'
            while text.compare(idx,'<','end-1c'):
                nxt=text.index(idx+'+1c');runs.append(dict(style_at(idx),text=text.get(idx,nxt)));idx=nxt
            value=dict(row or {},kind='note',title=title.get().strip() or body.strip().splitlines()[0][:80],body=body,rich_runs=normalize_runs(runs))
            if row is None:self.append(value)
            else:
                i=next(i for i,r in enumerate(self.rows) if r is row)
                self.record_undo('Text bearbeitet: '+row.get('title',''));self.rows[i]=value;self.refresh(i)
            w.destroy()
        buttons=ttk.Frame(f);buttons.pack(fill='x')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Speichern' if row else 'Zum Ablauf hinzufügen',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')
        text.focus_set()
