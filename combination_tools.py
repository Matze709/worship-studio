"""Saved, independent two-source presentation positions."""
import copy
from pathlib import Path

VISUAL={'camera','image'}
TEXT={'song','bible_reference','note','countdown'}
LAYOUTS={'split':'Split-Screen','pip':'Bild-in-Bild','overlay':'Textoverlay'}

def compatible(a,b):
    return ((a.get('kind') in VISUAL and b.get('kind') in TEXT) or
            (b.get('kind') in VISUAL and a.get('kind') in TEXT))

def transparency_value(value):
    value=float(value)
    if not 0<=value<=100:raise ValueError('Transparenz muss zwischen 0 und 100 liegen.')
    # Round half up; older saved percentages remain readable.
    return int((value+5)//10)*10

def blend_text_background(image,rect,color,transparency):
    """Composite only the text background onto an RGB frame; glyphs stay opaque."""
    from PIL import Image
    transparency=transparency_value(transparency)
    if transparency==100:return image
    x,y,w,h=rect
    box=(max(0,round(x)),max(0,round(y)),min(image.width,round(x+w)),min(image.height,round(y+h)))
    if box[2]<=box[0] or box[3]<=box[1]:return image
    base=image.convert('RGB') if image.mode!='RGB' else image.copy()
    patch=base.crop(box)
    solid=Image.new('RGB',patch.size,color)
    base.paste(Image.blend(solid,patch,transparency/100),box)
    return base

def make_combination(a,b,layout='split',ratio=50,reverse=False,title=None,transparency=0):
    if not compatible(a,b):raise ValueError('Bitte eine Kamera oder ein Bild mit Lied, Bibel, Text oder Countdown kombinieren.')
    if layout not in LAYOUTS:raise ValueError('Unbekanntes Layout.')
    ratio=int(ratio)
    if not 25<=ratio<=75:raise ValueError('Größenverhältnis muss zwischen 25 und 75 liegen.')
    visual,text=(a,b) if a['kind'] in VISUAL else (b,a)
    result={'kind':'combination','title':title or visual.get('title','Bild')+' + '+text.get('title','Text'),
            'visual':copy.deepcopy(visual),'content':copy.deepcopy(text),'layout':layout,'ratio':ratio,'reverse':bool(reverse),'transparency':transparency_value(transparency)}
    # Route via the combined position, not via either original position.
    for key in ('outputs','theme','heading'):
        if key in text:result[key]=copy.deepcopy(text[key])
    return result

def child_rows(row):
    """Return original embedded positions in plan order; tolerate damaged legacy data."""
    order=row.get('child_order',['visual','content'])
    if order not in (['visual','content'],['content','visual']):order=['visual','content']
    return [row[key] for key in order if isinstance(row.get(key),dict) and row[key].get('kind')]

def group_positions(rows,a,b,value):
    """Move two existing objects into a container at their earliest position."""
    ia=next((i for i,r in enumerate(rows) if r is a),None)
    ib=next((i for i,r in enumerate(rows) if r is b),None)
    if ia is None or ib is None or ia==ib or not compatible(a,b):raise ValueError('Die Ausgangspositionen wurden inzwischen geändert.')
    visual,content=(a,b) if a['kind'] in VISUAL else (b,a)
    value.update(visual=visual,content=content,grouped=True,
                 child_order=['visual','content'] if next(i for i,r in enumerate(rows) if r is visual)<next(i for i,r in enumerate(rows) if r is content) else ['content','visual'])
    start=min(ia,ib)
    for i in sorted((ia,ib),reverse=True):rows.pop(i)
    rows.insert(start,value)
    return start

def release_combination(rows,row):
    """Remove just the container, retaining all original child data."""
    index=next((i for i,r in enumerate(rows) if r is row),None)
    if index is None:raise ValueError('Kombination nicht mehr vorhanden.')
    children=child_rows(row)
    if not row.get('grouped'):
        # 0.14 kept separate original rows. Do not duplicate exact matches.
        children=[child for child in children if not any(r is not row and r==child for r in rows)]
    rows[index:index+1]=children
    return min(index,len(rows)-1)

def migrate_combinations(rows):
    """Only absorb unambiguous exact matches from old 0.14 plans."""
    from plan_groups import group_start
    candidates=[]
    for i,row in enumerate(rows):
        if row.get('kind')!='combination' or row.get('grouped'):continue
        visual,content=row.get('visual',{}),row.get('content',{})
        if not compatible(visual,content):continue
        matches=[[j for j,r in enumerate(rows) if r.get('kind')!='combination' and r==child] for child in (visual,content)]
        if any(len(m)!=1 for m in matches):continue
        a,b=(m[0] for m in matches)
        if a==b or not group_start(rows,a)==group_start(rows,b)==group_start(rows,i):continue
        candidates.append((row,rows[a],rows[b],a,b))
    used={}
    for _,a,b,_,_ in candidates:
        for child in (a,b):used[id(child)]=used.get(id(child),0)+1
    remove_ids=set()
    for row,a,b,ia,ib in candidates:
        if used[id(a)]!=1 or used[id(b)]!=1:continue
        row.update(visual=a,content=b,grouped=True,child_order=['visual','content'] if ia<ib else ['content','visual'])
        remove_ids.update((id(a),id(b)))
    if remove_ids:rows[:]=[r for r in rows if id(r) not in remove_ids]
    return len(remove_ids)//2

def replace_combination_content(rows,row,content,value):
    """Replacing the text child releases the old one and moves the new one in."""
    index=next((i for i,r in enumerate(rows) if r is row),None)
    if index is None:raise ValueError('Kombination nicht mehr vorhanden.')
    old=row['content']
    value.update(visual=row['visual'],content=content,grouped=bool(row.get('grouped')),
                 child_order=list(row.get('child_order',['visual','content'])))
    if content is old:
        rows[index]=value
        return index
    if not row.get('grouped'):raise ValueError('Diese ältere Kombination bitte zuerst auflösen und neu erstellen.')
    source=next((i for i,r in enumerate(rows) if r is content),None)
    if source is None or not compatible(row['visual'],content):raise ValueError('Die neue Position ist nicht mehr verfügbar.')
    rows.pop(source)
    if source<index:index-=1
    rows[index:index+1]=[value,old]
    return index

def combination_parts(row):
    visual=row.get('visual',{});content=row.get('content',{})
    if visual.get('kind') not in VISUAL or content.get('kind') not in TEXT:
        raise ValueError('Ungültige Kombination.')
    if row.get('layout') not in LAYOUTS or not 25<=int(row.get('ratio',50))<=75:
        raise ValueError('Ungültiges Kombinationslayout.')
    transparency_value(row.get('transparency',0))
    if visual['kind']=='image' and not Path(visual.get('path','')).is_file():raise ValueError('Bilddatei der Kombination fehlt.')
    return visual,content

def combination_slides(row,resolve_bible,section_key,format_timer):
    visual,content=combination_parts(row)
    kind=content['kind']
    if content.get('warning'):raise ValueError(content['warning'])
    if kind=='song':
        song=content.get('song')
        if not song:raise ValueError('Lieddatei der Kombination fehlt.')
        from importer import normalize_song_sections, section_pages
        song=normalize_song_sections(song)
        parts={section_key(p['label']):p for p in song['sections']}
        slides=[]
        for key in song['order']:
            part=parts.get(section_key(key))
            if not part or not part['text'].strip():raise ValueError('Liedabschnitt fehlt: '+key)
            slides.extend((part['label'],page) for page in section_pages(part['text'],content.get('song_max_lines',0)))
    elif kind=='bible_reference':slides=resolve_bible(content['reference'])
    elif kind=='countdown':
        seconds=int(content.get('seconds',0))
        if not 1<=seconds<=86400:raise ValueError('Ungültige Timerdauer.')
        slides=[('',format_timer(seconds))]
    else:slides=[('',content.get('body',content.get('title','')))]
    if not slides:raise ValueError('Keine Folien in der Kombination.')
    return slides

def regions(layout,ratio,reverse,x,y,w,h):
    """Visual and text rectangles, plus whether video fills its region."""
    if layout=='split':
        a=w*ratio/100;gap=max(1,w*.004)
        if reverse:return (x+w-a+gap/2,y,a-gap/2,h),(x,y,w-a-gap/2,h),False
        return (x,y,a-gap/2,h),(x+a+gap/2,y,w-a-gap/2,h),False
    if layout=='pip':
        inset_w=w*ratio/100;inset_h=min(h*.65,inset_w*9/16);margin=w*.035
        inset=(x+margin if reverse else x+w-inset_w-margin,y+h-inset_h-h*.04,inset_w,inset_h)
        return (x,y,w,h),inset,True
    if layout=='overlay':
        band=h*ratio/100
        return (x,y,w,h),(x,y if reverse else y+h-band,w,band),True
    raise ValueError('Unbekanntes Layout.')

def position_label(rows,position,parent=None):
    """Use actual plan indices, never the filtered combo-box index."""
    index=next((i for i,r in enumerate(rows) if r is position),None)
    if index is not None:return f'{index+1:02d} · {position.get("title","")}'
    if parent is not None:
        index=next((i for i,r in enumerate(rows) if r is parent),None)
        children=child_rows(parent)
        child=next((j for j,r in enumerate(children) if r is position),None)
        if index is not None and child is not None:return f'{index+1:02d}.{child+1} · {position.get("title","")}'
    return position.get('title','')

class CombinationTools:
    def combination_dialog(self,row):
        import tkinter as tk
        from tkinter import ttk, messagebox as mb
        editing=row.get('kind')=='combination'
        if editing:
            visual,content=combination_parts(row)
            choices=[(visual,content)]+([(visual,other) for other in self.rows if other is not row and compatible(visual,other)] if row.get('grouped') else [])
        else:
            choices=[(row,other) for other in self.rows if other is not row and compatible(row,other)]
        if not choices:
            mb.showinfo('Kombination','Füge zuerst eine passende zweite Ablaufposition hinzu: Kamera oder Bild und Lied, Bibel, Text oder Countdown.',parent=self.r);return
        w=self.dialog_window('Kombination bearbeiten' if editing else 'Ablaufpositionen kombinieren','Zwei Inhalte gleichzeitig auf einer Ausgabe anzeigen.',(860,740))
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        ttk.Label(f,text='ZWEITE POSITION',style='DialogSection.TLabel').pack(anchor='w')
        choice=ttk.Combobox(f,state='readonly',values=[position_label(self.rows,b,row if editing else None) for a,b in choices])
        choice.pack(fill='x',pady=(4,10));choice.current(0)
        if editing and len(choices)==1:choice.configure(state='disabled')
        layout=tk.StringVar(master=w,value=row.get('layout','split') if editing else 'split')
        ratio=tk.IntVar(master=w,value=row.get('ratio',50) if editing else 50)
        reverse=tk.BooleanVar(master=w,value=row.get('reverse',False) if editing else False)
        title=tk.StringVar(master=w,value=row.get('title','') if editing else '')
        transparency=tk.IntVar(master=w,value=transparency_value(row.get('transparency',0)) if editing else 0)
        ttk.Label(f,text='LAYOUT',style='DialogSection.TLabel').pack(anchor='w')
        examples=ttk.Frame(f);examples.pack(fill='x',pady=(5,4))
        cards={}
        p=self.ui_palette
        descriptions={'split':'Kamera und Text nebeneinander','pip':'Textfenster im Kamerabild','overlay':'Textband im Kamerabild'}
        def draw_example(canvas,key,ratio_value,flip,alpha):
            canvas.delete('all')
            width=max(96,canvas.winfo_width());height=max(55,canvas.winfo_height())
            x,y=4,4;ww,hh=width-8,height-8
            visual,text,_=regions(key,ratio_value,flip,x,y,ww,hh)
            vx,vy,vw,vh=visual;tx,ty,tw,th=text
            canvas.create_rectangle(vx,vy,vx+vw,vy+vh,fill='#30454f',outline='')
            # Schematic camera frame, stage lights and person; no camera is opened.
            cx=vx+vw*.5;cy=vy+vh*.39;radius=max(2,min(vw,vh)*.105)
            for beam in (.2,.8):
                bx=vx+vw*beam
                canvas.create_polygon(bx,vy,bx-vw*.18,vy+vh*.82,bx+vw*.18,vy+vh*.82,fill='#627177',outline='')
            canvas.create_rectangle(vx,vy+vh*.82,vx+vw,vy+vh,fill='#18272e',outline='')
            canvas.create_oval(cx-radius,cy-radius,cx+radius,cy+radius,fill='#dbb89c',outline='')
            canvas.create_polygon(cx-radius*1.6,cy+radius*1.1,cx+radius*1.6,cy+radius*1.1,cx+radius*2,vy+vh*.82,cx-radius*2,vy+vh*.82,fill='#a8bac2',outline='')
            if key!='split' and alpha>0:
                # The sample is rasterized to demonstrate real alpha blending.
                from PIL import Image,ImageDraw,ImageTk
                im=Image.new('RGB',(width,height),'#30454f');d=ImageDraw.Draw(im)
                for beam in (.2,.8):
                    bx=vx+vw*beam
                    d.polygon([(bx,vy),(bx-vw*.18,vy+vh*.82),(bx+vw*.18,vy+vh*.82)],fill='#627177')
                d.rectangle((vx,vy+vh*.82,vx+vw,vy+vh),fill='#18272e')
                d.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),fill='#dbb89c')
                d.polygon([(cx-radius*1.6,cy+radius*1.1),(cx+radius*1.6,cy+radius*1.1),(cx+radius*2,vy+vh*.82),(cx-radius*2,vy+vh*.82)],fill='#a8bac2')
                im=blend_text_background(im,(tx,ty,tw,th),'#101820' if key=='overlay' else '#122A35',alpha)
                canvas.example_photo=ImageTk.PhotoImage(im,master=canvas)
                canvas.create_image(0,0,anchor='nw',image=canvas.example_photo)
            else:
                canvas.example_photo=None
                canvas.create_rectangle(tx,ty,tx+tw,ty+th,fill='#101820' if key=='overlay' else '#122A35',outline='#76909a' if key=='pip' else '')
            # Text lines stand in for the selected song or verse.
            for fline,length in ((.35,.72),(.50,.83),(.65,.60)):
                canvas.create_line(tx+tw*(1-length)/2,ty+th*fline,tx+tw*(1+length)/2,ty+th*fline,fill='#ffffff',width=max(1,int(th*.035)),capstyle='round')
        def redraw(*args):
            try:r=max(25,min(75,ratio.get()))
            except tk.TclError:r=50
            for key,canvas in cards.items():
                canvas.configure(highlightbackground=p['accent'] if key==layout.get() else p['edge'],highlightcolor=p['accent'])
                draw_example(canvas,key,r if key==layout.get() else 50,reverse.get() if key==layout.get() else False,transparency.get() if key==layout.get() else 0)
        for col,(key,label) in enumerate(LAYOUTS.items()):
            examples.columnconfigure(col,weight=1,uniform='examples')
            card=ttk.Frame(examples,padding=(3,0));card.grid(row=0,column=col,sticky='nsew')
            canvas=tk.Canvas(card,width=152,height=91,bg=p['well'],highlightthickness=2,cursor='hand2');canvas.pack(fill='x')
            cards[key]=canvas
            canvas.bind('<Configure>',lambda e:redraw())
            canvas.bind('<Button-1>',lambda e,key=key:layout.set(key))
            ttk.Radiobutton(card,text=label,variable=layout,value=key).pack(anchor='w',pady=(4,0))
            ttk.Label(card,text=descriptions[key],wraplength=145,style='DialogMuted.TLabel').pack(anchor='w')
        for variable in (layout,ratio,reverse,transparency):variable.trace_add('write',redraw)
        redraw()
        ttk.Label(f,text='Größe (Split: Kamera/Bild, sonst Textbereich)',style='DialogMuted.TLabel').pack(anchor='w',pady=(8,0))
        line=ttk.Frame(f);line.pack(fill='x')
        ttk.Spinbox(line,from_=25,to=75,increment=5,textvariable=ratio,width=8).pack(side='left')
        ttk.Label(line,text='%').pack(side='left',padx=4)
        ttk.Checkbutton(f,text='Anordnung spiegeln / Text oben',variable=reverse).pack(anchor='w',pady=6)
        alpha_panel=ttk.Frame(f)
        ttk.Label(alpha_panel,text='TRANSPARENZ DES TEXTHINTERGRUNDS',style='DialogSection.TLabel').pack(anchor='w')
        alpha_line=ttk.Frame(alpha_panel);alpha_line.pack(fill='x')
        ttk.Label(alpha_line,text='0 % · deckend').pack(side='left')
        alpha_label=ttk.Label(alpha_line,text=f'{transparency.get()} %')
        alpha_label.pack(side='right',padx=(8,0))
        def set_alpha(*args):alpha_label.configure(text=f'{transparency.get()} %')
        alpha_slider=tk.Scale(alpha_line,from_=0,to=100,resolution=10,orient='horizontal',variable=transparency,showvalue=False,bg=p['panel'],fg=p['ink'],troughcolor=p['raised'],highlightthickness=0,activebackground=p['accent'],sliderrelief='flat')
        alpha_slider.pack(side='left',fill='x',expand=True,padx=8)
        transparency.trace_add('write',set_alpha)
        ttk.Label(alpha_panel,text='100 % = kein Hintergrund. Die Schrift bleibt deckend.',style='DialogMuted.TLabel').pack(anchor='w')
        title_label=ttk.Label(f,text='Titel (optional)');title_label.pack(anchor='w')
        def show_alpha(*args):
            if layout.get()=='split':alpha_panel.pack_forget()
            elif not alpha_panel.winfo_manager():alpha_panel.pack(fill='x',pady=(2,6),before=title_label)
        layout.trace_add('write',show_alpha);show_alpha()
        ttk.Entry(f,textvariable=title).pack(fill='x',pady=(3,8))
        ttk.Label(f,text='Die beiden Positionen werden unter der Kombination eingebettet. Beim Auflösen bleiben beide erhalten. Beim Ändern der zweiten Position wird die bisherige wieder freigegeben.',wraplength=550,style='DialogMuted.TLabel').pack(anchor='w')
        def save():
            i=choice.current()
            if i<0:return
            a,b=choices[i]
            if not any(r is row for r in self.rows) or (not editing and not any(r is b for r in self.rows)):
                raise ValueError('Der Ablauf wurde inzwischen geändert.')
            value=make_combination(a,b,layout.get(),ratio.get(),reverse.get(),title.get().strip() or None,transparency=transparency.get())
            combination_slides(value,self.resolve_bible,self.section_key,self.format_combo_timer)
            if editing:
                for key in ('outputs','theme','heading'):
                    if key in row:value[key]=copy.deepcopy(row[key])
                    else:value.pop(key,None)
                index=next(i for i,r in enumerate(self.rows) if r is row)
                self.record_undo('Kombination bearbeitet: '+row.get('title',''))
                index=replace_combination_content(self.rows,row,b,value);self.refresh(index)
            else:
                self.record_undo('Ablaufpositionen kombiniert: '+row.get('title',''))
                index=group_positions(self.rows,a,b,value);self.refresh(index)
            w.destroy()
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=6)
        ttk.Button(buttons,text='Speichern' if editing else 'Kombination hinzufügen',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')

    def dissolve_combination(self,row):
        from tkinter import messagebox as mb
        if not mb.askyesno('Kombination auflösen','Nur die Kombination entfernen? Beide enthaltenen Positionen bleiben im Ablauf erhalten.',parent=self.r):return
        if not any(r is row for r in self.rows):return
        self.record_undo('Kombination aufgelöst: '+row.get('title',''));index=release_combination(self.rows,row);self.refresh(index)
