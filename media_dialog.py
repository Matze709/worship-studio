"""Media catalog browser with background batch import and category filters."""
from temporary_storage import working_home
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb
import queue
import threading
from PIL import Image,ImageTk,ImageOps
from media_library import CATEGORIES,FILETYPES,LABELS,category,catalog,media_title,media_row,poster,import_batch,library_sections,library_state,update_library,RECENT_LIMIT
from presentation_import import choose_file_modes,selected_presentation_importer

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
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
    grid.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    def wheel(event):
        direction=-1 if getattr(event,'num',0)==4 or getattr(event,'delta',0)>0 else 1
        canvas.yview_scroll(direction,'units')
        return 'break'
    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):w.bind(event,wheel)
    footer=ttk.Frame(outer);footer.pack(fill='x',pady=(10,0))
    status=tk.StringVar(master=w,value='Medium anklicken, um es zum Ablauf hinzuzufügen.')
    photos=[];busy=[False];manager=[None]
    p=app.ui_palette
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
        photos.clear()
        try:recent,pinned,_,starred=library_sections(working_home(app),filter_name.get(),query.get())
        except (OSError,ValueError) as exc:
            recent,pinned,starred=[],[],set()
            status.set('Medienverlauf/Favoriten konnten nicht geladen werden: '+str(exc))
        for index,(title,files,empty) in enumerate((
                ('Zuletzt verwendet / importiert · max. 6',recent,'Noch keine zuletzt verwendeten oder importierten Medien.'),
                ('★ Favoriten',pinned,'Noch keine Favoriten – über den Stern oder „Favoriten verwalten“ hinzufügen.'))):
            heading=ttk.Label(grid,text=title,font=('TkDefaultFont',12,'bold'),foreground=p['accent'] if index==1 else p['ink'])
            heading.pack(anchor='w',padx=6,pady=(12 if index else 3,5))
            section=ttk.Frame(grid);section.pack(fill='x',pady=(0,8))
            for col in range(3):section.columnconfigure(col,weight=1,uniform='media')
            if not files:ttk.Label(section,text=empty,style='DialogMuted.TLabel',wraplength=730).grid(row=0,column=0,columnspan=3,sticky='w',padx=6,pady=(0,8))
            for i,path in enumerate(files):
                kind=category(path);photo=None
                try:
                    image_path=poster(path)
                    if image_path:
                        with Image.open(image_path) as source:
                            image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((180,100))
                        photo=ImageTk.PhotoImage(image,master=w);photos.append(photo)
                except Exception:pass
                label=f'{LABELS[kind]} · {media_title(path)[:32]}'
                if kind=='PowerPoint':
                    from media_library import metadata
                    mode=metadata(path).get('presentation',{}).get('kind')
                    label+='\n'+('Original · live' if mode=='native_presentation' else 'Folienbilder')
                favorite=path.name in starred
                card=tk.Frame(section,bg=p['selected'] if favorite else p['well'],highlightthickness=1,
                              highlightbackground=p['accent'] if favorite else p['edge'])
                card.grid(row=i//3,column=i%3,sticky='nsew',padx=5,pady=5)
                options={'image':photo,'compound':'top'} if photo is not None else {}
                ttk.Button(card,text=label,command=lambda path=path:add(path),**options).pack(
                    fill='both',expand=True,padx=3,pady=(3,0),ipady=12 if photo is None else 0)
                ttk.Button(card,text='★ Favorit entfernen' if favorite else '☆ Als Favorit speichern',
                           command=lambda path=path,favorite=favorite:change_favorites([path],'remove' if favorite else 'favorite')).pack(fill='x',padx=3,pady=(2,3))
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
