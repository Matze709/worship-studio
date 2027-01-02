"""Editing helpers and dialogs. No live-output changes are performed here."""
import copy
import re
import sys
import tkinter as tk
from font_size_controls import font_size_dropdown
from combination_tools import VISUAL, TEXT
from tkinter import ttk, colorchooser, messagebox as mb
from pathlib import Path
from importer import normalize_song_sections, section_key, section_pages, song_metadata_value, update_song_metadata
from context_menu_layout import context_anchor,menu_work_area,menu_available_size,fit_menu,place_menu,correct_windows_position,mapped_menu_size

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

def sequence_row_colors(label, colors=None, surface='#F3F6F7'):
    """Tint idle rows by section; use the full section color for selection."""
    accent=section_color(label,colors)
    surface=safe_color(surface,'#F3F6F7')
    bg='#'+''.join(f'{round(int(surface[i:i+2],16)*.60+int(accent[i:i+2],16)*.40):02X}' for i in (1,3,5))
    return dict(background=bg,foreground=contrast(bg),selectbackground=accent,selectforeground=contrast(accent))

def validate_song(original, metadata, sections, order, key, *, confirm_duplicates=None):
    """Preserve all lyrics; require consent before grouping manually duplicated labels."""
    result=copy.deepcopy(original)
    if not metadata.get('Title','').strip():raise ValueError('Bitte einen Liedtitel eingeben.')
    if not sections:raise ValueError('Mindestens ein Liedabschnitt ist nötig.')
    groups={}
    for part in sections:
        label=part.get('label','').strip()
        if not label or ',' in label:raise ValueError('Abschnittsname darf nicht leer sein oder ein Komma enthalten.')
        if not part.get('text','').strip():raise ValueError('Text fehlt in '+label)
        groups.setdefault(key(label),[]).append(label)
    if not order:raise ValueError('Bitte eine Abspielreihenfolge festlegen.')
    if any(key(x) not in groups for x in order):raise ValueError('Reihenfolge enthält einen unbekannten Abschnitt.')
    duplicates=[(labels[0],len(labels)) for labels in groups.values() if len(labels)>1]
    if duplicates:
        if confirm_duplicates is None:raise ValueError('Abschnitt doppelt: '+duplicates[0][0])
        if not confirm_duplicates(duplicates):return None
    result.setdefault('metadata',{}).update(metadata)
    result['metadata']['Title']=metadata['Title'].strip()
    result['sections']=[dict(copy.deepcopy(part),label=part['label'].strip()) for part in sections]
    result['order']=list(order)
    result['metadata']['VerseOrder']=','.join(order)
    result.pop('warnings',None)
    result=normalize_song_sections(result)
    if not result.get('warnings'):result.pop('warnings',None)
    return result


def confirm_duplicate_sections(parent,duplicates):
    details='\n'.join(f'• {label} ({count} Abschnitte)' for label,count in duplicates)
    return mb.askyesno('Gleichnamige Liedabschnitte',
        'Diese Abschnitte haben denselben Namen:\n\n'+details+
        '\n\nGehören diese gleichnamigen Liedteile zusammen? '
        'Zusammengehörige Folienteile werden zu einem Abschnitt zusammengefasst. '
        'Wiederholungen bleiben in der Abspielreihenfolge erhalten.\n\n'
        'Ja: übernehmen und speichern.\nNein: zum Bearbeiten zurückkehren.',
        default='no',parent=parent)


def bind_context(widget, callback):
    widget.bind('<Button-3>',callback)
    if sys.platform=='darwin':
        widget.bind('<Button-2>',callback)
        widget.bind('<Control-Button-1>',callback)
    widget.bind('<Shift-F10>',callback)

def popup(menu,event,widget):
    x,y=context_anchor(event,widget)
    try:menu.tk_popup(x,y)
    finally:menu.grab_release()
    return 'break'

def bind_menu_dismissal(window,close,owner=None):
    """Dismiss on outside presses, before an underlying widget can act."""
    focus_job=None
    tagged=[];bindings=[]
    tag=f'WorshipContextDismiss:{window}'
    root=owner._root() if owner is not None else None
    def cancel_pending():
        nonlocal focus_job
        if focus_job is not None:
            try:window.after_cancel(focus_job)
            except tk.TclError:pass
            focus_job=None
        # Remove only our temporary tag, preserving shortcuts and all other
        # bindings. This also runs when a new menu replaces the old one.
        while tagged:
            widget=tagged.pop()
            try:
                if widget.winfo_exists():
                    widget.bindtags(tuple(t for t in widget.bindtags() if t!=tag))
            except tk.TclError:pass
        while bindings:
            sequence,identifier=bindings.pop()
            try:
                root.unbind_class(tag,sequence)
                if identifier:root.deletecommand(identifier)
            except tk.TclError:pass
    def outside(event):
        x,y=event.x_root,event.y_root
        if not (window.winfo_rootx()<=x<window.winfo_rootx()+window.winfo_width()
                and window.winfo_rooty()<=y<window.winfo_rooty()+window.winfo_height()):
            close(False);return 'break'
    for button in (1,2,3):
        sequence=f'<ButtonPress-{button}>'
        window.bind(sequence,outside)
        if root is not None:
            bindings.append((sequence,root.bind_class(tag,sequence,outside)))
    if root is not None:
        # Aqua can deliver clicks to the operator window rather than to an
        # override-redirect popup. Intercept before widget/class bindings:
        # closing a menu must never send a one-click slide live.
        def attach(widget):
            tags=widget.bindtags()
            if tag not in tags:
                widget.bindtags((tag,)+tags);tagged.append(widget)
            for child in widget.winfo_children():attach(child)
        attach(root)
    def focus_check():
        nonlocal focus_job
        focus_job=None
        if not window.winfo_exists():return
        focused=window.focus_displayof()
        if focused is None or focused.winfo_toplevel()!=window:close(False)
    def focus_out(event):
        nonlocal focus_job
        # Focus can briefly leave one menu control when entering another.
        if focus_job is None:focus_job=window.after(100,focus_check)
    window.bind('<FocusOut>',focus_out,add='+')
    return cancel_pending


