"""Editing helpers and dialogs. No live-output changes are performed here."""
import copy
import re
import sys
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox as mb

SECTION_COLORS={'verse':'#287DA1','chorus':'#B6693A','bridge':'#8056AA','prechorus':'#A04E79','intro':'#218674','outro':'#53677B','other':'#78909B'}
SECTION_NAMES={'verse':'Vers / Strophe','chorus':'Refrain / Chorus','bridge':'Bridge','prechorus':'Pre-Chorus','intro':'Intro','outro':'Outro / Schluss','other':'Sonstige'}
def safe_color(value, fallback):
    return value if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value) else fallback

def section_category(label):
    l=label.strip().casefold()
    if l.startswith(('pre-chorus','prechorus','pre chorus','pre-refrain')):return 'prechorus'
    if l.startswith(('refrain','chorus')):return 'chorus'
    if l.startswith(('bridge','brücke','zwischenspiel')):return 'bridge'
    if l.startswith('intro'):return 'intro'
    if l.startswith(('outro','tag','schluss')):return 'outro'
    if l.startswith(('vers','strophe')):return 'verse'
    return 'other'

def section_color(label, colors=None):
    k=section_category(label)
    return safe_color((colors or {}).get(k),SECTION_COLORS[k])

def contrast(hexcolor):
    values=[int(hexcolor[i:i+2],16)/255 for i in (1,3,5)]
    values=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
    lum=sum(a*b for a,b in zip(values,(.2126,.7152,.0722)))
    return '#111111' if (lum+.05)/.05 >= 1.05/(lum+.05) else '#FFFFFF'

def validate_song(original, metadata, sections, order, key):
    """Preserve unknown metadata and section data; validate order with repeats."""
    result=copy.deepcopy(original)
    if not metadata.get('Title','').strip():raise ValueError('Bitte einen Liedtitel eingeben.')
    if not sections:raise ValueError('Mindestens ein Liedabschnitt ist nötig.')
    seen={}
    for part in sections:
        label=part.get('label','').strip()
        if not label or ',' in label:raise ValueError('Abschnittsname darf nicht leer sein oder ein Komma enthalten.')
        if not part.get('text','').strip():raise ValueError('Text fehlt in '+label)
        k=key(label)
        if k in seen:raise ValueError('Abschnitt doppelt: '+label)
        seen[k]=label
    if not order:raise ValueError('Bitte eine Abspielreihenfolge festlegen.')
    if any(key(x) not in seen for x in order):raise ValueError('Reihenfolge enthält einen unbekannten Abschnitt.')
    result['metadata'].update(metadata)
    result['metadata']['Title']=metadata['Title'].strip()
    result['sections']=copy.deepcopy(sections)
    result['order']=[seen[key(x)] for x in order]
    result['metadata']['VerseOrder']=','.join(result['order'])
    result.pop('warnings',None)
    return result

def bind_context(widget, callback):
    widget.bind('<Button-3>',callback)
    if sys.platform=='darwin':
        widget.bind('<Button-2>',callback)
        widget.bind('<Control-Button-1>',callback)
    widget.bind('<Shift-F10>',callback)

def popup(menu,event,widget):
    x=getattr(event,'x_root',-1);y=getattr(event,'y_root',-1)
    if getattr(event,'type',None)==tk.EventType.KeyPress or x<0 or y<0:
        x=widget.winfo_rootx()+20;y=widget.winfo_rooty()+20
    try:menu.tk_popup(x,y)
    finally:menu.grab_release()
    return 'break'

