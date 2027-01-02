"""Rich text notes, with JSON-compatible styles and shared canvas renderer."""
import copy
import re
import tkinter as tk
from font_size_controls import font_size_dropdown
from tkinter import ttk, font as tkfont
from importer import normalize_text
from workspace_style import FormatButton


class NoteSelection:
    """Keep the text selection across focus changes to the formatting toolbar."""
    def __init__(self,text):
        self.text=text;self.saved=()
        text.bind('<ButtonPress-1>',self.clear,add='+')
        for event in ('<<Selection>>','<KeyRelease>','<ButtonRelease-1>','<FocusOut>'):
            text.bind(event,self.capture,add='+')

    def clear(self,event=None):
        self.saved=()

    def capture(self,event=None):
        bounds=self.text.tag_ranges('sel')
        if bounds:self.saved=tuple(map(str,bounds))
        elif self.text.focus_get() is self.text:self.clear()

    def bounds(self):
        bounds=self.text.tag_ranges('sel')
        if bounds:return tuple(map(str,bounds))
        # Never reuse a previous selection after the user deliberately
        # placed the caret inside the editor without selecting text.
        if self.text.focus_get() is self.text:self.clear()
        if self.saved and self.text.compare(self.saved[0],'<',self.saved[1]):return self.saved
        return ()

    def restore(self,bounds):
        self.text.focus_set()
        self.text.tag_remove('sel','1.0','end')
        self.text.tag_add('sel',*bounds)
        self.saved=tuple(bounds)


def note_format_selection(text,styles,key,bounds=None):
    """Report a formatting attribute of the selection, never the whole note."""
    bounds=text.tag_ranges('sel') if bounds is None else bounds
    if not bounds:return 'Keine Auswahl'
    a,b=bounds
    if not text.compare(a,'<',b):return 'Keine Auswahl'
    total=(text.count(a,b,'chars') or (0,))[0]
    bold=0
    for tag,style in styles.items():
        if not style.get(key):continue
        ranges=text.tag_ranges(tag)
        for start,end in zip(ranges[::2],ranges[1::2]):
            if text.compare(start,'<',a):start=a
            if text.compare(end,'>',b):end=b
            if text.compare(start,'<',end):bold+=(text.count(start,end,'chars') or (0,))[0]
    return 'Normal' if not bold else 'Fett' if bold==total else 'Gemischt'

def note_weight_selection(text,styles,bounds=None):
    return note_format_selection(text,styles,'bold',bounds)


def format_selected_text(text,selection,styles,style_at,tag_for,key,value=None):
    """Retag only the selected characters while preserving other attributes."""
    bounds=selection.bounds()
    if not bounds:return False
    a,b=bounds
    if not text.compare(a,'<',b):return False
    if value is None:value=note_format_selection(text,styles,key,bounds)!='Fett' if key in ('bold','italic','underline','strike') else not style_at(a)[key]
    runs=[];idx=text.index(a)
    while text.compare(idx,'<',b):
        nxt=text.index(idx+'+1c');style=dict(style_at(idx));style[key]=value
        tag=tag_for(style)
        if runs and runs[-1][2]==tag:runs[-1]=(runs[-1][0],nxt,tag)
        else:runs.append((idx,nxt,tag))
        idx=nxt
    for tag in styles:text.tag_remove(tag,a,b)
    for start,end,tag in runs:text.tag_add(tag,start,end)
    selection.restore(bounds)
    return True


def selected_bullet_lines(text,selection):
    """Only paragraphs intersecting a nonempty selection; exclude the next line."""
    bounds=selection.bounds()
    if not bounds or not text.compare(bounds[0],'<',bounds[1]):return []
    first=int(text.index(bounds[0]+' linestart').split('.')[0])
    last=int(text.index(bounds[1]+'-1c linestart').split('.')[0])
    return [(f'{n}.0',text.get(f'{n}.0',f'{n}.0+2c')=='• ')
            for n in range(first,last+1)]


