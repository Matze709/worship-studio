"""Media catalog browser with background batch import and category filters."""
from temporary_storage import working_home
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb, font as tkfont
import queue
import threading
from PIL import Image,ImageTk,ImageOps,ImageDraw
from media_library import CATEGORIES,FILETYPES,LABELS,category,catalog,media_title,media_row,poster,import_batch,library_sections,library_state,update_library,RECENT_LIMIT
from presentation_import import choose_file_modes,selected_presentation_importer

MEDIA_TILE_WIDTH=128
MEDIA_THUMB_SIZE=(104,58)


def media_columns(width):
    """Use up to six compact columns, falling back gracefully on small windows."""
    return max(1,min(RECENT_LIMIT,int(width)//MEDIA_TILE_WIDTH))


def compact_media_label(kind,title,measure,width,mode=''):
    """Keep the media type visible and avoid wide cells for long filenames."""
    prefix=('PPT' if kind=='PowerPoint' and mode else LABELS[kind])+(' · '+mode if mode else '')
    full=prefix+' · '+title
    if measure(full)<=width:return full
    shortened=title
    while shortened and measure(shortened+('…' if shortened!=title else ''))>width:
        shortened=shortened[:-1]
    return prefix+'\n'+shortened+('…' if shortened!=title else '')


def media_thumbnail(path,p):
    """Uniform, small, aspect-preserving previews; icon for media without a still."""
    image=Image.new('RGB',MEDIA_THUMB_SIZE,p['well'])
    try:
        still=poster(path)
        if still:
            with Image.open(still) as source:
                thumb=ImageOps.exif_transpose(source).convert('RGBA')
                thumb.thumbnail(MEDIA_THUMB_SIZE)
                image.paste(thumb,((image.width-thumb.width)//2,(image.height-thumb.height)//2),thumb)
            return image
    except Exception:pass
    draw=ImageDraw.Draw(image);ink=p['muted'];x,y=image.width//2,image.height//2
    kind=category(path)
    if kind=='Audio':
        draw.line((x-5,y+7,x-5,y-10,x+10,y-14,x+10,y+3),fill=ink,width=2)
        draw.ellipse((x-13,y+3,x-4,y+11),fill=ink)
        draw.ellipse((x+2,y-1,x+11,y+7),fill=ink)
    elif kind=='Videos':
        draw.rounded_rectangle((x-16,y-11,x+16,y+11),radius=3,outline=ink,width=2)
        draw.polygon(((x-4,y-6),(x+6,y),(x-4,y+6)),fill=ink)
    else:
        draw.rectangle((x-13,y-10,x+13,y+10),outline=ink,width=2)
        draw.line((x-9,y+6,x-3,y,x+1,y+3,x+7,y-4,x+10,y-1),fill=ink,width=2)
    return image


def open_media_library(app):
    previous=getattr(app,'media_library_window',None)
    if previous is not None and previous.winfo_exists():previous.lift();return
    w=app.dialog_window('Medienbibliothek','Lokale Bilder, Videos, Audio, PowerPoint und PDF importieren und zum Ablauf hinzufügen.',(880,660))
    app.media_library_window=w
    outer=ttk.Frame(w,padding=(14,12));outer.pack(fill='both',expand=True)
    top=ttk.Frame(outer);top.pack(fill='x',pady=(0,8))
    filter_name=tk.StringVar(master=w,value='Alle Medien');query=tk.StringVar(master=w)
    ttk.Combobox(top,textvariable=filter_name,values=CATEGORIES,state='readonly',width=18).pack(side='left',padx=(0,8))
    ttk.Entry(top,textvariable=query).pack(side='left',fill='x',expand=True)
    ttk.Label(top,text='Suchen').pack(side='left',padx=(8,0))
    holder=ttk.Frame(outer);holder.pack(fill='both',expand=True)
    canvas=tk.Canvas(holder,bg=app.ui_palette['well'],highlightthickness=0)
    canvas.pack(side='left',fill='both',expand=True)
    scroll=ttk.Scrollbar(holder,command=canvas.yview);scroll.pack(side='right',fill='y')
    canvas.configure(yscrollcommand=scroll.set)
    grid=ttk.Frame(canvas);window=canvas.create_window(0,0,anchor='nw',window=grid)
    grid.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    def wheel(event):
        direction=-1 if getattr(event,'num',0)==4 or getattr(event,'delta',0)>0 else 1
        canvas.yview_scroll(direction,'units')
        return 'break'
    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):w.bind(event,wheel)
    footer=ttk.Frame(outer);footer.pack(fill='x',pady=(10,0))
    status=tk.StringVar(master=w,value='Medium anklicken, um es zum Ablauf hinzuzufügen.')
    photos=[];busy=[False];manager=[None];sections=[]
    p=app.ui_palette
    style=ttk.Style(w)
    tile_font=tkfont.Font(root=w,family='TkDefaultFont',size=10)
    style.configure('MediaTile.TButton',font=tile_font,padding=(3,3))
    style.configure('MediaFavorite.TButton',font=('TkDefaultFont',9),padding=(3,3))
    def reflow(width):
        columns=media_columns(width)
        available=max(74,width//columns-18)
        for section,cards,empty in sections:
            for col in range(RECENT_LIMIT):
                section.columnconfigure(col,weight=1 if col<columns else 0,uniform='media' if col<columns else '')
            if empty is not None:empty.grid_configure(columnspan=columns)
            for i,(card,button,kind,title,mode) in enumerate(cards):
                card.grid_configure(row=i//columns,column=i%columns)
                button.configure(text=compact_media_label(kind,title,tile_font.measure,available,mode))
    def resized(event):
        canvas.itemconfigure(window,width=event.width)
        reflow(event.width)
    canvas.bind('<Configure>',resized)

    def add(path):
        def run():
            app.append(media_row(path))
            try:update_library(working_home(app),[path],'recent')
            except (OSError,ValueError) as exc:app.status.set('Medium hinzugefügt · Verlauf nicht gespeichert: '+str(exc))
            w.destroy()
        app.guarded(run)
    def change_favorites(paths,action):
        try:update_library(working_home(app),paths,action)
        except (OSError,ValueError) as exc:
            mb.showerror('Favoriten',str(exc),parent=manager[0] if manager[0] and manager[0].winfo_exists() else w)
            return
        refresh()
        if manager[0] and manager[0].winfo_exists():manager[0].refresh_favorites()
    def refresh(*args):
        for child in grid.winfo_children():child.destroy()
        photos.clear();sections.clear()
        try:recent,pinned,_,starred=library_sections(working_home(app),filter_name.get(),query.get())
        except (OSError,ValueError) as exc:
            recent,pinned,starred=[],[],set()
            status.set('Medienverlauf/Favoriten konnten nicht geladen werden: '+str(exc))
        for index,(title,files,empty) in enumerate((
                ('Zuletzt verwendet / importiert · max. 6',recent,'Noch keine zuletzt verwendeten oder importierten Medien.'),
                ('★ Favoriten',pinned,'Noch keine Favoriten – über den Stern oder „Favoriten verwalten“ hinzufügen.'))):
            heading=ttk.Label(grid,text=title,font=('TkDefaultFont',12,'bold'),foreground=p['accent'] if index==1 else p['ink'])
            heading.pack(anchor='w',padx=6,pady=(8 if index else 3,3))
            section=ttk.Frame(grid);section.pack(fill='x',pady=(0,5))
            cards=[];empty_label=None
            if not files:
                empty_label=ttk.Label(section,text=empty,style='DialogMuted.TLabel',wraplength=730)
                empty_label.grid(row=0,column=0,sticky='w',padx=6,pady=(0,6))
            for i,path in enumerate(files):
                kind=category(path);title=media_title(path)
                photo=ImageTk.PhotoImage(media_thumbnail(path,p),master=w);photos.append(photo)
                mode=''
                if kind=='PowerPoint':
                    from media_library import metadata
                    mode='Original' if metadata(path).get('presentation',{}).get('kind')=='native_presentation' else 'Bilder'
                favorite=path.name in starred
                card=tk.Frame(section,bg=p['selected'] if favorite else p['well'],highlightthickness=1,
                              highlightbackground=p['accent'] if favorite else p['edge'])
                card.grid(row=i,column=0,sticky='nsew',padx=3,pady=3)
                button=ttk.Button(card,style='MediaTile.TButton',image=photo,compound='top',
                                  command=lambda path=path:add(path))
                button.pack(fill='both',expand=True,padx=2,pady=(2,0))
                cards.append((card,button,kind,title,mode))
                ttk.Button(card,text='★ Entfernen' if favorite else '☆ Merken',style='MediaFavorite.TButton',
                           command=lambda path=path,favorite=favorite:change_favorites([path],'remove' if favorite else 'favorite')).pack(fill='x',padx=2,pady=(1,2))
                # Show the full filename when the compact card truncates it.
                def show_full(event,label=f'{LABELS[kind]} · {title}'):
                    if not busy[0]:status.set(label)
                def clear_full(event,label=f'{LABELS[kind]} · {title}'):
                    if status.get()==label:status.set('Medium anklicken, um es zum Ablauf hinzuzufügen.')
                button.bind('<Enter>',show_full);button.bind('<FocusIn>',show_full)
                button.bind('<Leave>',clear_full);button.bind('<FocusOut>',clear_full)
            sections.append((section,cards,empty_label))
        width=canvas.winfo_width()
        reflow(width if width>1 else 820)
    def manage():
        if manager[0] and manager[0].winfo_exists():manager[0].lift();return
        m=app.dialog_window('Favoriten verwalten','Medien für den regelmäßigen Einsatz ablegen. Entfernen löscht nur die Markierung, nicht die Datei.',(760,560),parent=w)
        manager[0]=m
        frame=ttk.Frame(m,padding=14);frame.pack(fill='both',expand=True)
        lists=ttk.Frame(frame);lists.pack(fill='both',expand=True)
        lists.columnconfigure(0,weight=1,uniform='lists');lists.columnconfigure(1,weight=1,uniform='lists');lists.rowconfigure(0,weight=1)
        def pane(col,title):
            box=ttk.Frame(lists);box.grid(row=0,column=col,sticky='nsew',padx=6)
            ttk.Label(box,text=title,font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=(0,6))
            inner=ttk.Frame(box);inner.pack(fill='both',expand=True)
            listing=tk.Listbox(inner,selectmode='extended',exportselection=False,bg=p['well'],fg=p['ink'],selectbackground=p['accent'],selectforeground=p['white'])
            bar=ttk.Scrollbar(inner,command=listing.yview)
            listing.configure(yscrollcommand=bar.set);bar.pack(side='right',fill='y');listing.pack(side='left',fill='both',expand=True)
            return box,listing
        left,available=pane(0,'Verfügbare Medien');right,favorites=pane(1,'★ Favoriten')
        choices=[[],[]]
        def reload():
            try:marked=set(library_state(working_home(app))['favorites'])
            except (OSError,ValueError) as exc:
                mb.showerror('Favoriten',str(exc),parent=m);return
            paths=catalog(working_home(app))
            choices[:]=[[path for path in paths if path.name not in marked],[path for path in paths if path.name in marked]]
            for listing,items in zip((available,favorites),choices):
                listing.delete(0,'end')
                for path in items:listing.insert('end',f'{LABELS[category(path)]} · {media_title(path)}')
        m.refresh_favorites=reload
        def selected(listing,items,action):
            paths=[items[i] for i in listing.curselection()]
            if paths:change_favorites(paths,action)
        ttk.Button(left,text='Zu Favoriten hinzufügen →',command=lambda:selected(available,choices[0],'favorite')).pack(fill='x',pady=6)
        ttk.Button(right,text='Aus Favoriten entfernen',command=lambda:selected(favorites,choices[1],'remove')).pack(fill='x',pady=6)
        bottom=ttk.Frame(frame);bottom.pack(fill='x',pady=(8,0))
        def import_favorites():
            if busy[0]:return
            paths=fd.askopenfilenames(parent=m,title='Neue Favoriten importieren',filetypes=FILETYPES)
            start_import(paths,favorite=True,parent=m)
        ttk.Button(bottom,text='Neue Dateien als Favoriten importieren …',command=import_favorites,style='Accent.TButton').pack(side='left')
        ttk.Button(bottom,text='Schließen',command=m.destroy).pack(side='right')
        reload()
    def start_import(paths,*,favorite=False,parent=None):
        if not paths or busy[0]:return
        modes=choose_file_modes(parent or w,paths)
        if modes is None:return
        importer=selected_presentation_importer(modes)
        busy[0]=True;import_button.configure(state='disabled');status.set('Medien werden importiert …')
        results=queue.Queue(maxsize=1)
        def work():
            try:results.put(import_batch(list(paths),working_home(app),app.import_image,importer))
            except Exception as exc:results.put(([],[str(exc)]))
        def poll():
            try:copied,warnings=results.get_nowait()
            except queue.Empty:app.r.after(100,poll);return
            busy[0]=False
            if copied:
                # The main library no longer lists unmarked catalog items.
                # Make regular imports immediately accessible in recent media.
                action='favorite' if favorite else 'recent'
                try:update_library(working_home(app),copied,action)
                except (OSError,ValueError) as exc:warnings.append(('Favoriten' if favorite else 'Medienverlauf')+' konnten nicht gespeichert werden: '+str(exc))
            message=f'{len(copied)} Medium/Medien importiert.'
            if not favorite and len(copied)>RECENT_LIMIT:message+=' Ältere Importe über „Favoriten verwalten“ verfügbar.'
            if w.winfo_exists():
                import_button.configure(state='normal');filter_name.set('Alle Medien');query.set('');refresh()
                status.set(message)
            else:app.status.set(message)
            if manager[0] and manager[0].winfo_exists():manager[0].refresh_favorites()
            if warnings:mb.showwarning('Medienimport','\n'.join(warnings),parent=w if w.winfo_exists() else app.r)
        threading.Thread(target=work,daemon=True,name='worship-media-import').start()
        app.r.after(100,poll)
    def choose():
        start_import(fd.askopenfilenames(parent=w,title='Medien importieren',filetypes=FILETYPES))
    import_button=ttk.Button(footer,text='Medien importieren …',command=choose,style='Accent.TButton');import_button.pack(side='left')
    ttk.Button(footer,text='★ Favoriten verwalten',command=manage).pack(side='left',padx=(8,0))
    ttk.Label(footer,textvariable=status,wraplength=300).pack(side='right')
    try:
        from tkinterdnd2 import TkinterDnD,DND_FILES,COPY,REFUSE_DROP
        if not getattr(app.r,'_ws_dnd_loaded',False):TkinterDnD.require(app.r);app.r._ws_dnd_loaded=True
        def drop(event):
            if busy[0]:return REFUSE_DROP
            try:paths=w.tk.splitlist(event.data)
            except tk.TclError:return REFUSE_DROP
            start_import(paths);return COPY
        for widget in (canvas,grid):
            widget.drop_target_register(DND_FILES);widget.dnd_bind('<<Drop>>',drop)
    except (ImportError,RuntimeError,tk.TclError,AttributeError):pass
    filter_name.trace_add('write',refresh);query.trace_add('write',refresh);refresh()