class EditingTools:
    def context_plan(self,event):
        if getattr(event,'type',None)!=tk.EventType.KeyPress:
            i=int(self.list.canvas.canvasy(event.y)//self.list.row_height)
            if not self.list.choose(i):return 'break'
        return self.context_selected(event,self.list.canvas)

    def context_selected(self,event,widget=None):
        i=self.idx()
        menu=tk.Menu(self.r,tearoff=False)
        if i is not None:
            row=self.rows[i]
            if row.get('song'):
                menu.add_command(label='Lied bearbeiten …',command=lambda:self.edit_existing(row))
            elif row.get('kind')=='heading':
                menu.add_command(label='Überschrift bearbeiten …',command=lambda:self.heading_dialog(row))
            menu.add_command(label='Überschrift davor einfügen …',command=lambda:self.heading_dialog(before=row))
            menu.add_separator()
            menu.add_command(label='Nach oben',command=lambda:self.move(-1))
            menu.add_command(label='Nach unten',command=lambda:self.move(1))
            menu.add_command(label='Entfernen',command=self.remove)
        else:menu.add_command(label='Überschrift hinzufügen …',command=self.heading_dialog)
        return popup(menu,event,widget or self.list.canvas)

    def edit_existing(self,row=None,library_song=None,on_saved=None):
        """Edit an independent draft; commit only after validation."""
        source=row.get('song') if row is not None else library_song
        if not source:return
        original=copy.deepcopy(source)
        sections=copy.deepcopy(original.get('sections',[]))
        order=list(original.get('order',[]))
        w=tk.Toplevel(self.r);w.title('Lied bearbeiten');w.geometry('960x690');w.minsize(760,560);w.transient(self.r)
        w.grab_set()
        root=ttk.Frame(w,padding=16);root.pack(fill='both',expand=True)
        ttk.Label(root,text='Lied bearbeiten',font=('TkDefaultFont',18,'bold')).pack(anchor='w')
        ttk.Label(root,text='Abschnitte und Reihenfolge ändern. Wiederholungen sind ausdrücklich möglich.').pack(anchor='w',pady=(4,10))
        meta=ttk.Frame(root);meta.pack(fill='x')
        variables={}
        for i,(k,label) in enumerate([('Title','Titel'),('Author','Text / Autor'),('Composer','Musik'),('CCLI','CCLI'),('Copyright','Copyright'),('Publisher','Verlag')]):
            f=ttk.Frame(meta);f.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=3)
            ttk.Label(f,text=label,width=13).pack(side='left')
            v=tk.StringVar(value=original.get('metadata',{}).get(k,''));variables[k]=v
            ttk.Entry(f,textvariable=v).pack(side='left',fill='x',expand=True)
        meta.columnconfigure(0,weight=1);meta.columnconfigure(1,weight=1)
        body=ttk.Frame(root);body.pack(fill='both',expand=True,pady=12)
        body.columnconfigure(0,weight=1);body.columnconfigure(1,weight=3);body.columnconfigure(2,weight=1);body.rowconfigure(0,weight=1)
        left=ttk.Frame(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,8))
        center=ttk.Frame(body);center.grid(row=0,column=1,sticky='nsew',padx=(0,8))
        right=ttk.Frame(body);right.grid(row=0,column=2,sticky='nsew')
        ttk.Label(left,text='Abschnitte',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        parts=tk.Listbox(left,exportselection=False,width=16,height=8);parts.pack(fill='both',expand=True,pady=5)
        ttk.Label(center,text='Text des Abschnitts',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        name=tk.StringVar();ttk.Entry(center,textvariable=name).pack(fill='x',pady=5)
        text=tk.Text(center,wrap='word',undo=True,height=10,width=28);text.pack(fill='both',expand=True)
        ttk.Label(right,text='Abspielreihenfolge',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        sequence=tk.Listbox(right,exportselection=False,width=20,height=8);sequence.pack(fill='both',expand=True,pady=5)
        current=[None]
        def flush():
            i=current[0]
            if i is None:return
            old=sections[i]['label'];new=name.get().strip()
            sections[i]['label']=new;sections[i]['text']=text.get('1.0','end-1c')
            if old!=new:
                for j,v in enumerate(order):
                    if self.section_key(v)==self.section_key(old):order[j]=new
        def seq_refresh(i=None):
            sequence.delete(0,'end')
            for n,v in enumerate(order):sequence.insert('end',f'{n+1:02d}  {v}')
            if i is not None and 0<=i<len(order):sequence.selection_set(i);sequence.see(i)
        def load(i):
            current[0]=i;name.set(sections[i]['label'] if i is not None else '')
            text.delete('1.0','end')
            if i is not None:text.insert('1.0',sections[i]['text'])
        def parts_refresh(i=None):
            parts.delete(0,'end')
            for v in sections:parts.insert('end',v['label'])
            if i is not None:parts.selection_set(i);parts.see(i)
            load(i);seq_refresh()
        def choose(e=None):
            if parts.curselection():
                i=parts.curselection()[0];flush();parts_refresh(i)
        def add_section():
            flush();used={self.section_key(x['label']) for x in sections};n=1
            while self.section_key('Vers '+str(n)) in used:n+=1
            sections.append({'label':'Vers '+str(n),'text':''})
            order.append(sections[-1]['label']);parts_refresh(len(sections)-1)
        def delete_section():
            flush();i=current[0]
            if i is None:return
            label=sections[i]['label']
            if not mb.askyesno('Abschnitt entfernen','Abschnitt und alle Wiederholungen aus der Reihenfolge entfernen?',parent=w):return
            sections.pop(i);order[:]=[v for v in order if self.section_key(v)!=self.section_key(label)]
            parts_refresh(min(i,len(sections)-1) if sections else None)
        def add_order():
            flush();i=current[0]
            if i is not None:
                parts_refresh(i);order.append(sections[i]['label']);seq_refresh(len(order)-1)
        def move_order(d):
            sel=sequence.curselection()
            if sel:
                i=sel[0];j=i+d
                if 0<=j<len(order):order[i],order[j]=order[j],order[i];seq_refresh(j)
        def remove_order():
            sel=sequence.curselection()
            if sel:
                i=sel[0];order.pop(i);seq_refresh(min(i,len(order)-1))
        parts.bind('<<ListboxSelect>>',choose)
        ttk.Button(left,text='+ Abschnitt',command=add_section).pack(fill='x',pady=2)
        ttk.Button(left,text='Entfernen',command=delete_section).pack(fill='x',pady=2)
        ttk.Button(center,text='Abschnitt zur Reihenfolge hinzufügen →',command=add_order).pack(fill='x',pady=(8,0))
        buttons=ttk.Frame(right);buttons.pack(fill='x')
        for label,fn in [('↑',lambda:move_order(-1)),('↓',lambda:move_order(1)),('−',remove_order)]:ttk.Button(buttons,text=label,width=3,command=fn).pack(side='left',padx=2)
        parts_refresh(0 if sections else None)
        save_library=tk.BooleanVar(value=row is None)
        foot=ttk.Frame(root);foot.pack(fill='x')
        if row is not None:ttk.Checkbutton(foot,text='Auch in der Liedbibliothek speichern',variable=save_library).pack(side='left')
        def save():
            flush()
            try:
                result=validate_song(original,{k:v.get() for k,v in variables.items()},sections,order,self.section_key)
                if row is not None and not any(x is row for x in self.rows):raise ValueError('Ablauf wurde inzwischen geändert.')
                if save_library.get():
                    title=result['metadata']['Title'];old=original.get('metadata',{}).get('Title')
                    existing=self.db.execute('SELECT 1 FROM songs WHERE title=?',(title,)).fetchone()
                    if existing and not mb.askyesno('Liedbibliothek','Bibliothekseintrag „'+title+'“ ersetzen?',parent=w):return
                    self.store(result,overwrite=True)
                if row is not None:
                    self.undo_rows=copy.deepcopy(self.rows)
                    i=next(i for i,x in enumerate(self.rows) if x is row)
                    # Replace row identity: old LIVE marker must not refer to edited text.
                    replacement=dict(row,song=result,title=result['metadata']['Title'])
                    replacement.pop('warning',None);self.rows[i]=replacement;self.refresh(i)
                    self.status.set('Lied geändert · Live-Ausgabe unverändert')
                if on_saved:on_saved()
                w.destroy()
            except Exception as e:mb.showerror('Lied bearbeiten',str(e),parent=w)
        ttk.Button(foot,text='Abbrechen',command=w.destroy).pack(side='right',padx=5)
        ttk.Button(foot,text='Änderungen speichern',command=save,style='Accent.TButton').pack(side='right')

    def heading_dialog(self,row=None,before=None):
        w=tk.Toplevel(self.r);w.title('Überschrift bearbeiten' if row else 'Überschrift hinzufügen');w.transient(self.r);w.grab_set()
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        original=row or {};title=tk.StringVar(value=original.get('title',''))
        bg=tk.StringVar(value=safe_color(original.get('heading_bg'),'#E7D1B9'))
        fg=tk.StringVar(value=safe_color(original.get('heading_fg'),'#51352A'))
        project=tk.BooleanVar(value=original.get('project',False))
        size=tk.IntVar(value=original.get('heading_size',56))
        ttk.Label(f,text='Überschrift',font=('TkDefaultFont',15,'bold')).pack(anchor='w')
        entry=ttk.Entry(f,textvariable=title,width=44);entry.pack(fill='x',pady=8);entry.focus_set()
        sample=tk.Label(f,textvariable=title,bg=bg.get(),fg=fg.get(),font=('TkDefaultFont',15,'bold'),padx=14,pady=14,wraplength=360)
        sample.pack(fill='x',pady=6)
        for label,var in [('Hintergrundfarbe',bg),('Textfarbe',fg)]:
            def pick(v=var):
                color=colorchooser.askcolor(v.get(),parent=w)[1]
                if color:v.set(color);sample.configure(bg=bg.get(),fg=fg.get())
            ttk.Button(f,text=label,command=pick).pack(fill='x',pady=3)
        ttk.Checkbutton(f,text='Auch als Folie auf den gewählten Bildschirmen anzeigen',variable=project).pack(anchor='w',pady=7)
        line=ttk.Frame(f);line.pack(fill='x')
        ttk.Label(line,text='Schriftgröße der Projektionsfolie').pack(side='left')
        ttk.Spinbox(line,from_=18,to=120,textvariable=size,width=6).pack(side='right')
        def save():
            try:
                t=title.get().strip();n=size.get()
                if not t:raise ValueError('Bitte Überschrift eingeben.')
                if not 18<=n<=120:raise ValueError('Schriftgröße: 18–120.')
                value=dict(original,kind='heading',title=t,heading_bg=bg.get(),heading_fg=fg.get(),project=project.get(),heading_size=n)
                if row is None:value['outputs']=['Beamer']
                self.undo_rows=copy.deepcopy(self.rows)
                if row is not None:i=next(i for i,x in enumerate(self.rows) if x is row);self.rows[i]=value
                else:
                    i=next((i for i,x in enumerate(self.rows) if x is before),len(self.rows));self.rows.insert(i,value)
                self.refresh(i);w.destroy()
            except Exception as e:mb.showerror('Überschrift',str(e),parent=w)
        ttk.Button(f,text='Speichern',command=save,style='Accent.TButton').pack(fill='x',pady=(12,0))

    def section_color_settings(self):
        w=tk.Toplevel(self.r);w.title('Farben der Liedabschnitte');w.transient(self.r);w.grab_set()
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Abschnittsfarben',font=('TkDefaultFont',16,'bold')).pack(anchor='w')
        ttk.Label(f,text='Nur die farbigen Balken im Arbeitsbereich werden geändert.').pack(anchor='w',pady=(4,12))
        colors={k:safe_color(self.cfg.get('section_colors',{}).get(k),v) for k,v in SECTION_COLORS.items()}
        swatches={}
        def paint(k):swatches[k].configure(bg=colors[k],fg=contrast(colors[k]),text=colors[k].upper())
        def pick(k):
            c=colorchooser.askcolor(colors[k],parent=w)[1]
            if c:colors[k]=c;paint(k)
        for k,label in SECTION_NAMES.items():
            line=ttk.Frame(f);line.pack(fill='x',pady=3)
            ttk.Label(line,text=label,width=22).pack(side='left')
            swatches[k]=tk.Label(line,width=12,pady=5);swatches[k].pack(side='left',padx=6);paint(k)
            ttk.Button(line,text='Farbe wählen',command=lambda k=k:pick(k)).pack(side='right')
        def reset():
            colors.update(SECTION_COLORS)
            for k in colors:paint(k)
        def save():
            self.cfg['section_colors']=dict(colors);self.prefs();self.parts.schedule();w.destroy()
        bottom=ttk.Frame(f);bottom.pack(fill='x',pady=(12,0))
        ttk.Button(bottom,text='Standardfarben',command=reset).pack(side='left')
        ttk.Button(bottom,text='Speichern',command=save,style='Accent.TButton').pack(side='right')
        ttk.Button(bottom,text='Abbrechen',command=w.destroy).pack(side='right',padx=5)