def toggle_selected_bullets(text,selection,style_at,tag_for):
    """Add/remove list markers on selected paragraphs without changing their text styles."""
    lines=selected_bullet_lines(text,selection)
    if not lines:return False
    a,b=selection.bounds()
    remove=all(marked for _,marked in lines)
    # Marks track the original selection across inserted or removed prefixes.
    start,end='note_bullet_start','note_bullet_end'
    text.mark_set(start,a);text.mark_gravity(start,'left')
    text.mark_set(end,b);text.mark_gravity(end,'right')
    try:
        for idx,marked in reversed(lines):
            if remove:text.delete(idx,idx+'+2c')
            elif not marked:text.insert(idx,'• ',tag_for(style_at(idx)))
        bounds=(text.index(start),text.index(end))
    finally:text.mark_unset(start,end)
    if text.compare(bounds[0],'<',bounds[1]):selection.restore(bounds)
    else:
        text.tag_remove('sel','1.0','end');selection.clear()
    return True


def note_format_buttons(parent,text,styles,p,apply,selection,bullet=None):
    """Independent selection-formatting tiles with synchronized states."""
    controls={}
    def sync(*args):
        bounds=selection.bounds()
        for key,control in controls.items():
            if key=='bullet':
                lines=selected_bullet_lines(text,selection)
                control.set_active(bool(lines) and all(marked for _,marked in lines))
            else:control.set_active(note_format_selection(text,styles,key,bounds)=='Fett')
    def choose(key):
        value=note_format_selection(text,styles,key,selection.bounds())!='Fett'
        apply(key,value);sync()
    for key in ('bold','italic','underline','strike'):
        control=FormatButton(parent,lambda key=key:choose(key),p,icon='format_'+key)
        control.pack(side='left',padx=(0,4))
        controls[key]=control
    if bullet is not None:
        def choose_bullet():
            bullet();sync()
        control=FormatButton(parent,choose_bullet,p,icon='format_bullet')
        control.pack(side='left',padx=(5,4));controls['bullet']=control
    for event in ('<<Selection>>','<KeyRelease>','<ButtonRelease-1>','<FocusIn>'):
        text.bind(event,sync,add='+')
    sync()
    return controls,sync