class EditingTools:
    def rename_plan_title(self,row,title):
        """Rename the plan label, not the underlying song, file or Bible reference."""
        i=next((i for i,item in enumerate(self.rows) if item is row),None)
        if i is None:raise ValueError('Ablaufposition ist nicht mehr vorhanden.')
        title=title.strip()
        if not title:raise ValueError('Bitte einen Namen eingeben.')
        if len(title)>200 or '\n' in title or '\r' in title:raise ValueError('Bitte einen einzeiligen Namen mit maximal 200 Zeichen eingeben.')
        old=row.get('title','')
        if title==old:return False
        self.record_undo('Titel geändert: '+old+' → '+title)
        if row.get('kind')=='note' and 'body' not in row:
            row['body']=old
        if row.get('kind')=='heading' and old.strip().casefold()=='event-anhänge':
            row['churchtools_attachment_group']=True
        row['title']=title
        self.refresh(i)
        self.status.set('Titel geändert · Live-Ausgabe unverändert')
        return True

    def context_plan(self,event):
        if getattr(event,'type',None)!=tk.EventType.KeyPress:
            i=self.list.row_at(self.list.canvas.canvasy(event.y))
            if not self.list.choose(i):
                self.list.selection_clear(0,'end');self.select()
        return self.context_selected(event,self.list.canvas)

    def modern_menu(self,event,widget,items,title='Aktionen',output_row=None,*,anchor=None,compact=False,submenu_labels=(),back=None):
        """Palette-aware floating menu with keyboard navigation and outside dismissal."""
        previous=getattr(self,'context_window',None)
        if previous is not None and previous.winfo_exists():previous.destroy()
        p=self.ui_palette
        w=tk.Toplevel(widget.winfo_toplevel());self.context_window=w
        w.withdraw();w.overrideredirect(True)
        anchor=anchor if anchor is not None else context_anchor(event,widget)
        area=menu_work_area(widget,*anchor)
        available_width,available_height=menu_available_size(area)
        w.configure(bg=p['edge'])
        shell=tk.Frame(w,bg=p['panel']);shell.pack(fill='both',expand=True,padx=1,pady=1)
        header=tk.Frame(shell,bg=p['panel'],padx=12,pady=8);header.pack(fill='x')
        title_line=tk.Frame(header,bg=p['panel']);title_line.pack(fill='x')
        title_label=tk.Label(title_line,text=title[:55],bg=p['panel'],fg=p['ink'],anchor='w',font=('TkDefaultFont',11,'bold'),padx=4,pady=4)
        title_label.configure(wraplength=max(80,available_width-90))
        title_label.pack(side='left',fill='x',expand=True)
        if not title and output_row is None:header.pack_forget()
        editing=[False]
        if output_row is not None:
            from workspace_style import Action
            edit_button=Action(title_line,'',lambda:begin_title_edit(),p,width=44,height=30,icon='pencil',icon_size=24)
            edit_button.pack(side='right')
            edit_area=ttk.Frame(header)
            title_var=tk.StringVar(master=w,value=output_row.get('title',''))
            title_entry=ttk.Entry(edit_area,textvariable=title_var,width=32)
            title_entry.pack(side='left',fill='x',expand=True)
            ttk.Button(edit_area,text='OK',width=4,command=lambda:save_title()).pack(side='left',padx=(4,0))
            ttk.Button(edit_area,text='×',width=3,command=lambda:cancel_title()).pack(side='left',padx=(4,0))
            title_error=tk.StringVar(master=w)
            error_label=tk.Label(header,textvariable=title_error,bg=p['panel'],fg=p['red'],anchor='w',wraplength=310,justify='left')
            def begin_title_edit():
                editing[0]=True
                title_var.set(output_row.get('title',''));title_error.set('')
                title_line.pack_forget();edit_area.pack(fill='x')
                error_label.pack(fill='x')
                relayout_menu();title_entry.focus_set();title_entry.selection_range(0,'end')
            def cancel_title():
                editing[0]=False
                edit_area.pack_forget();error_label.pack_forget()
                title_line.pack(fill='x');relayout_menu();w.focus_set()
                return 'break'
            def save_title():
                try:self.rename_plan_title(output_row,title_var.get())
                except ValueError as exc:
                    title_error.set(str(exc));relayout_menu();title_entry.focus_set();return 'break'
                except Exception as exc:
                    title_error.set('Titel konnte nicht gespeichert werden.');relayout_menu();title_entry.focus_set();return 'break'
                close()
                return 'break'
            title_label.configure(cursor='hand2')
            title_label.bind('<Double-Button-1>',lambda e:begin_title_edit())
            title_entry.bind('<Return>',lambda e:save_title())
            title_entry.bind('<Escape>',lambda e:cancel_title())
        holder=tk.Frame(shell,bg=p['panel']);holder.pack(fill='both',expand=True)
        canvas=tk.Canvas(holder,bg=p['panel'],highlightthickness=0,borderwidth=0)
        holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1)
        canvas.grid(row=0,column=0,sticky='nsew')
        frame=tk.Frame(canvas,bg=p['panel'],padx=7,pady=4)
        content_id=canvas.create_window(0,0,window=frame,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(content_id,width=e.width))
        frame.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        def section_header(parent,title,danger=False):
            bg=p['danger'] if danger else p['raised']
            band=tk.Frame(parent,bg=bg);band.pack(fill='x',pady=(4,2))
            tk.Frame(band,bg=p['red'] if danger else p['accent'],width=4).pack(side='left',fill='y')
            tk.Label(band,text=title.upper(),bg=bg,fg=p['red'] if danger else p['ink'],font=('TkDefaultFont',11 if compact else 9,'bold'),anchor='w',padx=9,pady=4).pack(side='left',fill='x',expand=True)
        if output_row is not None:
            # The menu itself scrolls, so all outputs can use the direct checkboxes.
            section_header(frame,'Anzeige auf')
            section=tk.Frame(frame,bg=p['panel'],padx=17,pady=2);section.pack(fill='x')
            chosen=set(self.row_outputs(output_row))
            choices={profile['id']:tk.BooleanVar(master=w,value=profile['id'] in chosen) for profile in self.output_profiles}
            all_choice=tk.BooleanVar(master=w,value=all(v.get() for v in choices.values()))
            def persist():
                self.guarded(lambda:self.set_row_outputs(output_row,[n for n,v in choices.items() if v.get()]))
                all_choice.set(all(v.get() for v in choices.values()))
            def all_changed():
                for v in choices.values():v.set(all_choice.get())
                persist()
            ttk.Checkbutton(section,text='Alle Ausgaben',variable=all_choice,command=all_changed).grid(row=1,column=0,columnspan=2,sticky='w')
            for j,profile in enumerate(self.output_profiles):
                name=profile['name']
                columns=2 if len(self.output_profiles)<=4 and all(len(p['name'])<=24 for p in self.output_profiles) else 1
                ttk.Checkbutton(section,text=name,variable=choices[profile['id']],command=persist).grid(row=2+j//columns,column=j%columns,sticky='w',padx=(0,8))
            tk.Frame(frame,bg=p['edge'],height=1).pack(fill='x',padx=7,pady=3)
        rows=[];commands=[];submenus=set();current=[0];oldfocus=widget.focus_get()
        def close(restore_focus=True):
            if w.winfo_exists():
                cancel_pending()
                try:w.grab_release()
                except tk.TclError:pass
                w.destroy()
                if self.context_window is w:self.context_window=None
                if restore_focus and oldfocus is not None and oldfocus.winfo_exists():oldfocus.focus_set()
        cancel_pending=bind_menu_dismissal(w,close,widget)
        def destroyed(e):
            if e.widget is w:
                cancel_pending()
                if self.context_window is w:self.context_window=None
        w.bind('<Destroy>',destroyed,add='+')
        def activate(i,ensure_visible=True):
            current[0]=i
            for j,(label,fg) in enumerate(rows):
                label.configure(bg=p['selected'] if j==i else p['panel'],fg=fg)
            if ensure_visible and rows and canvas.winfo_height()>1:
                top=rows[i][0].winfo_y();bottom=top+rows[i][0].winfo_height()
                first=canvas.canvasy(0);height=canvas.winfo_height()
                total=max(1,frame.winfo_height())
                if top<first:canvas.yview_moveto(top/total)
                elif bottom>first+height:canvas.yview_moveto((bottom-height)/total)
        def run(i):
            fn=commands[i];close();self.guarded(fn)
        last=None
        for group,label,fn in items:
            if group!=last:
                section_header(frame,group,group=='Entfernen')
                last=group
            i=len(rows);fg=p['red'] if group=='Entfernen' else p['ink']
            if label in submenu_labels:submenus.add(i)
            text=(label+('   ›' if i in submenus else '')) if compact else '›  '+label
            l=tk.Label(frame,text=text,bg=p['panel'],fg=fg,anchor='w',padx=19,pady=4,cursor='hand2',font=('TkDefaultFont',11 if compact else 10))
            l.pack(fill='x');rows.append((l,fg));commands.append(fn)
            l.bind('<Enter>',lambda e,i=i:activate(i));l.bind('<ButtonRelease-1>',lambda e,i=i:run(i))
        if not rows:w.destroy();return 'break'
        def step(d):
            activate((current[0]+d)%len(rows));return 'break'
        def menu_escape(e):
            if editing[0]:return cancel_title()
            close();return 'break'
        w.bind('<Escape>',menu_escape)
        w.bind('<Up>',lambda e:None if editing[0] else step(-1))
        w.bind('<Down>',lambda e:None if editing[0] else step(1))
        if submenu_labels:
            def open_submenu(e):
                if current[0] in submenus:run(current[0]);return 'break'
            w.bind('<Right>',open_submenu)
        if back is not None:
            def parent_menu(e):
                close();self.guarded(back);return 'break'
            w.bind('<Left>',parent_menu)
        def menu_activate(e):
            if editing[0] or isinstance(e.widget,(ttk.Checkbutton,ttk.Button,ttk.Entry)):return
            run(current[0]);return 'break'
        w.bind('<Return>',menu_activate);w.bind('<space>',menu_activate)
        def wheel(e):
            delta=getattr(e,'delta',0)
            direction=-1 if getattr(e,'num',0)==4 or delta>0 else 1
            canvas.yview_scroll(direction*2,'units');return 'break'
        w.bind('<MouseWheel>',wheel);w.bind('<Button-4>',wheel);w.bind('<Button-5>',wheel)
        bar=ttk.Scrollbar(holder,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set,yscrollincrement=18)
        def relayout_menu():
            # Measure the actual title and menu content, cap the scrollable
            # body to the monitor work area (not the whole virtual desktop).
            w.update_idletasks()
            full_height=frame.winfo_reqheight()
            chrome=(header.winfo_reqheight() if title or output_row is not None else 0)+2
            max_body=max(1,available_height-chrome)
            scroll=full_height>max_body
            if scroll:bar.grid(row=0,column=1,sticky='ns')
            else:bar.grid_remove()
            bar_width=bar.winfo_reqwidth() if scroll else 0
            desired=max(320,frame.winfo_reqwidth()+bar_width,header.winfo_reqwidth())+2
            width=min(available_width,desired)
            canvas.configure(width=max(1,width-bar_width-2),height=min(full_height,max_body))
            w.update_idletasks()
            rect=fit_menu(anchor,(width,chrome+min(full_height,max_body)),area)
            place_menu(w,rect)
            if w.winfo_viewable():
                w.update_idletasks();correct_windows_position(w,rect)
                if sys.platform=='darwin':
                    # Aqua may move the popup below the native menu bar after
                    # mapping. Re-measure using the actual content origin.
                    width,height=mapped_menu_size((w.winfo_rootx(),w.winfo_rooty()),
                                                  rect[2:],area)
                    if (width,height)!=rect[2:]:
                        scroll=full_height>max(1,height-chrome)
                        if scroll:bar.grid(row=0,column=1,sticky='ns')
                        canvas.configure(width=max(1,width-(bar.winfo_reqwidth() if scroll else 0)-2),
                                         height=max(1,height-chrome))
                        rect=(*rect[:2],width,height)
                        place_menu(w,rect);w.update_idletasks()
            return rect
        rect=relayout_menu()
        w.deiconify();w.lift();w.update_idletasks()
        # Re-measure once the native window is mapped (particularly on Tk/Windows).
        rect=relayout_menu()
        correct_windows_position(w,rect)
        # On Aqua a local grab on an undecorated popup may swallow outside
        # clicks instead of delivering them to Tk. The pre-widget bindtag
        # handles dismissal without that grab; other platforms keep it.
        if sys.platform!='darwin':w.grab_set()
        w.focus_force();activate(0,False)
        return 'break'

    def context_selected(self,event,widget=None):
        i=self.idx();items=[]
        row=self.rows[i] if i is not None else None
        if row is not None:
            if row.get('kind') in VISUAL|TEXT:items.append(('Kombination','Mit anderer Ablaufposition kombinieren …',lambda:self.combination_dialog(row)))
            elif row.get('kind')=='combination':
                items.append(('Kombination','Layout / zweite Position ändern …',lambda:self.combination_dialog(row)))
                items.append(('Kombination','Kombination auflösen …',lambda:self.dissolve_combination(row)))
            from audio_playback_tools import is_audio,playback_track
            if is_audio(row):items.append(('Kombination','Mit Lied als Playback kombinieren …',lambda:self.guarded(lambda:self.combine_audio_dialog(row))))
            if row.get('kind')=='song':
                if row.get('song'):
                    items.append(('Kombination','Playback wechseln …' if playback_track(row) else 'Playback zuordnen …',lambda:self.guarded(lambda:self.playback_dialog(row))))
                    if playback_track(row):items.append(('Kombination','Playback trennen (Audio als Einzelposition behalten)',lambda:self.guarded(lambda:self.remove_playback(row))))
                if row.get('song'):items.append(('Bearbeiten','Liedtext und Reihenfolge bearbeiten …',lambda:self.edit_existing(row)))
                if row.get('song'):
                    items.append(('Bearbeiten','Folienaufteilung …',lambda:self.song_pagination_dialog(row)))
                    items.append(('Hintergrund','Hintergrundbild auswählen …',lambda:self.song_background_dialog(row)))
                    if row.get('song_background'):items.append(('Hintergrund','Hintergrundbild entfernen',lambda:self.guarded(lambda:self.set_song_background(row,''))))
                    items.append(('Bildregie','Bildregie konfigurieren …',lambda:self.configure_image_direction(row)))
                else:
                    items.append(('Bearbeiten','Lied zuordnen / neu erstellen …',lambda:self.assign_song(row)))
            elif row.get('kind')=='bible_reference':
                items.append(('Bearbeiten','Übersetzung wechseln …',lambda:self.bible_version_menu(row)))
                items.append(('Bearbeiten','Bibelstelle bearbeiten …',self.edit_selected))
            elif row.get('kind')=='template':items.append(('Bearbeiten','Vorlage bearbeiten …',lambda:self.template_dialog(row=row)))
            elif row.get('kind')=='native_presentation':
                items.append(('Bearbeiten','PowerPoint-Vorschau erzeugen …',lambda:self.request_native_previews(row,force=True)))
                timing_label='Automatische Folienwechsel ausschalten' if row.get('native_use_timings',False) else 'Automatische Folienwechsel einschalten'
                items.append(('PowerPoint',timing_label,lambda:self.toggle_native_timings(row)))
            elif row.get('kind')=='note':items.append(('Bearbeiten','Text bearbeiten …',lambda:self.note_editor(row)))
            elif row.get('kind')=='countdown':items.append(('Bearbeiten','Countdown bearbeiten …',lambda:self.add_countdown(row)))
            elif row.get('kind')=='camera':items.append(('Bearbeiten','Kamera wechseln …',lambda:self.camera_dialog(row)))
            elif row.get('kind')=='heading':
                items.append(('Bearbeiten','Überschrift bearbeiten …',lambda:self.heading_dialog(row)))
                if 'imported_kind' in row:items.append(('Bearbeiten','Lied zuordnen / neu erstellen …',lambda:self.assign_song(row)))
            items.append(('Hinzufügen','Überschrift davor …',lambda:self.heading_dialog(before=row)))
        else:items.append(('Hinzufügen','Überschrift hinzufügen …',self.heading_dialog))
        items.extend([('Hinzufügen','Bild hinzufügen …',self.add_image),
                      ('Hinzufügen','Bild aus Medienbibliothek …',self.media_library),
                      ('Hinzufügen','PowerPoint-Import …',self.add_presentation),
                      ('Hinzufügen','Geburtstagsvorlage …',lambda:self.add_template('birthday')),
                      ('Hinzufügen','Gebetsanliegen …',lambda:self.add_template('prayer')),
                      ('Hinzufügen','Wochenplan …',lambda:self.add_template('weekly')),
                      ('Hinzufügen','Lied aus Bibliothek …',self.library),
                      ('Hinzufügen','Bibelstelle …',self.add_bible),
                      ('Hinzufügen','Text …',self.note),
                      ('Hinzufügen','Countdown …',self.add_countdown),
                      ('Hinzufügen','Live-Kamera …',self.add_camera)])
        if row is not None:
            items.append(('Entfernen','Kombination entfernen (Unterpunkte behalten)' if row.get('kind')=='combination' else 'Position entfernen',self.remove))
        return self.modern_menu(event,widget or self.list.canvas,items,title=row.get('title','Aktionen') if row else 'Ablauf',output_row=row)

    def toggle_native_timings(self,row):
        if row.get('kind')!='native_presentation':return
        enabled=not bool(row.get('native_use_timings',False))
        self.record_undo('PowerPoint-Folienwechsel geändert: '+row.get('title',''))
        row['native_use_timings']=enabled
        self.autosave()
        self.status.set(('PowerPoint: gespeicherte Folienwechsel aktiviert' if enabled else 'PowerPoint: manuelle Folienwechsel aktiviert')+' · gilt ab nächstem Live-Start')

    def song_pagination_dialog(self,row):
        w=self.dialog_window('Folienaufteilung',row.get('title',''),(560,320))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        limit=row.get('song_max_lines',0)
        mode=tk.StringVar(master=w,value='limit' if limit else 'whole')
        number=tk.StringVar(master=w,value=str(limit or 6))
        ttk.Radiobutton(f,text='Ein Liedabschnitt pro Folie (Standard)',variable=mode,value='whole').pack(anchor='w',pady=8)
        ttk.Radiobutton(f,text='Maximale Zeilenanzahl pro Folie',variable=mode,value='limit').pack(anchor='w',pady=8)
        ttk.Spinbox(f,from_=1,to=100,textvariable=number,width=8).pack(anchor='w',padx=24)
        ttk.Label(f,text='Gilt nur für dieses Lied im Ablauf.').pack(anchor='w',pady=12)
        def save():
            try:
                n=int(number.get()) if mode.get()=='limit' else 0
                if mode.get()=='limit' and not 1<=n<=100:raise ValueError('Bitte 1 bis 100 Zeilen eingeben.')
                i=next(i for i,item in enumerate(self.rows) if item is row)
                if n!=limit:
                    if row.get('image_direction') and not mb.askyesno('Bildregie','Die Foliennummern ändern sich. Bildregie zurücksetzen?',parent=w):return
                    self.record_undo('Folienaufteilung geändert: '+row.get('title',''))
                    row['song_max_lines']=n
                    row.pop('image_direction',None)
                    self.refresh(i)
                w.destroy()
            except (ValueError,StopIteration) as exc:mb.showerror('Folienaufteilung',str(exc) or 'Lied nicht mehr vorhanden.',parent=w)
        ttk.Button(f,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(f,text='Übernehmen',command=save,style='Accent.TButton').pack(side='right')

    def missing_song_dialog(self,rows):
        w=self.dialog_window('Fehlende Lieddateien','Nicht automatisch zugeordnete Lieder können manuell ergänzt werden.',(690,460))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text=f'{len(rows)} fehlende oder ungültige Lieddatei(en)',font=('TkDefaultFont',16,'bold'),foreground=self.ui_palette['red']).pack(anchor='w')
        ttk.Label(f,text='Die fehlenden Lieder bleiben im Ablauf. Wähle die passende Position. Du kannst eine lokale SNG-Datei zuordnen oder ein Lied neu erstellen.',wraplength=530).pack(anchor='w',pady=8)
        l=tk.Listbox(f,exportselection=False);l.pack(fill='both',expand=True)
        for row in rows:l.insert('end',row.get('title','')+' — '+row.get('warning','Lieddatei fehlt'))
        if rows:l.selection_set(0)
        def assign():
            if not l.curselection():return
            row=rows[l.curselection()[0]]
            if any(x is row for x in self.rows):
                w.destroy();self.assign_song(row)
        ttk.Button(f,text='Lied zuordnen / neu erstellen',command=assign,style='Accent.TButton').pack(side='left',pady=(10,0))
        ttk.Button(f,text='Schließen',command=w.destroy).pack(side='right',pady=(10,0))

    def assign_song(self,row):
        if not any(x is row for x in self.rows):
            mb.showwarning('Lied zuordnen','Die Ablaufposition ist nicht mehr vorhanden.',parent=self.r);return
        from tkinter import filedialog as fd
        from importer import song
        w=self.dialog_window('Lied zuordnen / neu erstellen',row.get('title',''),(560,300))
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        def local():
            path=fd.askopenfilename(parent=w,title='Lied auf dem Computer suchen',
                initialdir=self.cfg.get('song_folder') or str(Path.home()),filetypes=[('SongBeamer-Lied','*.sng')])
            if not path:return
            try:
                source=Path(path)
                if source.stat().st_size>4*1024*1024:raise ValueError('SNG-Datei zu groß.')
                parsed=song(source.read_bytes())
                if not parsed['metadata'].get('Title','').strip():
                    parsed['metadata']['Title']=source.stem
                self.save_assigned_choice(row,parsed,w,lambda:w.destroy(),filename=source.name)
            except Exception as exc:mb.showerror('Lied zuordnen',str(exc),parent=w)
        def new():
            w.destroy();self.new(assign_row=row)
        ttk.Button(f,text='Lokal suchen …',command=local,style='Accent.TButton').pack(fill='x',pady=(0,8))
        ttk.Label(f,text='Eine vorhandene .sng-Datei vom Computer auswählen.',style='DialogMuted.TLabel').pack(anchor='w',pady=(0,12))
        ttk.Button(f,text='Neues Lied anlegen …',command=new).pack(fill='x',pady=(0,8))
        ttk.Label(f,text='Liedtext und Informationen eingeben.',style='DialogMuted.TLabel').pack(anchor='w')
        ttk.Button(f,text='Abbrechen',command=w.destroy).pack(side='right',pady=(12,0))

    def save_assigned_choice(self,row,parsed,parent,on_success,*,filename=None):
        """One choice for either assignment route; preserve the CT target of the plan row."""
        from churchtools_writeback import sng_bytes,save_song_file
        from churchtools_connection import load_connection
        from churchtools_client import ChurchTools
        from download_confirmation import approval_for
        import threading,queue
        if not any(x is row for x in self.rows):raise ValueError('Die Ablaufposition ist nicht mehr vorhanden.')
        item=normalize_song_sections(copy.deepcopy(parsed))
        item.pop('churchtools_origin',None)
        item.pop('churchtools_pending',None)
        item=validate_song(item,item.get('metadata',{}),item.get('sections',[]),item.get('order',[]),section_key,
                           confirm_duplicates=lambda duplicates:confirm_duplicate_sections(parent,duplicates))
        if item is None:return
        origin=copy.deepcopy(row.get('churchtools_origin') or {})
        if row.get('churchtools_song_id'):origin.setdefault('song_id',row['churchtools_song_id'])
        has_ct=bool(origin or row.get('churchtools_song'))
        def commit(remote_origin=None):
            if remote_origin:
                item['churchtools_origin']=remote_origin
            elif origin:
                item['churchtools_origin']=origin
                item['churchtools_pending']=True
            # Only a local save writes to the local library; remote saves update the
            # selected plan row for display but do not create a second library entry.
            if remote_origin is None:
                title=item['metadata']['Title']
                exists=self.db.execute('SELECT 1 FROM songs WHERE title=?',(title,)).fetchone()
                if exists and not mb.askyesno('Liedbibliothek','Bibliothekseintrag „'+title+'“ ersetzen?',parent=parent):return
                self.store(item,overwrite=True)
            self.replace_assigned_song(row,item['metadata']['Title'],item,'ChurchTools' if remote_origin else 'Intern')
            on_success()
        if not has_ct:
            if mb.askyesno('Lied speichern','Diese Position hat kein ChurchTools-Ziel. Nur lokal speichern?',parent=parent):commit()
            return
        answer=mb.askyesnocancel('Lied speichern','Wo soll die Lieddatei gespeichert werden?\n\nJa: In ChurchTools speichern (SNG im ursprünglichen Arrangement).\nNein: Nur lokal speichern.\nAbbrechen: Keine Änderung.',default='no',parent=parent)
        if answer is None:return
        if not answer:commit();return
        # Local JSON storage never requires an SNG export. Validate the SNG
        # representation only when the user explicitly chooses ChurchTools.
        sng_bytes(item)
        if not origin.get('song_id') or not origin.get('base'):raise ValueError('ChurchTools-Ziel fehlt. Bitte den Ablauf erneut aus ChurchTools importieren.')
        address=getattr(self,'churchtools_url','');token=getattr(self,'churchtools_token','')
        if not address or not token:address,token=load_connection(self.data_home,self.cfg.get('churchtools_url',''))
        client=ChurchTools(address,token)
        progress=self.dialog_window('ChurchTools','Lieddatei wird gespeichert und überprüft …',(540,180),parent=parent)
        progress.grab_set();progress.protocol('WM_DELETE_WINDOW',lambda:None);progress.bind('<Escape>',lambda e:'break')
        ttk.Label(progress,text='Bitte warten. Eine vorhandene SNG-Datei wird vor dem Ersetzen gesichert.',wraplength=460).pack(padx=18,pady=12)
        client.confirm_download=approval_for(self,progress)
        out=queue.Queue()
        def worker():
            try:out.put((True,save_song_file(client,origin,item,self.data_home/'churchtools-backups',assignment=True,filename=filename)))
            except Exception as exc:out.put((False,exc))
        def poll():
            try:ok,value=out.get_nowait()
            except queue.Empty:progress.after(100,poll);return
            progress.destroy()
            if not ok:
                mb.showerror('ChurchTools-Speichern nicht bestätigt',str(value)+'\n\nDie Ablaufposition bleibt unverändert. Bitte den Zustand in ChurchTools prüfen, bevor du den Upload wiederholst.',parent=parent);return
            try:
                commit(value)
                mb.showinfo('ChurchTools','SNG-Datei im ursprünglichen Arrangement gespeichert und überprüft.',parent=self.r)
            except Exception as exc:mb.showerror('Lied zuordnen','ChurchTools wurde aktualisiert, aber der Ablauf nicht: '+str(exc),parent=self.r)
        threading.Thread(target=worker,daemon=True,name='worship-ct-assignment').start();progress.after(100,poll)

    def replace_assigned_song(self,row,title,parsed,origin,folder=''):
        """Replace only the original missing position after explicit selection."""
        i=next((i for i,x in enumerate(self.rows) if x is row),None)
        if i is None:raise ValueError('Die Ablaufposition ist nicht mehr vorhanden.')
        if not (row.get('kind')=='song' and not row.get('song') or
                row.get('kind')=='heading' and 'imported_kind' in row):
            raise ValueError('Die Position kann nicht mehr als fehlendes Lied zugeordnet werden.')
        item=normalize_song_sections(copy.deepcopy(parsed))
        metadata=item.setdefault('metadata',{})
        metadata['Title']=metadata.get('Title','').strip() or str(title).strip()
        parts={section_key(p['label']):p.get('text','') for p in item.get('sections',[])}
        order=item.get('order',[])
        if not metadata['Title'] or not order or any(not section_pages(parts.get(section_key(k),'')) for k in order):
            raise ValueError('Das ausgewählte Lied enthält keine gültige Abspielreihenfolge oder keinen Liedtext.')
        replacement=dict(row,kind='song',song=item)
        # Keep the plan label, original import metadata, output routing and
        # position. Never retain a previous song's writable ChurchTools target.
        for key in ('warning','resolved_file','resolved_source','churchtools_origin'):replacement.pop(key,None)
        if row.get('kind')=='heading':
            for key in ('heading_bg','heading_fg','heading_size','project','imported_kind'):replacement.pop(key,None)
        if origin not in ('Intern','ChurchTools') and folder:
            replacement['resolved_file']=str(Path(folder)/origin)
            replacement['resolved_source']='song_folder'
        if item.get('churchtools_origin'):replacement['churchtools_origin']=copy.deepcopy(item['churchtools_origin'])
        self.record_undo('Lied zugeordnet: '+row.get('title','')+' → '+metadata['Title'])
        self.rows[i]=replacement;self.refresh(i)
        self.status.set('Lied zugeordnet: '+metadata['Title']+' · Live-Ausgabe unverändert')

    def edit_existing(self,row=None,library_song=None,on_saved=None,on_result=None):
        """Edit an independent draft; commit only after validation."""
        source=row.get('song') if row is not None else library_song
        if not source:return
        original=copy.deepcopy(normalize_song_sections(source))
        sections=copy.deepcopy(original.get('sections',[]))
        order=list(original.get('order',[]))
        w=self.dialog_window('Liedtext und Reihenfolge bearbeiten','Liedabschnitte, Text, Metadaten und Abspielreihenfolge individuell anpassen.',(1040,780))
        w.minsize(760,560);w.grab_set()
        root=ttk.Frame(w,padding=16);root.pack(fill='both',expand=True)
        ttk.Label(root,text='LIEDINFORMATIONEN',style='DialogSection.TLabel').pack(anchor='w',pady=(0,8))
        meta=ttk.Frame(root);meta.pack(fill='x')
        variables={}
        for i,(k,label) in enumerate([('Title','Titel'),('Author','Text / Autor'),('Composer','Musik'),('CCLI','CCLI'),('Copyright','Copyright'),('Publisher','Verlag'),('Categories','Kategorien')]):
            f=ttk.Frame(meta);f.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=3)
            ttk.Label(f,text=label,width=13).pack(side='left')
            v=tk.StringVar(value=song_metadata_value(original.get('metadata',{}),k));variables[k]=v
            ttk.Entry(f,textvariable=v).pack(side='left',fill='x',expand=True)
        meta.columnconfigure(0,weight=1);meta.columnconfigure(1,weight=1)
        def show_metadata():
            # The SNG information includes technical fields needed by other
            # applications. Display the original keys without guessing values.
            values=update_song_metadata(original.get('metadata',{}),{k:v.get() for k,v in variables.items()})
            values.update(VerseOrder=','.join(order))
            details=self.dialog_window('SNG-Dateiinformationen','Originale Metadaten der Lieddatei.',(680,460),parent=w)
            panel=ttk.Frame(details,padding=16);panel.pack(fill='both',expand=True)
            data=tk.Text(panel,wrap='word',height=12)
            bar=ttk.Scrollbar(panel,orient='vertical',command=data.yview);bar.pack(side='right',fill='y')
            data.configure(yscrollcommand=bar.set);data.pack(fill='both',expand=True)
            data.insert('1.0','\n'.join(f'#{k}={v}' for k,v in values.items()))
            data.configure(state='disabled')
            def close():
                details.destroy()
                if w.winfo_exists():w.grab_set()
            details.protocol('WM_DELETE_WINDOW',close)
            details.bind('<Escape>',lambda e:close())
            ttk.Button(panel,text='Schließen',command=close).pack(anchor='e',pady=(8,0))
            details.grab_set()
        ttk.Button(meta,text='Weitere SNG-Informationen …',command=show_metadata).grid(row=3,column=1,sticky='e',padx=5,pady=3)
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
            for n,v in enumerate(order):
                sequence.insert('end',f'{n+1:02d}  {v}')
                sequence.itemconfigure(n,**sequence_row_colors(v,self.cfg.get('section_colors',{}),self.ui_palette['well']))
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
        parts.bind('<Double-Button-1>',lambda e:add_order())
        ttk.Button(left,text='+ Abschnitt',command=add_section).pack(fill='x',pady=2)
        ttk.Button(left,text='Entfernen',command=delete_section).pack(fill='x',pady=2)
        ttk.Button(center,text='Abschnitt zur Reihenfolge hinzufügen →',command=add_order).pack(fill='x',pady=(8,0))
        buttons=ttk.Frame(right);buttons.pack(fill='x')
        for label,fn in [('↑ Nach oben',lambda:move_order(-1)),('↓ Nach unten',lambda:move_order(1)),('− Aus Reihenfolge entfernen',remove_order)]:ttk.Button(buttons,text=label,command=fn).pack(fill='x',pady=2)
        parts_refresh(0 if sections else None)
        save_library=tk.BooleanVar(value=row is None)
        foot=ttk.Frame(root);foot.pack(fill='x')
        source_origin=original.get('churchtools_origin')
        row_origin=row.get('churchtools_origin') if row is not None else None
        origin=row_origin or source_origin
        if row_origin and source_origin and all(row_origin.get(k)==source_origin.get(k) for k in ('base','song_id','arrangement_id')):
            origin={**row_origin,**source_origin}
        from song_save_dialog import ask_churchtools_song_save, confirm_library_save
        if row is not None and not origin:
            ttk.Checkbutton(foot,text='Auch in der lokalen Liedbibliothek auf diesem PC speichern',variable=save_library).pack(side='left')
        busy=[False]
        def commit_local(result,save_to_library=False,remote=False):
            library_error=None
            if save_to_library:
                try:self.store(result,overwrite=True)
                except Exception as exc:
                    if not remote:raise
                    library_error=exc
            if row is not None:
                self.record_undo('Lied im Ablauf bearbeitet: '+row.get('title',''))
                i=next(i for i,x in enumerate(self.rows) if x is row)
                replacement=dict(row,song=result,title=result['metadata']['Title'])
                if result.get('churchtools_origin'):replacement['churchtools_origin']=result['churchtools_origin']
                replacement.pop('warning',None);self.rows[i]=replacement;self.refresh(i)
                self.status.set('Lied geändert · Live-Ausgabe unverändert')
            if on_result:on_result(result)
            elif on_saved:on_saved()
            w.destroy()
            if remote:
                if library_error is not None:
                    mb.showwarning('Lokal speichern','ChurchTools wurde aktualisiert, aber das Speichern in der lokalen Liedbibliothek ist fehlgeschlagen: '+str(library_error),parent=self.r)
                else:
                    message='Lieddatei in ChurchTools aktualisiert.'
                    if save_to_library:message+=' Auch in der lokalen Liedbibliothek auf diesem PC gespeichert.'
                    mb.showinfo('ChurchTools',message,parent=self.r)
        def save():
            if busy[0]:return
            flush()
            try:
                metadata=update_song_metadata(original.get('metadata',{}),{k:v.get() for k,v in variables.items()})
                # Title is the application's canonical database key.
                metadata['Title']=variables['Title'].get()
                result=validate_song(original,metadata,sections,order,self.section_key,
                                     confirm_duplicates=lambda duplicates:confirm_duplicate_sections(w,duplicates))
                if result is None:return
                if row is not None and not any(x is row for x in self.rows):raise ValueError('Ablauf wurde inzwischen geändert.')
                if origin:
                    result['churchtools_origin']=dict(origin)
                    choice=ask_churchtools_song_save(self,w,in_plan=row is not None)
                    if choice is None:return
                    remote,save_to_library=choice
                    if save_to_library and not confirm_library_save(self,result,w):return
                    if remote:
                        from churchtools_client import ChurchTools
                        from download_confirmation import approval_for
                        from churchtools_connection import load_connection
                        from churchtools_writeback import replace_song_file,save_song_file
                        import threading,queue
                        address=getattr(self,'churchtools_url','')
                        token=getattr(self,'churchtools_token','')
                        if not address or not token:address,token=load_connection(self.data_home,self.cfg.get('churchtools_url',''))
                        client=ChurchTools(address,token,confirm_download=approval_for(self,w))
                        pending=bool(original.get('churchtools_pending'))
                        if not origin.get('arrangement_id') and not pending:raise ValueError('Originaldatei nicht eindeutig zugeordnet. Bitte das Lied erneut aus ChurchTools laden.')
                        busy[0]=True;save_button.configure(state='disabled');cancel_button.configure(state='disabled')
                        w.protocol('WM_DELETE_WINDOW',lambda:None)
                        w.bind('<Escape>',lambda e:'break')
                        progress.set('ChurchTools-Datei wird geprüft und hochgeladen …')
                        q=queue.Queue()
                        def worker():
                            try:q.put((True,save_song_file(client,origin,result,self.data_home/'churchtools-backups',assignment=True) if pending else replace_song_file(client,origin,original,result,self.data_home/'churchtools-backups')))
                            except Exception as exc:q.put((False,exc))
                        def poll():
                            try:ok,value=q.get_nowait()
                            except queue.Empty:w.after(100,poll);return
                            busy[0]=False;save_button.configure(state='normal');cancel_button.configure(state='normal')
                            w.protocol('WM_DELETE_WINDOW',w.destroy);w.bind('<Escape>',lambda e:w.destroy());progress.set('')
                            if not ok:
                                from urllib.error import HTTPError
                                detail=f'HTTP {value.code} – Schreibrechte oder Upload-Beschränkung prüfen.' if isinstance(value,HTTPError) else str(value)
                                mb.showerror('ChurchTools-Upload nicht bestätigt',detail+'\n\nDie lokalen Änderungen sind noch im Editor. Du kannst sie mit „Nur temporär speichern“ lokal übernehmen. Bitte den Zustand in ChurchTools prüfen, bevor du den Upload wiederholst.',parent=w)
                                return
                            result['churchtools_origin']=value;result.pop('churchtools_pending',None)
                            try:commit_local(result,save_to_library=save_to_library,remote=True)
                            except Exception as exc:mb.showerror('Lokal speichern','ChurchTools wurde aktualisiert, aber das lokale Speichern ist fehlgeschlagen: '+str(exc),parent=w)
                        threading.Thread(target=worker,daemon=True,name='worship-ct-writeback').start();w.after(100,poll)
                        return
                    commit_local(result) # temporary: never write to either library
                    return
                save_to_library=save_library.get()
                if save_to_library and not confirm_library_save(self,result,w):return
                commit_local(result,save_to_library=save_to_library)
            except Exception as e:mb.showerror('Lied bearbeiten',str(e),parent=w)
        progress=tk.StringVar(master=w)
        ttk.Label(root,textvariable=progress,style='DialogMuted.TLabel').pack(anchor='w')
        cancel_button=ttk.Button(foot,text='Abbrechen',command=w.destroy);cancel_button.pack(side='right',padx=5)
        save_button=ttk.Button(foot,text='Änderungen speichern',command=save,style='Accent.TButton');save_button.pack(side='right')

    def heading_dialog(self,row=None,before=None):
        w=self.dialog_window('Überschrift bearbeiten' if row else 'Überschrift hinzufügen','Ablaufgruppe gestalten und optional auf dem Beamer anzeigen.');w.grab_set()
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        original=row or {};title=tk.StringVar(value=original.get('title',''))
        bg=tk.StringVar(value=safe_color(original.get('heading_bg'),'#E7D1B9'))
        fg=tk.StringVar(value=safe_color(original.get('heading_fg'),'#51352A'))
        project=tk.BooleanVar(value=original.get('project',False))
        size=tk.IntVar(value=original.get('heading_size',56))
        ttk.Label(f,text='ÜBERSCHRIFT',style='DialogSection.TLabel').pack(anchor='w')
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
        font_size_dropdown(line,size,18,120,width=6).pack(side='right')
        def save():
            try:
                t=title.get().strip();n=size.get()
                if not t:raise ValueError('Bitte Überschrift eingeben.')
                if not 18<=n<=120:raise ValueError('Schriftgröße: 18–120.')
                value=dict(original,kind='heading',title=t,heading_bg=bg.get(),heading_fg=fg.get(),project=project.get(),heading_size=n)
                # New headings inherit configured output defaults when projected.
                self.record_undo(('Überschrift bearbeitet: ' if row is not None else 'Überschrift hinzugefügt: ')+t)
                if row is not None:i=next(i for i,x in enumerate(self.rows) if x is row);self.rows[i]=value
                else:
                    i=next((i for i,x in enumerate(self.rows) if x is before),len(self.rows));self.rows.insert(i,value)
                self.refresh(i);w.destroy()
            except Exception as e:mb.showerror('Überschrift',str(e),parent=w)
        buttons=ttk.Frame(f);buttons.pack(fill='x',pady=(12,0))
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Speichern',command=save,style='Accent.TButton').pack(side='right')

    def section_color_settings(self):
        w=self.dialog_window('Farben der Liedabschnitte','Individuelle Farbmarkierungen für die Folienkacheln.');w.grab_set()
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='FARBPALETTE',style='DialogSection.TLabel').pack(anchor='w')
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
        bottom=ttk.Frame(f);bottom.pack(fill='x',pady=(26,0))
        ttk.Button(bottom,text='Standardfarben zurücksetzen',command=reset).pack(side='left')
        ttk.Button(bottom,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(bottom,text='Speichern',command=save,style='Accent.TButton').pack(side='right')
