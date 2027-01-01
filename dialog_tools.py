"""Shared dialog chrome and a local Bible passage browser."""
import tkinter as tk
from tkinter import ttk, messagebox as mb, font as tkfont

def passage_reference(book,chapter,verses,version):
    numbers=sorted(set(int(n) for n in verses))
    if not numbers:raise ValueError('Bitte mindestens einen Vers auswählen.')
    if numbers!=list(range(numbers[0],numbers[-1]+1)):
        raise ValueError('Der gewählte Versbereich enthält fehlende Verse.')
    if not version or '(' in version or ')' in version or ';' in version:
        raise ValueError('Ungültige Übersetzungsbezeichnung.')
    end=f'-{numbers[-1]}' if len(numbers)>1 else ''
    return f'{book} {chapter},{numbers[0]}{end} ({version})'

class DialogTools:
    def dialog_window(self,title,description='',size=None,parent=None):
        p=self.ui_palette
        owner=parent or self.r
        w=tk.Toplevel(owner);w.title(title);w.configure(bg=p['panel']);w.transient(owner)
        header=tk.Frame(w,bg=p['bg'],padx=20,pady=14);header.pack(fill='x')
        brand=tk.Label(header,text='WORSHIP STUDIO',bg=p['bg'],fg=p['accent'],font=('TkDefaultFont',9,'bold'));brand.pack(anchor='w')
        heading=tk.Label(header,text=title,bg=p['bg'],fg=p['ink'],font=('TkDefaultFont',19,'bold'));heading.pack(anchor='w',pady=(4,0))
        subtitle=None
        if description:
            subtitle=tk.Label(header,text=description,bg=p['bg'],fg=p['muted'],wraplength=650,justify='left');subtitle.pack(anchor='w',pady=(5,0))
        divider=tk.Frame(w,bg=p['edge'],height=1);divider.pack(fill='x')
        def refresh_header():
            colors=self.ui_palette
            w.configure(bg=colors['panel']);header.configure(bg=colors['bg'])
            brand.configure(bg=colors['bg'],fg=colors['accent'])
            heading.configure(bg=colors['bg'],fg=colors['ink'])
            if subtitle is not None:subtitle.configure(bg=colors['bg'],fg=colors['muted'])
            divider.configure(bg=colors['edge'])
        w._refresh_dialog_palette=refresh_header
        if size:
            width,height=size;sw=w.winfo_screenwidth();sh=w.winfo_screenheight()
            width=min(width,max(420,sw-70));height=min(height,max(360,sh-100))
            w.geometry(f'{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2)}')
        w.bind('<Escape>',lambda e:w.destroy())
        return w

    def dialog_input(self,title,description,initial='',validate=None,parent=None):
        w=self.dialog_window(title,description,parent=parent)
        body=ttk.Frame(w,padding=20);body.pack(fill='both',expand=True)
        value=tk.StringVar(master=w,value=initial);result=[None]
        entry=ttk.Entry(body,textvariable=value,width=45);entry.pack(fill='x',ipady=4)
        error=tk.StringVar(master=w)
        ttk.Label(body,textvariable=error,foreground=self.ui_palette['red'],wraplength=360).pack(anchor='w',pady=6)
        buttons=ttk.Frame(body);buttons.pack(fill='x',pady=(8,0))
        def save(e=None):
            try:
                raw=value.get().strip()
                if not raw:raise ValueError('Bitte einen Wert eingeben.')
                result[0]=validate(raw) if validate else raw
            except (ValueError,TypeError) as exc:error.set(str(exc));return
            w.destroy()
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Übernehmen',command=save,style='Accent.TButton').pack(side='right')
        w.bind('<Return>',save);w.update_idletasks();w.wait_visibility() if not w.winfo_viewable() else None
        w.grab_set();entry.focus_set();w.wait_window()
        return result[0]

    def bible_browser(self,books,row=None,parent=None):
        p=self.ui_palette
        embedded=parent is not None
        w=parent if embedded else self.dialog_window('Bibelstelle bearbeiten' if row else 'Bibelstelle auswählen','Buch und Kapitel wählen, anschließend die gewünschten Verse mit der Maus markieren.',(990,720))
        if not embedded:w.minsize(680,480)
        initial=self.bible_editor_initial(row['reference']) if row else None
        top=ttk.Frame(w,padding=(0,3,0,3) if embedded else (18,12,18,8));top.pack(fill='x')
        versions=[r[0] for r in self.db.execute('SELECT DISTINCT version FROM verses ORDER BY version')]
        version=tk.StringVar(master=w,value=self.version.get() if self.version.get() in versions else (versions[0] if versions else ''))
        if initial:version.set(initial[4])
        chapter=tk.StringVar(master=w);search=tk.StringVar(master=w)
        # Preserve the compact original row; the selector grows only as
        # much as the chosen name needs, within a modest width range.
        top.columnconfigure(1,weight=1)
        ttk.Label(top,text='Übersetzung').grid(row=0,column=0,sticky='w',padx=(0,8))
        if not embedded:
            ttk.Button(top,text='Bibelmodule verwalten',command=lambda:(w.destroy(),self.modules())).grid(row=0,column=2,sticky='e',padx=(8,0))
        trans=ttk.Combobox(top,textvariable=version,values=versions,state='readonly',width=28)
        trans.grid(row=0,column=1,sticky='w')
        # Very long imported names can still exceed a small window. Show the
        # full name on wrapped lines only when the picker cannot fit it.
        full_name=ttk.Label(top,textvariable=version,style='DialogMuted.TLabel',justify='left')
        full_name.grid(row=1,column=1,sticky='w',pady=(3,0))
        full_name.grid_remove()
        def fit_translation_name(*args):
            font=tkfont.Font(root=w,font=trans.cget('font') or ttk.Style(w).lookup('TCombobox','font') or 'TkDefaultFont')
            char_width=max(1,font.measure('0'))
            text_width=font.measure(version.get())
            desired=max(28,min(42,(text_width+char_width-1)//char_width+2))
            if int(trans.cget('width'))!=desired:trans.configure(width=desired)
            width=trans.winfo_width()
            if width<=1:return
            if text_width+32>width:
                full_name.configure(wraplength=max(1,width-8));full_name.grid()
            else:full_name.grid_remove()
        trans.bind('<Configure>',fit_translation_name,add='+')
        version.trace_add('write',fit_translation_name)
        fit_translation_name()
        body=ttk.Frame(w,padding=0 if embedded else (18,0,18,0));body.pack(fill='both',expand=True)
        # Keep the navigation column compact and let the passage take all
        # remaining space. Both lists grow vertically, not at each other's expense.
        body.columnconfigure(0,weight=0,minsize=150 if embedded else 190)
        body.columnconfigure(1,weight=1,minsize=120 if embedded else 300)
        body.rowconfigure(0,weight=1)
        left=ttk.Frame(body,padding=(0,0,12,0));left.grid(row=0,column=0,sticky='nsew')
        left.columnconfigure(0,weight=1);left.rowconfigure(5,weight=1)
        ttk.Label(left,text='KAPITEL',style='DialogSection.TLabel').grid(row=0,column=0,sticky='w',pady=(2,3) if embedded else (4,6))
        chapters=ttk.Combobox(left,textvariable=chapter,state='readonly',width=7)
        chapters.grid(row=1,column=0,sticky='w')
        ttk.Label(left,text='BÜCHER',style='DialogSection.TLabel').grid(row=2,column=0,sticky='w',pady=(5,2) if embedded else (12,4))
        ttk.Label(left,text='Nach Buchnamen suchen',style='DialogMuted.TLabel').grid(row=3,column=0,sticky='w',pady=(0,4))
        ttk.Entry(left,textvariable=search,width=15 if embedded else 20).grid(row=4,column=0,sticky='ew',ipady=2,pady=(0,6))
        bookframe=ttk.Frame(left);bookframe.grid(row=5,column=0,sticky='nsew')
        booklist=tk.Listbox(bookframe,exportselection=False,activestyle='none',selectmode='browse',width=16 if embedded else 21,height=2 if embedded else 12)
        bs=ttk.Scrollbar(bookframe,command=booklist.yview);bs.pack(side='right',fill='y')
        booklist.pack(side='left',fill='both',expand=True);booklist.configure(yscrollcommand=bs.set)
        right=ttk.Frame(body);right.grid(row=0,column=1,sticky='nsew')
        booktitle=tk.StringVar(master=w,value='Buch auswählen')
        ttk.Label(right,textvariable=booktitle,font=('TkDefaultFont',11 if embedded else 15,'bold')).pack(anchor='w',pady=(4,6))
        versesframe=ttk.Frame(right);versesframe.pack(fill='both',expand=True)
        view=tk.Text(versesframe,wrap='word',cursor='arrow',takefocus=True,padx=12,pady=8,spacing1=1,spacing2=0,spacing3=4,width=1,height=4 if embedded else 16,font=('TkDefaultFont',11 if embedded else 12),undo=False)
        sb=ttk.Scrollbar(versesframe,command=view.yview);sb.pack(side='right',fill='y');view.pack(side='left',fill='both',expand=True)
        view.configure(yscrollcommand=sb.set,state='disabled')
        view.tag_configure('number',foreground=p['accent'],font=('TkDefaultFont',11,'bold'))
        view.tag_configure('chosen',background=p['selected'],foreground=p['ink'])
        selected=tk.StringVar(master=w,value='Noch keine Verse ausgewählt')
        error=tk.StringVar(master=w)
        foot=ttk.Frame(w,padding=(0,4,0,2) if embedded else (18,10,18,16));foot.pack(fill='x',side='bottom',before=body)
        summary=ttk.Label(foot,textvariable=selected,font=('TkDefaultFont',10 if embedded else 12,'bold'),justify='left',wraplength=450 if embedded else 650)
        summary.pack(anchor='w',fill='x',pady=(0,4),expand=False)
        error_label=ttk.Label(foot,textvariable=error,foreground=p['red'],justify='left',wraplength=450 if embedded else 650)
        def fit_summary(event):
            wrap=max(1,event.width-4)
            for label in (summary,error_label):
                if int(label.cget('wraplength'))!=wrap:label.configure(wraplength=wrap)
        foot.bind('<Configure>',fit_summary,add='+')
        def show_error(*args):
            if error.get():error_label.pack(anchor='w',fill='x',before=actions,pady=(0,4))
            else:error_label.pack_forget()
        error.trace_add('write',show_error)
        if not embedded:ttk.Label(foot,text='Klicken und ziehen · Umschalt + Pfeiltasten erweitert die Auswahl',style='DialogMuted.TLabel').pack(anchor='w',pady=(3,8))
        actions=ttk.Frame(foot);actions.pack(fill='x')
        ttk.Button(actions,text='Zurücksetzen' if embedded else 'Abbrechen',command=lambda:self.update_bible_editor(row,force=True) if embedded else w.destroy()).pack(side='right',padx=(4,0))
        add=ttk.Button(actions,text='Übernehmen' if row else 'Zum Ablauf hinzufügen',style='Accent.TButton',state='disabled');add.pack(side='right')
        ttk.Button(actions,text='Ganzes Kapitel markieren',command=lambda:select_range(0,len(rows)-1)).pack(side='left')
        if not embedded:ttk.Button(actions,text='Direkteingabe',command=lambda:manual()).pack(side='left',padx=6)
        visible=[];available=set();rows=[];spans=[];state={'book':None,'anchor':None,'end':None,'ref':None,'drag':False}
        def refresh_books(*args):
            available.clear()
            available.update(r[0] for r in self.db.execute('SELECT DISTINCT book FROM verses WHERE version=?',(version.get(),)))
            visible[:]=[i for i,name in enumerate(books,1) if search.get().strip().casefold() in name.casefold()]
            booklist.delete(0,'end')
            for pos,i in enumerate(visible):
                booklist.insert('end',books[i-1])
                if i not in available:booklist.itemconfigure(pos,fg=p['muted'])
            if state['book'] in visible:
                pos=visible.index(state['book']);booklist.selection_set(pos);booklist.see(pos)
        def select_range(a,b):
            state['ref']=None;error.set('');view.tag_remove('chosen','1.0','end')
            if not rows or min(a,b)<0 or max(a,b)>=len(rows):
                state['anchor']=state['end']=None;selected.set('Noch keine Verse ausgewählt');add.state(['disabled']);return
            state['anchor']=a;state['end']=b
            lo,hi=sorted((a,b));view.tag_add('chosen',spans[lo][0],spans[hi][1])
            try:
                ref=passage_reference(books[state['book']-1],chapter.get(),[n for n,_ in rows[lo:hi+1]],version.get())
                count=hi-lo+1
                state['ref']=ref;selected.set(ref+f'  ·  {count} '+('Vers' if count==1 else 'Verse'));add.state(['!disabled'])
            except ValueError as exc:
                selected.set('Versbereich nicht verfügbar');error.set(str(exc));add.state(['disabled'])
        def show_chapter(e=None):
            rows.clear();spans.clear()
            name=books[state['book']-1] if state['book'] is not None else 'Buch auswählen'
            booktitle.set(name+(' '+chapter.get() if chapter.get() else ''))
            view.configure(state='normal');view.delete('1.0','end')
            if state['book'] is not None and chapter.get():
                rows.extend(self.db.execute('SELECT verse,text FROM verses WHERE version=? AND book=? AND chapter=? ORDER BY verse',(version.get(),state['book'],int(chapter.get()))))
            for n,txt in rows:
                start=view.index('end-1c')
                view.insert('end',f'{n:>3}   ','number')
                view.insert('end',txt.strip()+'\n')
                spans.append((start,view.index('end-1c')))
            if not rows:view.insert('end','Keine Verse verfügbar. Bitte eine vorhandene Übersetzung und ein Buch auswählen.')
            view.configure(state='disabled');view.yview_moveto(0);state['drag']=False
            select_range(-1,-1)
        def load_book(e=None):
            sel=booklist.curselection()
            if not sel:return
            state['book']=visible[sel[0]];booktitle.set(books[state['book']-1])
            values=[r[0] for r in self.db.execute('SELECT DISTINCT chapter FROM verses WHERE version=? AND book=? ORDER BY chapter',(version.get(),state['book']))]
            chapters.configure(values=values);chapter.set(str(values[0]) if values else '');show_chapter()
        def translation_changed(e=None):
            old_chapter=chapter.get()
            bounds=None
            if state['anchor'] is not None and state['end'] is not None and rows:
                a,b=sorted((state['anchor'],state['end']))
                bounds=(rows[a][0],rows[b][0])
            refresh_books();load_book()
            if not booklist.curselection():
                chapters.configure(values=[]);chapter.set('');show_chapter()
            elif old_chapter and old_chapter in [str(v) for v in chapters.cget('values')]:
                chapter.set(old_chapter);show_chapter()
                if bounds:
                    a,b=bounds
                    indices=[i for i,(n,_) in enumerate(rows) if a<=n<=b]
                    if [rows[i][0] for i in indices]==list(range(a,b+1)):
                        select_range(indices[0],indices[-1]);view.see(spans[indices[0]][0])
                    else:error.set('Versbereich in dieser Übersetzung nicht vollständig verfügbar.')
        def at(e):
            if not spans:return None
            idx=view.index(f'@{e.x},{e.y}')
            for i,(start,end) in enumerate(spans):
                if view.compare(start,'<=',idx) and view.compare(idx,'<',end):return i
            return len(spans)-1
        def press(e):
            i=at(e)
            if i is not None:
                view.focus_set();state['drag']=True;select_range(i,i)
            return 'break'
        def drag(e):
            if state['drag'] and state['anchor'] is not None:
                if e.y<0:view.yview_scroll(-2,'units')
                elif e.y>view.winfo_height():view.yview_scroll(2,'units')
                i=at(e)
                if i is not None:select_range(state['anchor'],i)
            return 'break'
        def release(e):
            drag(e);state['drag']=False;return 'break'
        def step(delta,extend=False):
            if rows:
                old=state['end'] if state['end'] is not None else (0 if delta>0 else len(rows)-1)
                new=max(0,min(len(rows)-1,old+delta)) if state['end'] is not None else old
                select_range(state['anchor'] if extend and state['anchor'] is not None else new,new);view.see(spans[new][0])
            return 'break'
        def save():
            ref=state['ref']
            if not ref:return
            self.guarded(lambda:commit(ref))
        def manual():
            def validate(raw):
                # Preserve manual entry of references and explicit translation.
                ref=raw if '(' in raw or not version.get() else raw+' ('+version.get()+')'
                self.resolve_bible(ref)
                return ref
            ref=self.dialog_input('Bibelstelle eingeben','Zum Beispiel Johannes 3,16-18 oder Psalm 23.',validate=validate,parent=w)
            if ref:self.guarded(lambda:commit(ref))
        def commit(ref):
            self.resolve_bible(ref)
            if row:self.replace_bible_passage(row,ref)
            else:self.append({'title':ref,'kind':'bible_reference','reference':ref})
            if not embedded:w.destroy()
        add.configure(command=save)
        booklist.bind('<<ListboxSelect>>',load_book);chapters.bind('<<ComboboxSelected>>',show_chapter);trans.bind('<<ComboboxSelected>>',translation_changed)
        search.trace_add('write',refresh_books)
        view.bind('<Button-1>',press);view.bind('<B1-Motion>',drag);view.bind('<ButtonRelease-1>',release)
        view.bind('<Up>',lambda e:step(-1));view.bind('<Down>',lambda e:step(1))
        view.bind('<Shift-Up>',lambda e:step(-1,True));view.bind('<Shift-Down>',lambda e:step(1,True))
        refresh_books()
        if initial:
            book,chap,first,last,_=initial
            state['book']=book;refresh_books();load_book()
            chapter.set(str(chap));show_chapter()
            indices=[i for i,(n,_) in enumerate(rows) if first<=n<=last]
            if indices and (last==999 or [rows[i][0] for i in indices]==list(range(first,last+1))):
                select_range(indices[0],indices[-1]);view.see(spans[indices[0]][0])
            else:error.set('Bisheriger Versbereich in dieser Übersetzung nicht verfügbar.')
        elif available:
            state['book']=next((i for i in visible if i in available),None);refresh_books();load_book()
        else:
            show_chapter();error.set('Noch keine Bibelübersetzung importiert. Öffne die Bibelmodule.')