def normalize_runs(runs, text='', size=48):
    result=[]
    for r in runs or [{'text':text,'size':size}]:
        t=str(r.get('text',''))
        if not t:continue
        style={'bold':bool(r.get('bold')),'strike':bool(r.get('strike')),'italic':bool(r.get('italic')),'underline':bool(r.get('underline')),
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
            key=(r['bold'],r['strike'],r['italic'],max(6,round(r['size']*factor*scale)),r['underline'])
            if key not in fonts:
                fonts[key]=tkfont.Font(root=canvas,family=family,size=-key[3],weight='bold' if key[0] else 'normal',overstrike=key[1],slant='italic' if key[2] else 'roman',underline=key[4])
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
        scaled[str(f)]=tkfont.Font(root=canvas,family=family,size=-max(1,round(abs(actual['size'])*display_scale)),weight=actual['weight'],overstrike=actual['overstrike'],slant=actual['slant'],underline=actual['underline'])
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
            key=(bool(r.get('bold')),bool(r.get('strike')),bool(r.get('italic')),int(r.get('size',self.size.get())),bool(r.get('underline')))
            tag='fmt'+str(key).replace(' ','')
            if tag not in styles:
                styles[tag]=dict(bold=key[0],strike=key[1],italic=key[2],size=key[3],underline=key[4])
                fonts[tag]=tkfont.Font(root=w,family='TkDefaultFont',size=max(10,round(key[3]*.36)),weight='bold' if key[0] else 'normal',overstrike=key[1],slant='italic' if key[2] else 'roman',underline=key[4])
                text.tag_configure(tag,font=fonts[tag])
            return tag
        default=dict(bold=False,strike=False,italic=False,underline=False,size=self.size.get())
        def style_at(idx):
            return next((styles[t] for t in text.tag_names(idx) if t in styles),default)
        for r in normalize_runs(row.get('rich_runs') if row else None,row.get('body',row.get('title','')) if row else '',self.size.get()):
            text.insert('end',r['text'],tag_for(r))
        selection=NoteSelection(text)
        def format_text(key,value=None):
            if format_selected_text(text,selection,styles,style_at,tag_for,key,value):sync_weight()
            return 'break'
        def apply_size(e=None):
            try:
                n=int(size.get())
                if not 12<=n<=120:raise ValueError()
            except ValueError:
                from tkinter import messagebox
                messagebox.showerror('Schriftgröße','Bitte 12 bis 120 eingeben.',parent=w);return
            format_text('size',n)
        _,sync_weight=note_format_buttons(toolbar,text,styles,p,format_text,selection,
            bullet=lambda:toggle_selected_bullets(text,selection,style_at,tag_for))
        ttk.Label(toolbar,text='Größe').pack(side='left',padx=(8,4))
        combo=font_size_dropdown(toolbar,size,12,120,width=5);combo.pack(side='left')
        combo.bind('<<ComboboxSelected>>',apply_size);combo.bind('<Return>',apply_size)
        ttk.Label(f,text='Text markieren, um die Auswahl zu formatieren. Ohne Markierung bleibt der Text unverändert.',style='DialogMuted.TLabel',wraplength=700).pack(anchor='w',pady=8)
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

class InlineNoteEditor(ttk.Frame):
    """Edit the selected note locally, then commit a single undoable plan change."""
    def __init__(self,parent,app):
        super().__init__(parent,padding=(0,8,0,0))
        self.app=app;self.row=None;self.loading=False;self.styles={};self.fonts={}
        p=app.ui_palette
        self.resize_grip=tk.Canvas(self,height=12,bg=p['panel'],highlightthickness=0,cursor='sb_v_double_arrow',takefocus=True)
        self.resize_grip.pack(fill='x',pady=(0,4))
        def draw_grip(e):
            self.resize_grip.delete('all')
            self.resize_grip.create_line(e.width/2-18,5,e.width/2+18,5,fill=p['muted'],width=2,capstyle='round')
            self.resize_grip.create_line(e.width/2-18,9,e.width/2+18,9,fill=p['muted'],width=2,capstyle='round')
        self.resize_grip.bind('<Configure>',draw_grip)
        self.resize_grip.bind('<ButtonPress-1>',self.begin_resize)
        self.resize_grip.bind('<B1-Motion>',self.drag_resize)
        self.resize_grip.bind('<Up>',lambda e:self.resize_by(24))
        self.resize_grip.bind('<Down>',lambda e:self.resize_by(-24))
        ttk.Label(self,text='TEXT DIREKT BEARBEITEN',style='DialogSection.TLabel').pack(anchor='w',pady=(0,5))
        toolbar=ttk.Frame(self);toolbar.pack(fill='x',pady=(0,5))
        sizes=ttk.Frame(self);sizes.pack(fill='x',pady=(0,5))
        ttk.Label(sizes,text='Schriftgröße').pack(side='left',padx=(0,5))
        self.size=tk.StringVar(master=self,value=str(app.size.get()))
        box=font_size_dropdown(sizes,self.size,12,120,width=5)
        box.pack(side='left')
        box.bind('<<ComboboxSelected>>',self.apply_size);box.bind('<Return>',self.apply_size)
        holder=ttk.Frame(self);holder.pack(fill='x')
        self.text_holder=holder
        self.text=tk.Text(holder,wrap='word',undo=True,height=6,padx=10,pady=8,exportselection=False,
                          font=('TkDefaultFont',12),bg=p['well'],fg=p['ink'],insertbackground=p['ink'],
                          selectbackground=p['active'],selectforeground='#ffffff',highlightthickness=1,
                          highlightbackground=p['edge'])
        from auto_scrollbar import auto_hide_scrollbar
        scroll=ttk.Scrollbar(holder,command=self.text.yview)
        self.text.pack(side='left',fill='both',expand=True);auto_hide_scrollbar(self.text,scroll)
        self.selection=NoteSelection(self.text)
        self.preferred_text_height=self.text.winfo_reqheight()
        self.text_holder.configure(height=self.preferred_text_height);self.text_holder.pack_propagate(False)
        self.master.bind('<Configure>',self.fit_editor,add='+')
        self.format_buttons,self.sync_weight=note_format_buttons(toolbar,self.text,self.styles,p,self.format,self.selection,bullet=self.bullet)
        self.text.bind('<<Modified>>',self.modified)
        for key,style in [('b','bold'),('i','italic'),('u','underline')]:
            for modifier in ('Control','Command') if __import__('sys').platform=='darwin' else ('Control',):
                self.text.bind('<'+modifier+'-'+key+'>',lambda e,s=style:self.format(s))
        self.text.bind('<Control-Return>',lambda e:self.apply())
        if __import__('sys').platform=='darwin':self.text.bind('<Command-Return>',lambda e:self.apply())
        footer=ttk.Frame(self);footer.pack(fill='x',pady=(6,0))
        self.message=tk.StringVar(master=self,value='')
        ttk.Label(footer,textvariable=self.message,style='DialogMuted.TLabel',wraplength=260).pack(side='left',fill='x',expand=True)
        self.reset_button=ttk.Button(footer,text='Verwerfen',command=self.reset,state='disabled')
        self.reset_button.pack(side='right',padx=(4,0))
        self.save_button=ttk.Button(footer,text='Übernehmen',style='Accent.TButton',command=self.apply,state='disabled')
        self.save_button.pack(side='right')
        self.dirty=False

    def text_height_limit(self):
        # Reserve space for the heading, controls, footer and a small slide
        # overview. The editor is packed before the expandable slide grid.
        parent=self.master
        editor_chrome=self.winfo_reqheight()-self.text_holder.winfo_reqheight()
        other=0
        for widget in parent.pack_slaves():
            if widget is self or widget is self.app.parts:continue
            info=widget.pack_info()
            pady=info.get('pady',0)
            pads=pady if isinstance(pady,(tuple,list)) else (pady,pady)
            other+=widget.winfo_reqheight()+sum(parent.winfo_pixels(str(v)) for v in pads)
        return max(50,parent.winfo_height()-other-editor_chrome-105)

    def fit_editor(self,event=None):
        if self.row is None or not self.winfo_ismapped():return
        height=min(self.preferred_text_height,self.text_height_limit())
        if int(self.text_holder.cget('height'))!=height:self.text_holder.configure(height=height)

    def begin_resize(self,event):
        self.resize_grip.focus_set()
        self.resize_start=(event.y_root,self.text_holder.winfo_height())
        return 'break'

    def drag_resize(self,event):
        start,height=self.resize_start
        self.preferred_text_height=max(50,min(self.text_height_limit(),height+start-event.y_root))
        self.fit_editor()
        return 'break'

    def resize_by(self,delta):
        self.preferred_text_height=max(50,min(self.text_height_limit(),self.text_holder.winfo_height()+delta))
        self.fit_editor()
        return 'break'

    def default_style(self):
        return dict(bold=False,italic=False,strike=False,underline=False,size=self.app.size.get())

    def tag_for(self,r):
        style={k:r.get(k,v) for k,v in self.default_style().items()}
        key=tuple(style.values())
        tag='inline_fmt_'+str(key).replace(' ','')
        if tag not in self.styles:
            self.styles[tag]=style
            self.fonts[tag]=tkfont.Font(root=self,family='TkDefaultFont',size=max(10,round(style['size']*.36)),
                weight='bold' if style['bold'] else 'normal',slant='italic' if style['italic'] else 'roman',
                underline=style['underline'],overstrike=style['strike'])
            self.text.tag_configure(tag,font=self.fonts[tag])
        return tag

    def style_at(self,index):
        return next((self.styles[tag] for tag in self.text.tag_names(index) if tag in self.styles),self.default_style())

    def set_dirty(self,dirty):
        self.dirty=dirty
        self.message.set('Nicht übernommen' if dirty else 'Änderungen wirken erst nach Übernehmen auf die Vorschau.')
        for button in (self.save_button,self.reset_button):button.configure(state='normal' if dirty else 'disabled')

    def modified(self,event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if not self.loading and self.row is not None:self.set_dirty(True)

    def load(self,row):
        self.row=row;self.loading=True
        try:
            self.selection.clear();self.text.delete('1.0','end')
            if row:
                for run in normalize_runs(row.get('rich_runs'),row.get('body',row.get('title','')),self.app.size.get()):
                    self.text.insert('end',run['text'],self.tag_for(run))
            self.text.edit_reset();self.text.edit_modified(False)
            self.size.set(str(self.app.size.get()));self.set_dirty(False);self.sync_weight()
        finally:self.loading=False

    def select_row(self,row):
        row=row if row is not None and row.get('kind')=='note' else None
        if row is self.row:return
        self.load(row)
        if row is None:self.pack_forget()
        else:
            self.pack(side='bottom',fill='x',before=self.app.parts,pady=(5,0))
            self.after_idle(self.fit_editor)

    def format(self,key,value=None):
        if format_selected_text(self.text,self.selection,self.styles,self.style_at,self.tag_for,key,value):
            self.set_dirty(True)
        else:
            self.message.set(('Nicht übernommen · ' if self.dirty else '')+'Bitte zuerst Text markieren.')
        self.sync_weight()
        return 'break'

    def apply_size(self,event=None):
        from tkinter import messagebox
        try:
            size=int(self.size.get())
            if not 12<=size<=120:raise ValueError()
        except ValueError:
            messagebox.showerror('Schriftgröße','Bitte 12 bis 120 eingeben.',parent=self.app.r);return 'break'
        return self.format('size',size)

    def bullet(self):
        if toggle_selected_bullets(self.text,self.selection,self.style_at,self.tag_for):
            self.set_dirty(True)
        else:
            self.message.set(('Nicht übernommen · ' if self.dirty else '')+'Bitte zuerst Text markieren.')
        self.sync_weight()
        return 'break'

    def value(self):
        body=self.text.get('1.0','end-1c')
        if not body.strip():raise ValueError('Bitte Text eingeben.')
        if len(body)>6000:raise ValueError('Bitte den Text auf mehrere Folien verteilen (max. 6000 Zeichen je Text).')
        runs=[];idx='1.0'
        while self.text.compare(idx,'<','end-1c'):
            nxt=self.text.index(idx+'+1c');runs.append(dict(self.style_at(idx),text=self.text.get(idx,nxt)));idx=nxt
        return dict(self.row,body=body,rich_runs=normalize_runs(runs))

    def commit(self):
        if not self.dirty or self.row is None:return True
        from tkinter import messagebox
        try:
            i=next(i for i,row in enumerate(self.app.rows) if row is self.row)
            value=self.value()
            self.app.record_undo('Text bearbeitet: '+self.row.get('title',''))
            self.app.rows[i]=value
            self.row=value;self.set_dirty(False)
            self.app.autosave();self.app.list.schedule()
            return True
        except (ValueError,OSError,StopIteration) as exc:
            messagebox.showerror('Text bearbeiten',str(exc) or 'Textposition nicht mehr vorhanden.',parent=self.app.r)
            return False

    def apply(self):
        if self.commit():self.app.select()
        return 'break'

    def reset(self):
        self.load(self.row)

    def confirm_switch(self,next_row):
        if not self.dirty or next_row is self.row or not any(row is self.row for row in self.app.rows):return True
        from tkinter import messagebox
        answer=messagebox.askyesnocancel('Text bearbeiten','Die Textänderungen wurden noch nicht übernommen. Jetzt übernehmen?',parent=self.app.r)
        if answer is None:return False
        if answer:return self.commit()
        self.load(self.row);return True
