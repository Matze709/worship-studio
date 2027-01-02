"""Editors for reusable announcement templates."""
import copy
import tkinter as tk
from auto_scrollbar import auto_hide_scrollbar
from font_size_controls import font_size_dropdown
from tkinter import ttk, filedialog as fd, colorchooser, messagebox as mb
from slide_layout import slide_rect
from weekly_template import DAYS, UPCOMING, RHYTHMS, weekly_entry, weekly_sort, sample_weekly_entries, WEEKLY_FONT_SIZES
from template_tools import (TEMPLATE_NAMES, MONTHS, COLORS, default_template, validate_template,
                            template_row, template_pages, template_entry, draw_template, image_data)

class TemplateDialogs:
    def add_template(self,kind):
        self.template_dialog(kind=kind)

    def manage_templates(self,parent=None):
        w=self.dialog_window('Vorlagen verwalten','Gestaltung und wiederverwendbare Inhalte je Vorlagentyp speichern.',(660,350),parent=parent)
        body=ttk.Frame(w,padding=16);body.pack(fill='both',expand=True)
        footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(12,0))
        ttk.Button(footer,text='Schließen',command=w.destroy).pack(side='right')
        tiles=ttk.Frame(body);tiles.pack(fill='x',anchor='n')
        p=self.ui_palette;redraws=[];active=[None]
        def refresh_all():
            if w.winfo_exists():
                for redraw in redraws:redraw()
        def open_editor(kind):
            if active[0] is not None and active[0].winfo_exists():
                active[0].lift();return
            editor=self.template_dialog(kind=kind,manage=True,parent=w)
            if editor is None:return
            active[0]=editor
            def closed(event):
                if event.widget is editor:
                    active[0]=None
                    if w.winfo_exists():w.after_idle(refresh_all)
            editor.bind('<Destroy>',closed,add='+')
        def make_tile(kind,name,col):
            tiles.columnconfigure(col,weight=1,uniform='templates')
            card=tk.Frame(tiles,bg=p['well'],highlightthickness=1,highlightbackground=p['edge'],padx=5,pady=5)
            card.grid(row=0,column=col,sticky='nsew',padx=5,pady=5)
            preview=tk.Canvas(card,width=172,height=100,bg='#07070b',highlightthickness=0,takefocus=True,cursor='hand2')
            preview.pack(fill='x')
            header=tk.Label(card,text=name,bg=p['well'],fg=p['ink'],font=('TkDefaultFont',11,'bold'),cursor='hand2')
            header.pack(fill='x',pady=(8,3))
            edit=ttk.Button(preview,text='Bearbeiten',style='Accent.TButton',command=lambda:open_editor(kind))
            def redraw(event=None):
                preview.delete('all');preview.refs=[]
                width,height=preview.winfo_width(),preview.winfo_height()
                if width<2 or height<2:return
                try:
                    saved=self.cfg.get('templates',{}).get(kind)
                    data=validate_template(saved) if saved is not None else default_template(kind)
                    page=template_pages({'template':data})[0]
                    preview.refs=draw_template(preview,page,slide_rect(0,0,width,height))
                except Exception:
                    preview.create_text(width/2,height/2,text='Vorschau nicht verfügbar',fill='white',width=max(30,width-10))
            redraws.append(redraw)
            preview.bind('<Configure>',redraw)
            def reveal(event=None):
                card.configure(highlightbackground=p['accent'])
                edit.place(relx=.5,rely=.5,anchor='center')
                edit.lift()
            def hide_if_outside():
                if not card.winfo_exists():return
                x,y=card.winfo_pointerxy()
                left,top=card.winfo_rootx(),card.winfo_rooty()
                if left<=x<left+card.winfo_width() and top<=y<top+card.winfo_height():return
                focus=card.focus_get()
                if focus in (preview,edit):return
                edit.place_forget();card.configure(highlightbackground=p['edge'])
            def check_leave(event=None):card.after_idle(hide_if_outside)
            for widget in (card,preview,header,edit):
                widget.bind('<Enter>',reveal,add='+')
                widget.bind('<Leave>',check_leave,add='+')
            for widget in (preview,edit):
                widget.bind('<FocusIn>',reveal,add='+')
                widget.bind('<FocusOut>',check_leave,add='+')
            for widget in (card,preview,header):
                widget.bind('<Button-1>',lambda e:open_editor(kind))
            for key in ('<Return>','<space>'):
                preview.bind(key,lambda e:(open_editor(kind),'break')[1])
        for col,(kind,name) in enumerate(TEMPLATE_NAMES.items()):make_tile(kind,name,col)

    def template_dialog(self,row=None,kind=None,manage=False,parent=None):
        if row is not None:kind=row.get('template',{}).get('type')
        try:
            if row is not None:initial=validate_template(row['template'])
            elif manage and kind in self.cfg.get('templates',{}):initial=validate_template(self.cfg['templates'][kind])
            else:initial=default_template(kind,saved=self.cfg.get('templates',{}).get(kind))
        except Exception as exc:mb.showerror('Vorlage',str(exc),parent=self.r);return
        w=self.dialog_window(TEMPLATE_NAMES[kind]+' – '+('Standardvorlage' if manage else 'Vorlage bearbeiten'),
                             'Gestaltung und wiederverwendbare Inhalte für zukünftige Abläufe festlegen.' if manage else 'Einträge bearbeiten und Folienvorschau prüfen.',(1060,730),parent=parent)
        body=ttk.Frame(w,padding=12);body.pack(fill='both',expand=True)
        footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(8,0))
        panes=ttk.Panedwindow(body,orient='horizontal');panes.pack(fill='both',expand=True)
        left=ttk.Notebook(panes,style='Workspace.TNotebook') if manage else ttk.Frame(panes,padding=9)
        right=ttk.Frame(panes,padding=(10,0,0,0))
        panes.add(left,weight=3);panes.add(right,weight=2)
        if manage:
            content=ttk.Frame(left,padding=9);style=ttk.Frame(left,padding=9)
            left.add(content,text='Inhalte');left.add(style,text='Gestaltung')
        else:content=left
        keys=('heading','subtitle','intro','month','week','verse','reference')+ (('year','upcoming_heading') if kind=='weekly' else ())
        vars={key:tk.StringVar(master=w,value=initial.get(key,'')) for key in keys}
        filter_rhythm=tk.BooleanVar(master=w,value=initial.get('filter_rhythm',False))
        font_vars={k:tk.StringVar(master=w,value=initial['font_sizes'][k]) for k in WEEKLY_FONT_SIZES} if kind=='weekly' else {}
        single=tk.BooleanVar(master=w,value=initial['single']);entries=copy.deepcopy(initial['entries'])
        colors=dict(initial['colors']);images={k:initial[k] for k in ('logo','illustration')}
        error=tk.StringVar(master=w);page_label=tk.StringVar(master=w);page_index=0
        resetting=False;factory_reset=None;swatches={};reset_generation=0
        ttk.Label(right,text='FOLIENVORSCHAU',style='DialogSection.TLabel').pack(anchor='w',pady=(4,6))
        preview=tk.Canvas(right,bg='#07070b',width=360,height=204,highlightthickness=0);preview.pack(fill='both',expand=True)
        nav=ttk.Frame(right);nav.pack(fill='x',pady=6)
        ttk.Label(nav,textvariable=page_label).pack(side='left',expand=True)
        ttk.Label(right,textvariable=error,foreground=self.ui_palette['red'],wraplength=310).pack(fill='x')
        def draft():
            data=dict(initial,**{k:v.get() for k,v in vars.items()})
            data.update(entries=copy.deepcopy(entries),single=single.get(),colors=dict(colors),**images)
            if kind=='weekly':
                data['filter_rhythm']=filter_rhythm.get()
                data['font_sizes']={k:v.get() for k,v in font_vars.items()}
            return validate_template(data)
        def redraw(*args):
            nonlocal page_index
            if resetting:return
            preview.delete('all');preview.refs=[]
            try:
                pages=template_pages({'template':draft()})
                page_index=max(0,min(page_index,len(pages)-1))
                page_label.set(f'Folie {page_index+1} von {len(pages)}')
                preview.refs=draw_template(preview,pages[page_index],slide_rect(0,0,preview.winfo_width(),preview.winfo_height()))
                error.set('')
            except Exception as exc:error.set(str(exc));page_label.set('–')
        def step(delta):
            nonlocal page_index
            page_index+=delta;redraw()
        ttk.Button(nav,text='‹',width=4,command=lambda:step(-1)).pack(side='left',padx=3)
        ttk.Button(nav,text='›',width=4,command=lambda:step(1)).pack(side='left')
        def field(parent,label,key,values=None,width=18):
            line=ttk.Frame(parent);line.pack(fill='x',pady=2)
            ttk.Label(line,text=label,width=13).pack(side='left')
            item=ttk.Combobox(line,textvariable=vars[key],values=values,state='readonly',width=width) if values else ttk.Entry(line,textvariable=vars[key],width=width)
            item.pack(side='left',fill='x',expand=True)
        field(content,'Überschrift','heading')
        if kind=='birthday':
            field(content,'Monat','month',MONTHS);field(content,'Kalenderwoche','week',list(range(1,54)))
            field(content,'Zusatztext','intro')
        elif kind=='weekly':
            field(content,'Jahr','year');field(content,'Kalenderwoche','week',list(range(1,54)))
            field(content,'Weitere Termine','upcoming_heading')
            ttk.Checkbutton(content,text='Nur zur Kalenderwoche passende Rhythmen anzeigen',variable=filter_rhythm).pack(anchor='w',pady=4)
        else:
            field(content,'Untertitel','subtitle')
            ttk.Checkbutton(content,text='Jedes Anliegen auf einer eigenen Folie',variable=single).pack(anchor='w',pady=5)
        if kind!='weekly':
            # Bible verse/reference are content and remain editable in an individual plan.
            field(content,'Bibelvers','verse',width=28);field(content,'Bibelstelle','reference')
        ttk.Label(content,text='EINTRÄGE',style='DialogSection.TLabel').pack(anchor='w',pady=(8,4))
        table_frame=ttk.Frame(content);table_frame.pack(fill='both',expand=True)
        columns=('date','text') if kind=='birthday' else ('day','time','text') if kind=='weekly' else ('text',)
        table=ttk.Treeview(table_frame,columns=columns,show='headings',selectmode='browse',height=5)
        if kind=='birthday':
            table.heading('date',text='Datum');table.column('date',width=83,minwidth=60,stretch=False)
        if kind=='weekly':
            table.heading('day',text='Tag / Datum');table.column('day',width=105,minwidth=70,stretch=False)
            table.heading('time',text='Uhrzeit');table.column('time',width=65,minwidth=55,stretch=False)
        table.heading('text',text='Name' if kind=='birthday' else 'Termin' if kind=='weekly' else 'Gebetsanliegen');table.column('text',width=210,minwidth=90)
        scrollbar=ttk.Scrollbar(table_frame,command=table.yview)
        table.pack(side='left',fill='both',expand=True);auto_hide_scrollbar(table,scrollbar)
        def refresh(selected=None):
            if kind=='birthday':
                entries.sort(key=lambda e:(int(e['date'][3:5]),int(e['date'][:2]),e['text'].casefold()))
            elif kind=='weekly':entries.sort(key=weekly_sort)
            table.delete(*table.get_children())
            for i,item in enumerate(entries):
                vals=tuple(item[k] for k in columns)
                if kind=='weekly':
                    vals=(item['date'] or item['day'],item['time'],item['text']+(' · '+RHYTHMS[item['rhythm']] if item['rhythm']!='all' else ''))
                table.insert('','end',iid=str(i),values=vals)
                if item is selected:table.selection_set(str(i));table.see(str(i))
            redraw()
        def choose():
            selection=table.selection();return int(selection[0]) if selection else None
        def entry_dialog(edit=False):
            index=choose() if edit else None
            if edit and index is None:return
            old=entries[index] if index is not None else {}
            child=self.dialog_window('Eintrag bearbeiten' if edit else 'Eintrag hinzufügen',size=(500,465) if kind=='weekly' else (470,270),parent=w)
            panel=ttk.Frame(child,padding=14);panel.pack(fill='both',expand=True)
            date=tk.StringVar(master=child,value=old.get('date',''));value=tk.StringVar(master=child,value=old.get('text',''))
            if kind=='birthday':
                ttk.Label(panel,text='Geburtsdatum (TT.MM.)').pack(anchor='w')
                ttk.Entry(panel,textvariable=date).pack(fill='x',pady=(2,6))
            elif kind=='weekly':
                day=tk.StringVar(master=child,value=old.get('day',DAYS[0]))
                time=tk.StringVar(master=child,value=old.get('time',''))
                rhythm=tk.StringVar(master=child,value=RHYTHMS[old.get('rhythm','all')])
                ttk.Label(panel,text='Tag / Bereich').pack(anchor='w')
                day_box=ttk.Combobox(panel,textvariable=day,values=(*DAYS,UPCOMING),state='readonly');day_box.pack(fill='x',pady=(2,5))
                ttk.Label(panel,text='Uhrzeit (HH:MM, optional)').pack(anchor='w')
                ttk.Entry(panel,textvariable=time).pack(fill='x',pady=(2,5))
                ttk.Label(panel,text='Datum bei bevorstehenden Terminen (TT.MM.JJJJ)').pack(anchor='w')
                date_field=ttk.Entry(panel,textvariable=date);date_field.pack(fill='x',pady=(2,5))
                ttk.Label(panel,text='Rhythmus').pack(anchor='w')
                rhythm_field=ttk.Combobox(panel,textvariable=rhythm,values=list(RHYTHMS.values()),state='readonly');rhythm_field.pack(fill='x',pady=(2,5))
                def update_fields(*args):
                    date_field.configure(state='normal' if day.get()==UPCOMING else 'disabled')
                    rhythm_field.configure(state='disabled' if day.get()==UPCOMING else 'readonly')
                day.trace_add('write',update_fields);update_fields()
            ttk.Label(panel,text='Name' if kind=='birthday' else 'Termin' if kind=='weekly' else 'Gebetsanliegen').pack(anchor='w')
            entry=ttk.Entry(panel,textvariable=value);entry.pack(fill='x',pady=4)
            warning=tk.StringVar(master=child);ttk.Label(panel,textvariable=warning,foreground=self.ui_palette['red'],wraplength=390).pack(anchor='w')
            def save_entry(event=None):
                try:
                    if kind=='weekly':item=weekly_entry(day.get(),time.get(),value.get(),date.get(),next(k for k,v in RHYTHMS.items() if v==rhythm.get()),old.get('render_style'))
                    else:item=template_entry(kind,date.get(),value.get())
                except ValueError as exc:warning.set(str(exc));return
                if index is None:entries.append(item)
                else:entries[index]=item
                child.destroy();refresh(item)
            ttk.Button(panel,text='Abbrechen',command=child.destroy).pack(side='right',padx=(8,0),pady=7)
            ttk.Button(panel,text='Übernehmen',style='Accent.TButton',command=save_entry).pack(side='right',pady=7)
            child.bind('<Return>',save_entry);child.update_idletasks();child.grab_set();entry.focus_set()
        def remove():
            i=choose()
            if i is not None:entries.pop(i);refresh()
        def move(delta):
            i=choose()
            if i is not None and 0<=i+delta<len(entries):
                item=entries.pop(i);entries.insert(i+delta,item);refresh(item)
        actions=ttk.Frame(content);actions.pack(fill='x',pady=4)
        ttk.Button(actions,text='Hinzufügen …',command=entry_dialog).pack(side='left')
        ttk.Button(actions,text='Bearbeiten …',command=lambda:entry_dialog(True)).pack(side='left',padx=3)
        ttk.Button(actions,text='Entfernen',command=remove).pack(side='left')
        if kind=='weekly':
            import queue,threading
            from churchtools_weekly import SETTINGS_KEY,connected_client,fetch_weekly_entries
            from weekly_template import weekly_dates
            ct_status=tk.StringVar(master=w)
            def refresh_ct():
                try:
                    year,week=int(vars['year'].get()),int(vars['week'].get())
                    weekly_dates(year,week)
                    client=connected_client(self)
                except Exception as exc:ct_status.set(str(exc));return
                if entries and not mb.askyesno('Wochenplan aktualisieren',
                    'Die Termine der gewählten Woche werden durch ChurchTools-Termine ersetzt. Manuelle bevorstehende Termine bleiben erhalten.',parent=w):return
                baseline=copy.deepcopy(entries);settings=copy.deepcopy(self.cfg.get(SETTINGS_KEY));generation=reset_generation
                ct_button.configure(state='disabled');ct_status.set('Termine werden geladen …')
                q=queue.Queue()
                def work():
                    try:q.put((True,fetch_weekly_entries(client,year,week,settings)))
                    except Exception as exc:q.put((False,str(exc)))
                def poll():
                    if not w.winfo_exists():return
                    try:ok,value=q.get_nowait()
                    except queue.Empty:w.after(100,poll);return
                    ct_button.configure(state='normal')
                    if not ok:ct_status.set('ChurchTools: '+value);return
                    try:current_period=(int(vars['year'].get()),int(vars['week'].get()))
                    except ValueError:current_period=None
                    if generation!=reset_generation or entries!=baseline or current_period!=(year,week):
                        # Do not silently overwrite edits made while the request ran.
                        ct_status.set('Entwurf wurde geändert. Bitte erneut aktualisieren.');return
                    imported,warnings=value
                    upcoming=[e for e in entries if e['day']==UPCOMING]
                    if len(imported)+len(upcoming)>500:ct_status.set('Maximal 500 Termine je Wochenplan.');return
                    entries[:]=imported+upcoming
                    refresh();ct_status.set(f'{len(imported)} Termine aus ChurchTools geladen.')
                    if warnings:mb.showwarning('Wochenplan – ChurchTools','\n'.join(warnings),parent=w)
                threading.Thread(target=work,daemon=True,name='worship-ct-weekly').start()
                w.after(100,poll)
            ct_button=ttk.Button(content,text='Termine aus ChurchTools aktualisieren',command=refresh_ct)
            ct_button.pack(anchor='w',pady=3)
            ttk.Label(content,textvariable=ct_status,wraplength=390,style='DialogMuted.TLabel').pack(anchor='w')
            def load_sample():
                if not mb.askyesno('Mustertermine übernehmen','Termine aus dem bereitgestellten Wochenplan von 2025 in den Entwurf übernehmen? Bitte vor der Ausgabe auf Aktualität prüfen. Vorhandene Einträge werden ersetzt.',parent=w):return
                entries[:]=sample_weekly_entries();refresh()
            ttk.Button(content,text='Termine aus Muster übernehmen …',command=load_sample).pack(anchor='w',pady=3)
        if kind=='prayer':
            order=ttk.Frame(content);order.pack(fill='x')
            ttk.Button(order,text='↑',width=4,command=lambda:move(-1)).pack(side='left')
            ttk.Button(order,text='↓',width=4,command=lambda:move(1)).pack(side='left',padx=3)
        table.bind('<Double-Button-1>',lambda e:entry_dialog(True))
        if kind=='weekly' and manage:
            fonts=ttk.Frame(left,padding=12);left.add(fonts,text='Schriftgrößen')
            for key,label in (('title','Wochenüberschrift'),('date','Datumsbereich'),('day','Wochentage'),
                              ('appointment','Termine / Uhrzeiten'),('rhythm','Rhythmus-Hinweis'),('upcoming','Weitere Termine – Titel')):
                line=ttk.Frame(fonts);line.pack(fill='x',pady=4)
                ttk.Label(line,text=label).pack(side='left',expand=True,anchor='w')
                font_size_dropdown(line,font_vars[key],8,48,width=6).pack(side='left')
                ttk.Label(line,text='px').pack(side='left',padx=(4,0))
            ttk.Label(fonts,text='Größen bezogen auf 960 × 540. Bei Platzmangel wird der Text automatisch verkleinert.',
                      wraplength=310).pack(anchor='w',pady=10)
            def reset_fonts():
                for key,value in WEEKLY_FONT_SIZES.items():font_vars[key].set(str(value))
            ttk.Button(fonts,text='Schriftgrößen zurücksetzen',command=reset_fonts).pack(anchor='w')
        if manage:
            color_labels=[('background','Hintergrund'),('sidebar','Heute-Spalte'),('accent','Terminbereich'),('highlight','Termintext'),('foreground','Überschriften')] if kind=='weekly' else [('background','Hintergrund'),('sidebar','Seitenfläche'),('accent','Akzent'),('highlight','Hervorhebung'),('foreground','Textfarbe')]
            if kind=='birthday':color_labels.extend([('muted','Glückwunschtext'),('separator','Trennlinien')])
            for key,label in color_labels:
                line=ttk.Frame(style);line.pack(fill='x',pady=2)
                ttk.Label(line,text=label,width=15).pack(side='left')
                swatch=tk.Label(line,bg=colors[key],width=4);swatch.pack(side='left',padx=6);swatches[key]=swatch
                def pick(k=key,sw=swatch):
                    chosen=colorchooser.askcolor(color=colors[k],parent=w)[1]
                    if chosen:colors[k]=chosen;sw.configure(bg=chosen);redraw()
                ttk.Button(line,text='Farbe …',command=pick).pack(side='left')
            for key,label in ([('logo','Logo-Wasserzeichen')] if kind=='weekly' else [('logo','Gemeindelogo'),('illustration','Motiv')]):
                line=ttk.Frame(style);line.pack(fill='x',pady=3)
                ttk.Label(line,text=label,width=15).pack(side='left')
                def image_pick(k=key):
                    path=fd.askopenfilename(parent=w,filetypes=[('Bilder','*.png *.jpg *.jpeg *.webp *.bmp *.gif')])
                    if not path:return
                    try:images[k]=image_data(path);redraw()
                    except Exception as exc:mb.showerror('Bild',str(exc),parent=w)
                def image_clear(k=key):images[k]='';redraw()
                ttk.Button(line,text='Auswählen …',command=image_pick).pack(side='left')
                ttk.Button(line,text='Entfernen',command=image_clear).pack(side='left',padx=4)
        def reset_default():
            nonlocal initial,resetting,factory_reset,page_index,reset_generation
            if not mb.askyesno('Standard zurücksetzen','Gestaltung, Schriftgrößen, Texte und Einträge auf die ursprüngliche Vorlage zurücksetzen? Die Änderung gilt erst nach „Standard speichern“. Bestehende Ablaufpositionen bleiben unverändert.',parent=w):return
            initial=default_template(kind);reset_generation+=1
            resetting=True
            try:
                for key,var in vars.items():var.set(initial.get(key,''))
                single.set(initial['single']);filter_rhythm.set(initial.get('filter_rhythm',False))
                entries[:]=copy.deepcopy(initial['entries'])
                colors.clear();colors.update(initial['colors'])
                for key,swatch in swatches.items():swatch.configure(bg=colors[key])
                for key in images:images[key]=initial[key]
                for key,var in font_vars.items():var.set(str(initial['font_sizes'][key]))
                page_index=0
            finally:resetting=False
            factory_reset=draft();refresh()
        def save_default(event=None,close=False):
            try:value=draft()
            except Exception as exc:error.set(str(exc));return
            # Explicitly save the reusable data including entries, without modifying an existing plan row.
            if not mb.askyesno('Standardvorlage speichern','Gestaltung UND aktuelle Einträge für zukünftige Abläufe speichern?',parent=w):return
            defaults=self.cfg.setdefault('templates',{})
            if factory_reset is not None and value==factory_reset:defaults.pop(kind,None)
            else:defaults[kind]=value
            self.prefs()
            self.status.set('Standardvorlage gespeichert')
            if close:w.destroy()
        def save():
            try:value=template_row(draft(),row)
            except Exception as exc:error.set(str(exc));return
            if row is None:self.append(value)
            else:
                index=next((i for i,item in enumerate(self.rows) if item is row),None)
                if index is None:error.set('Ablaufposition ist nicht mehr vorhanden.');return
                if value!=row:
                    self.record_undo('Vorlage geändert: '+row.get('title',''))
                    row.clear();row.update(value);self.refresh(index)
                self.status.set('Vorlage gespeichert · Live-Ausgabe unverändert')
            w.destroy()
        ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=4)
        if manage:
            ttk.Button(footer,text='Standard zurücksetzen',command=reset_default).pack(side='left',padx=(4,12))
            ttk.Button(footer,text='Standard speichern',style='Accent.TButton',command=lambda:save_default(close=True)).pack(side='right')
        else:
            ttk.Button(footer,text='Speichern' if row else 'Zum Ablauf hinzufügen',style='Accent.TButton',command=save).pack(side='right')
        for var in (*vars.values(),*font_vars.values()):var.trace_add('write',redraw)
        single.trace_add('write',redraw);filter_rhythm.trace_add('write',redraw);preview.bind('<Configure>',redraw)
        refresh()
        if manage:left.select(style)
        return w
