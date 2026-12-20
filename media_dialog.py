"""Media catalog browser with background batch import and category filters."""
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb
import queue
import threading
from PIL import Image,ImageTk,ImageOps
from media_library import CATEGORIES,FILETYPES,LABELS,category,catalog,media_title,media_row,poster,import_batch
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
    footer=ttk.Frame(outer);footer.pack(fill='x',pady=(10,0))
    status=tk.StringVar(master=w,value='Medium anklicken, um es zum Ablauf hinzuzufügen.')
    photos=[];busy=[False]
    def add(path):
        def run():
            app.append(media_row(path));w.destroy()
        app.guarded(run)
    def refresh(*args):
        for child in grid.winfo_children():child.destroy()
        photos.clear()
        files=catalog(app.data_home,filter_name.get(),query.get())
        if not files:ttk.Label(grid,text='Noch keine passenden Medien vorhanden.').grid(row=0,column=0,padx=12,pady=18)
        for i,path in enumerate(files):
            kind=category(path);photo=None
            try:
                image_path=poster(path)
                if image_path:
                    with Image.open(image_path) as source:
                        image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((180,100))
                    photo=ImageTk.PhotoImage(image,master=w);photos.append(photo)
            except Exception:pass
            text=media_title(path)
            label=f'{LABELS[kind]} · {text[:32]}'
            if kind=='PowerPoint':
                from media_library import metadata
                mode=metadata(path).get('presentation',{}).get('kind')
                label+='\n'+('Original · live' if mode=='native_presentation' else 'Folienbilder')
            options={'image':photo,'compound':'top'} if photo is not None else {}
            ttk.Button(grid,text=label,command=lambda p=path:add(p),**options).grid(
                row=i//3,column=i%3,sticky='nsew',padx=5,pady=5,ipady=12 if photo is None else 0)
        for i in range(3):grid.columnconfigure(i,weight=1)
    def start_import(paths):
        if not paths or busy[0]:return
        modes=choose_file_modes(w,paths)
        if modes is None:return
        importer=selected_presentation_importer(modes)
        busy[0]=True;import_button.configure(state='disabled');status.set('Medien werden importiert …')
        results=queue.Queue(maxsize=1)
        def work():
            try:results.put(import_batch(list(paths),app.data_home,app.import_image,importer))
            except Exception as exc:results.put(([],[str(exc)]))
        def poll():
            try:copied,warnings=results.get_nowait()
            except queue.Empty:app.r.after(100,poll);return
            busy[0]=False
            if w.winfo_exists():
                import_button.configure(state='normal');filter_name.set('Alle Medien');query.set('');refresh()
                status.set(f'{len(copied)} Medium/Medien importiert.')
            else:app.status.set(f'{len(copied)} Medium/Medien importiert.')
            if warnings:mb.showwarning('Medienimport','\n'.join(warnings),parent=w if w.winfo_exists() else app.r)
        threading.Thread(target=work,daemon=True,name='worship-media-import').start()
        app.r.after(100,poll)
    def choose():
        start_import(fd.askopenfilenames(parent=w,title='Medien importieren',filetypes=FILETYPES))
    import_button=ttk.Button(footer,text='Medien importieren …',command=choose,style='Accent.TButton');import_button.pack(side='left')
    ttk.Label(footer,textvariable=status,wraplength=460).pack(side='right')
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
