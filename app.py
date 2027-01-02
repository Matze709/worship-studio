"""Worship Studio 0.17.52 preview. Independent offline desktop implementation."""
from temporary_storage import working_home
# PyInstaller reuses the app executable for multiprocessing workers and the
# resource tracker. Divert those invocations before importing Tk or any
# dependency that could start another process (including Whisper).
if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()

import tkinter as tk
from font_size_controls import font_size_dropdown
from tkinter import ttk, filedialog as fd, messagebox as mb, simpledialog as sd
import json, re, sqlite3, sys, os, time, xml.etree.ElementTree as ET
from pathlib import Path
from importer import import_path, song, section_key, missing_songs, normalize_song_sections, normalize_plan_songs, section_pages
from plan_groups import insertion_index, move_entry, drag_entry
from camera_tools import camera_source
from combination_tools import combination_parts, combination_slides, migrate_combinations, release_combination
from presentation_import import presentation_pages
from template_tools import template_pages, template_slides
from song_folder import init_folder_index, scan_folder, library_entries, recover_missing_songs
from display_tools import list_displays, resolve_outputs, resolve_live_outputs, live_output_notice, place_display, mac_online_display_ids
from shortcuts import load_shortcuts, install_shortcuts
from presenter import GlobalPresenter
from native_powerpoint import native_slides
from native_powerpoint_ui import NativePowerPointUI
from output_ownership import OutputOwnership
from audio_playback_tools import AudioPlaybackTools,is_audio,playback_track
from output_profiles import load_outputs, selected_outputs, output_names, output_hint, save_selection, background_mode, apply_output_background, background_direction, TEXT_KINDS
from image_direction_tools import direction_enabled, direction_content, direction_active_outputs, output_mode, OUTPUT_MODES, save_direction, song_background_path
from bible_import import read_bible_xml, export_translation, save_translation, installed_versions, default_version, churchtools_default_version, rename_translation, delete_translation, resolve_version, normalize_plan_versions, translation_catalog, BIBLE_VERSE_RANGE
from studio_ui import StudioUI, SlideSurface, slide_heading, format_timer, KINDS
from editing_tools import safe_color, bind_context, popup, contrast
from settings_store import load_settings,save_settings,SettingsError
from countdown_layout import countdown_layout, countdown_image

HOME=Path.home()/'.worship-studio'
BOOKS='1. Mose|2. Mose|3. Mose|4. Mose|5. Mose|Josua|Richter|Rut|1. Samuel|2. Samuel|1. Könige|2. Könige|1. Chronik|2. Chronik|Esra|Nehemia|Ester|Hiob|Psalm|Sprüche|Prediger|Hohelied|Jesaja|Jeremia|Klagelieder|Hesekiel|Daniel|Hosea|Joel|Amos|Obadja|Jona|Micha|Nahum|Habakuk|Zefanja|Haggai|Sacharja|Maleachi|Matthäus|Markus|Lukas|Johannes|Apostelgeschichte|Römer|1. Korinther|2. Korinther|Galater|Epheser|Philipper|Kolosser|1. Thessalonicher|2. Thessalonicher|1. Timotheus|2. Timotheus|Titus|Philemon|Hebräer|Jakobus|1. Petrus|2. Petrus|1. Johannes|2. Johannes|3. Johannes|Judas|Offenbarung'.split('|')
ALIASES={x.casefold():i+1 for i,x in enumerate(BOOKS)}
ALIASES.update({'joh':43,'röm':45,'römerbrief':45,'roemerbrief':45,'ps':19,'psalmen':19,'mt':40,'mk':41,'lk':42})
THEMES={'Dunkel':['#101820','#ffffff'],'Hell':['#f3eee4','#242424'],'Blau':['#193b62','#ffffff'],'Grün':['#16483e','#ffffff'],'Violett':['#211938','#ffffff'],'Mitternacht':['#0e1223','#f7f5ff'],'Editorial':['#eee8df','#292536'],'Studio':['#122A35','#F7FBFA'],'Küstenlicht':['#E9F1EF','#173A40'],'Sandstein':['#E8DFD2','#382D26']}
OUTPUTS=('Beamer','Stage','Zusatz')
CT_IMPORT_FLAGS=('churchtools_import_sermon','churchtools_import_files','churchtools_import_weekly')

def churchtools_import_preferences(cfg,db,current):
    return (*[cfg.get(key,True) is not False for key in CT_IMPORT_FLAGS],
            churchtools_default_version(db,cfg.get('churchtools_bible_version'),current))
def paste(raw):
    lines=raw.strip().splitlines()
    if not lines: raise ValueError('Bitte Liedtext einfügen.')
    meta={'Title':lines[0].strip()}; sections=[]
    keys={'titel':'Title','text':'Author','autor':'Author','musik':'Composer','komponist':'Composer','ccli':'CCLI','ccli-nummer':'CCLI','copyright':'Copyright','verlag':'Publisher','reihenfolge':'VerseOrder'}
    for l in lines[1:]:
        l=l.strip()
        m=re.match(r'^(Titel|Text|Autor|Musik|Komponist|CCLI(?:-Nummer)?|Copyright|Verlag|Reihenfolge)\s*:\s*(.*)$',l,re.I)
        if m: meta[keys[m[1].casefold()]]=m[2]; continue
        if re.fullmatch(r'(Vers|Verse|Strophe|Refrain|Chorus|Bridge|Pre-Chorus|Intro|Outro|Zwischenspiel)(?:\s*\d+)?(?:\s+[-–—]\s+[^,]+|\s+\((?:Teil|Variante) \d+\))?\s*:?',l,re.I):
            if sections:
                previous=sections[-1]['text'].splitlines()
                if previous and previous[-1].strip() in ('--','---'):sections[-1]['text']='\n'.join(previous[:-1])
            sections.append({'label':l.rstrip(':'),'text':''}); continue
        if not l: continue
        if not sections: sections.append({'label':'Vers 1','text':''})
        sections[-1]['text']+=('\n' if sections[-1]['text'] else '')+l
    if not sections: raise ValueError('Kein Liedtext erkannt.')
    return normalize_song_sections({'metadata':meta,'sections':sections,'order':[x.strip() for x in meta['VerseOrder'].split(',')] if meta.get('VerseOrder') else [x['label'] for x in sections]})
def parse_new_song(metadata,lyrics):
    """Combine the explicit metadata fields with the existing lyric parser."""
    fields={k:str(v).strip() for k,v in metadata.items()}
    title=fields.get('Title','')
    if not title:raise ValueError('Bitte einen Liedtitel eingeben.')
    if not lyrics.strip():raise ValueError('Bitte Liedtext eingeben.')
    result=paste(title+'\n'+lyrics)
    # Explicit non-empty inputs override optional inline metadata; retain
    # recognized inline fields when the corresponding input was left blank.
    result['metadata'].update({k:v for k,v in fields.items() if v})
    if not any(part['text'].strip() for part in result['sections']):
        raise ValueError('Bitte Liedtext eingeben.')
    return result

def bible_initial(ref,version):
    part=ref.split(';')[0].strip()
    m=re.fullmatch(r'(.+?)\s+(\d+)'+BIBLE_VERSE_RANGE+r'(?:\s*\(([^)]+)\))?',part)
    if not m or m[1].casefold() not in ALIASES:return None
    return (ALIASES[m[1].casefold()],int(m[2]),int(m[3] or 1),int(m[4] or m[3] or 999),m[5] or version)

def change_bible_version(ref,version):
    version=version.strip()
    if not version or any(c in version for c in '();'):raise ValueError('Ungültige Übersetzung.')
    parts=[re.sub(r'\s*\([^()]+\)\s*$','',part.strip()) for part in ref.split(';')]
    if not all(parts):raise ValueError('Ungültige Bibelstelle.')
    return '; '.join(part+' ('+version+')' for part in parts)

def bible(db,ref,version):
    result=[]
    for part in ref.split(';'):
        m=re.fullmatch(r'(.+?)\s+(\d+)'+BIBLE_VERSE_RANGE+r'(?:\s*\(([^)]+)\))?',part.strip())
        if not m or m[1].casefold() not in ALIASES: raise ValueError('Bibelstelle nicht erkannt: '+part)
        v=resolve_version(db,m[5] or version); b=ALIASES[m[1].casefold()]; c=int(m[2]); a=int(m[3] or 1); z=int(m[4] or m[3] or 999)
        if z<a or z-a>1000: raise ValueError('Ungültiger Versbereich')
        rows=db.execute('SELECT verse,text FROM verses WHERE version=? AND book=? AND chapter=? AND verse BETWEEN ? AND ? ORDER BY verse',(v,b,c,a,z)).fetchall()
        if not rows or (m[3] and [r[0] for r in rows]!=list(range(a,z+1))): raise ValueError('Bibeltext fehlt: '+part+' / '+v)
        result.extend((f'{BOOKS[b-1]} {c},{n} · {v}',f'{n}  {t}') for n,t in rows)
    return result
def load_json(p,default):
    try:return json.loads(p.read_text(encoding='utf8'))
    except (OSError,ValueError):return default
def atomic(p,data):
    q=p.with_suffix('.tmp'); q.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8'); q.replace(p)
class App(AudioPlaybackTools, NativePowerPointUI, OutputOwnership, StudioUI):
    data_home=HOME
    bible_books=tuple(BOOKS)
    theme_names=tuple(THEMES)
    theme_colors=THEMES
    section_key=staticmethod(section_key)
    def resolve_bible(self,ref):return bible(self.db,ref,self.version.get())
    def bible_editor_initial(self,ref):
        initial=bible_initial(ref,self.version.get())
        return (*initial[:4],resolve_version(self.db,initial[4])) if initial else None
    def edit_bible_passage(self,row):self.bible_browser(BOOKS,row=row)
    def update_bible_editor(self,row=None,force=False):
        if row is not None and row.get('kind')!='bible_reference':row=None
        if not force and getattr(self,'bible_editor_row',None) is row:return
        self.bible_editor_row=row
        for child in self.bible_editor_panel.winfo_children():child.destroy()
        if row is None:self.bible_editor_dock.hide();return
        self.bible_editor_dock.show(before=self.bible_editor_footer)
        if ';' in row['reference'] or self.bible_editor_initial(row['reference']) is None:
            ttk.Button(self.bible_editor_panel,text='Gesamte Bibelstelle bearbeiten …',command=lambda:self.edit_bible_reference_text(row)).pack(anchor='w')
        else:self.bible_browser(BOOKS,row=row,parent=self.bible_editor_panel)
        self.bible_editor_dock.after_idle(self.bible_editor_dock.resize_to_fit)
    def edit_bible_reference_text(self,row):
        ref=self.dialog_input('Bibelstelle bearbeiten','Buch, Kapitel, Verse und Übersetzung',initial=row['reference'],validate=lambda value:(self.resolve_bible(value),value)[1])
        if ref:self.replace_bible_passage(row,ref)
    def replace_bible_passage(self,row,ref):
        import copy
        i=next((i for i,r in enumerate(self.rows) if r is row),None)
        if i is None or row.get('kind')!='bible_reference':raise ValueError('Bibelposition nicht mehr vorhanden.')
        self.resolve_bible(ref)
        self.record_undo('Bibelstelle geändert: '+row.get('title',''))
        self.rows[i]=dict(row,reference=ref,title=ref)
        self.refresh(i)
        self.status.set('Bibelstelle angepasst · Live-Ausgabe unverändert')
    def change_row_bible_version(self,row,version):
        import copy
        i=next((i for i,r in enumerate(self.rows) if r is row),None)
        if i is None or row.get('kind')!='bible_reference':raise ValueError('Bibelposition nicht mehr vorhanden.')
        if version not in installed_versions(self.db):raise ValueError('Übersetzung nicht installiert.')
        ref=change_bible_version(row['reference'],version)
        slides=self.resolve_bible(ref)
        # Whole chapters may differ in verse numbering. Refuse a changed verse set.
        try:old=self.resolve_bible(row['reference'])
        except ValueError:old=None
        if old is not None and [h.rsplit(' · ',1)[0] for h,_ in old]!=[h.rsplit(' · ',1)[0] for h,_ in slides]:
            raise ValueError('Die Übersetzung hat einen abweichenden Versumfang. Die Bibelstelle bleibt unverändert.')
        selected=self.parts.curselection() if self.idx()==i else ()
        self.record_undo('Bibelübersetzung geändert: '+row.get('title',''))
        self.rows[i]=dict(row,reference=ref,title=ref)
        self.refresh(i)
        if selected and selected[0]<len(self.slides):
            self.parts.selection_clear(0,'end');self.parts.selection_set(selected[0]);self.preview_slide()
        self.status.set('Übersetzung gewechselt · Live-Ausgabe unverändert')
    def bible_version_menu(self,row):
        versions=installed_versions(self.db)
        w=self.dialog_window('Übersetzung wechseln',row.get('reference',''),(560,400))
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        ttk.Label(f,text='BIBELÜBERSETZUNG',style='DialogSection.TLabel').pack(anchor='w')
        current=re.search(r'\(([^()]+)\)\s*$',row['reference'])
        choice=tk.StringVar(master=w,value=current[1] if current else self.version.get())
        combo=ttk.Combobox(f,textvariable=choice,values=versions,state='readonly');combo.pack(fill='x',pady=8)
        if choice.get() not in versions:choice.set(versions[0] if versions else '')
        ttk.Label(f,text='Buch, Kapitel und Verse bleiben unverändert. Nur der Text dieser Position wird ausgetauscht.',wraplength=460).pack(anchor='w',pady=8)
        error=tk.StringVar(master=w)
        ttk.Label(f,textvariable=error,foreground=self.ui_palette['red'],wraplength=460).pack(anchor='w')
        def save():
            try:self.change_row_bible_version(row,choice.get())
            except ValueError as exc:error.set(str(exc));return
            w.destroy()
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=6)
        ttk.Button(buttons,text='Übernehmen',style='Accent.TButton',command=save,state='normal' if versions else 'disabled').pack(side='right')
        if not versions:error.set('Keine Bibelübersetzungen installiert.')
    def __init__(self,r):
        self.r=r; self.close_pending=False; self.display_watch_job=None; HOME.mkdir(exist_ok=True)
        self.cfg,recovered_settings=load_settings(HOME/'settings.json')
        self.countdown_preview_job=None;self.startup_jobs=[];self.reopen_job=None
        self.db=sqlite3.connect(HOME/'library.sqlite')
        self.db.executescript('CREATE TABLE IF NOT EXISTS songs(title TEXT PRIMARY KEY,data TEXT); CREATE TABLE IF NOT EXISTS verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse));')
        init_folder_index(self.db)
        from temporary_storage import prepare_workspace,read_recovery,cleanup,startup_cleanup_review
        self.temporary_home=prepare_workspace(HOME)
        storage_warning=''
        review_needed=not self.cfg.get('initial_cleanup_reviewed') or bool(self.cfg.get('temporary_cleanup_pending'))
        try:
            self.rows=read_recovery(self.temporary_home,self.cfg)
            cleanup(self.temporary_home,self.cfg,self.rows)
            removed=startup_cleanup_review(self.temporary_home,self.cfg,self.rows,self.r)
            if removed:storage_warning=f'{removed} temporäre Altbestände entfernt.'
        except (OSError,ValueError) as exc:
            self.rows=load_json(self.temporary_home/'autosave.json',[])
            if not isinstance(self.rows,list):self.rows=[]
            storage_warning='Temporäre Dateien konnten nicht vollständig bereinigt werden: '+str(exc)
        migrate_combinations(self.rows); normalize_plan_versions(self.db,self.rows); self.slides=[]; self.windows={}; self.cam=None; self.cam_stop=None; self.job=None; self.images={}; self.combo_session=None; self.media_playback=None; self.media_outputs=[]; self.audio_session=None; self.audio_owner=None; self.audio_track=None; self.audio_selected=None
        r.title('Worship Studio 0.17.52 – Testversion')
        self.version=tk.StringVar(value=default_version(self.db,self.cfg.get('version',''))); self.theme=tk.StringVar(value='Dunkel'); self.status=tk.StringVar(value='Bereit')
        self.output_profiles=load_outputs(self.cfg)
        self.targets={p['id']:tk.BooleanVar(value=p['default']) for p in self.output_profiles}
        self.headers={n:tk.BooleanVar(value=self.cfg.get('headers',{}).get(n,n=='Stage')) for n in self.targets}
        self.font=tk.StringVar(value=self.cfg.get('font','Arial'));self.size=tk.IntVar(value=self.cfg.get('size',48))
        self.bg=tk.StringVar(value=self.cfg.get('bg','#101820'));self.fg=tk.StringVar(value=self.cfg.get('fg','#ffffff'))
        self.geometry={n:tk.StringVar(value=self.cfg.get('geometry',{}).get(n,'960x540+0+0')) for n in self.targets}
        self.shortcuts=load_shortcuts(self.cfg)
        from preview_images import PreviewImages
        self._preview_images=PreviewImages(r)
        self.build_ui()
        install_shortcuts(self)
        self.global_presenter=GlobalPresenter(self)
        if self.cfg.get("global_presenter"):
            try:self.global_presenter.start()
            except Exception as exc:self.status.set(str(exc))
        r.protocol('WM_DELETE_WINDOW',self.close)
        if sys.platform=='darwin':
            r.createcommand('tk::mac::Quit',self.close)
            r.createcommand('tk::mac::ReopenApplication',self.reopen_application)
            r.bind('<Command-q>',self.request_close)
        else:
            r.bind('<Control-q>',self.request_close)
        self.refresh()
        if storage_warning:self.status.set(storage_warning)
        if review_needed and self.cfg.get('initial_cleanup_reviewed'):
            try:self.prefs()
            except OSError:pass
        self.r.bind_all('<Control-Shift-F12>',self.close_all_outputs)
        self.r.bind_all('<Command-Shift-F12>',self.close_all_outputs) if sys.platform=='darwin' else None
        self.display_watch_job=self.r.after(500,self.watch_displays)
        self.countdown_preview_job=self.r.after(200,self.refresh_countdown_preview)
        if self.cfg.get('song_folder'):self.queue_startup_job(self.refresh_song_folder)
        self.queue_startup_job(self.open_startup_outputs)
        if len(sys.argv)>1 and Path(sys.argv[1]).is_file():self.open_path(sys.argv[1])
        if recovered_settings:
            try:
                self.prefs()
                mb.showwarning('Einstellungen wiederhergestellt','Die letzte gültige Sicherung der Einstellungen wurde wiederhergestellt.',parent=self.r)
            except OSError as exc:
                mb.showwarning('Einstellungen aus Sicherung geladen','Die Sicherung wurde geladen, konnte aber noch nicht zurückgespeichert werden: '+str(exc),parent=self.r)
    def queue_startup_job(self,callback):
        def run():
            self.startup_jobs.remove(job)
            callback()
        job=self.r.after_idle(run)
        self.startup_jobs.append(job)

    def reopen_application(self):
        """Aqua Tk calls this on Dock re-open; never touch presentation windows."""
        if not self.close_pending and getattr(self,'reopen_job',None) is None:
            self.reopen_job=self.r.after_idle(self.restore_main_window)

    def restore_main_window(self):
        self.reopen_job=None
        if self.close_pending or not self.r.winfo_exists():return
        if self.r.state() in ('iconic','withdrawn'):self.r.deiconify()
        self.r.lift()
        self.r.focus_force()

    def guarded(self,fn):
        try:return fn()
        except Exception as e:mb.showerror('Worship Studio',str(e),parent=self.r)
    def autosave(self):atomic(working_home(self)/'autosave.json',self.rows)
    def prefs(self):
        # Keep settings unknown to this release instead of dropping them on
        # the next save. Runtime Tk variables still supply their current values.
        snapshot=dict(self.cfg)
        snapshot.update({'churchtools_url':self.cfg.get('churchtools_url',''),'appearance':self.cfg.get('appearance','light'),'presentation_theme':self.cfg.get('presentation_theme','Studio'),'song_folder':self.cfg.get('song_folder',''),'display_assignments':self.cfg.get('display_assignments',{}),'shortcuts':self.shortcuts,'global_presenter':bool(self.cfg.get('global_presenter',False)),'output_profiles':self.output_profiles,'output_layouts':self.cfg.get('output_layouts',{}),'next_slide_layout':self.cfg.get('next_slide_layout',{}),'song_settings':self.cfg.get('song_settings',{}),'output_screen_sizes':self.cfg.get('output_screen_sizes',{}),'tile_size':self.cfg.get('tile_size','Kompakt'),'section_colors':self.cfg.get('section_colors',{}),'templates':self.cfg.get('templates',{}),'version':self.version.get(),'headers':{n:v.get() for n,v in self.headers.items()},'geometry':{n:v.get() for n,v in self.geometry.items()},'behavior':'Schwarz','font':self.font.get(),'size':self.size.get(),'bg':self.bg.get(),'fg':self.fg.get()})
        layout=snapshot.get('workspace_layout',{})
        layout=dict(layout) if isinstance(layout,dict) else {}
        if self.r.winfo_ismapped():
            state=self.r.state()
            if state in ('normal','zoomed'):
                layout['maximized']=state=='zoomed'
                if state=='normal' and self.r.winfo_width()>100 and self.r.winfo_height()>100:
                    layout['size']=[self.r.winfo_width(),self.r.winfo_height()]
                pane=getattr(self,'workspace_panes',None)
                if pane is not None and pane.winfo_width()>300:
                    try:
                        positions=[pane.sashpos(i)/pane.winfo_width() for i in (0,1)]
                        if .05<positions[0]<positions[1]<.95:layout['sashes']=positions
                    except tk.TclError:pass
        if layout:snapshot['workspace_layout']=layout
        save_settings(HOME/'settings.json',snapshot)
        self.cfg.update(snapshot)
    def idx(self):return self.list.curselection()[0] if self.list.curselection() else None
    def refresh(self,i=None):
        normalize_plan_songs(self.rows)
        self.list.delete(0,'end')
        for n,row in enumerate(self.rows):
            marker='! ' if row.get('warning') else ''
            self.list.insert('end',f"{n+1:02d}  {marker}{KINDS.get(row.get('kind'),'—')}  ·  {row.get('title','')}")
        self.plan_count.set(f'{len(self.rows)} Positionen')
        self.autosave()
        if i is not None and 0<=i<len(self.rows):self.list.selection_set(i);self.list.see(i)
        self.select()
    def append(self,row):
        import copy
        self.record_undo('Position hinzugefügt: '+row.get('title',''))
        i=insertion_index(self.rows,self.idx());self.rows.insert(i,row);self.refresh(i)
        from media_library import queue_recent_media
        queue_recent_media(self,row)
    def import_dropped_files(self,paths,slot):
        import threading,queue
        from file_drop import prepare_dropped_files
        from presentation_import import choose_file_modes,selected_presentation_importer
        from media_library import import_medium,media_row
        if getattr(self,'file_drop_busy',False):return
        modes=choose_file_modes(self.r,paths)
        if modes is None:return
        import_presentation=selected_presentation_importer(modes)
        def catalog_presentation(path,home):
            return media_row(import_medium(path,home,self.import_image,import_presentation))
        plan=self.rows
        before=plan[slot-1] if slot>0 else None
        after=plan[slot] if slot<len(plan) else None
        self.file_drop_busy=True
        self.status.set('Dateien werden importiert …')
        result=queue.Queue()
        def work():
            try:result.put((True,prepare_dropped_files(paths,self.import_image,catalog_presentation,song,working_home(self))))
            except Exception as exc:result.put((False,str(exc)))
        def finish():
            try:ok,value=result.get_nowait()
            except queue.Empty:self.r.after(100,finish);return
            self.file_drop_busy=False
            if not ok:
                self.status.set('Dateiimport fehlgeschlagen')
                mb.showerror('Dateiimport',value,parent=self.r);return
            rows,warnings=value
            if rows:
                if self.rows is not plan:
                    if not mb.askyesno('Dateiimport','Der Ablauf wurde gewechselt. Dateien am Ende des aktuellen Ablaufs einfügen?',parent=self.r):return
                    pos=len(self.rows)
                else:
                    pos=next((i for i,row in enumerate(self.rows) if row is after),None)
                    if pos is None:
                        pos=next((i+1 for i,row in enumerate(self.rows) if row is before),None)
                    if pos is None:pos=min(slot,len(self.rows))
                self.record_undo(f'{len(rows)} Datei(en) per Drag-and-drop hinzugefügt')
                self.rows[pos:pos]=rows
                self.refresh(pos)
                from media_library import queue_recent_media
                for row in rows:queue_recent_media(self,row)
                self.status.set(f'{len(rows)} Datei(en) hinzugefügt')
            else:self.status.set('Keine Datei hinzugefügt')
            if warnings:mb.showwarning('Dateiimport','\n'.join(warnings),parent=self.r)
        threading.Thread(target=work,daemon=True,name='worship-file-drop').start()
        self.r.after(100,lambda:self.guarded(finish))

    def save_churchtools_bible_version(self,name):
        if name not in installed_versions(self.db):raise ValueError('Bitte eine installierte Bibelübersetzung auswählen.')
        old=dict(self.cfg)
        self.cfg['churchtools_bible_version']=name
        try:self.prefs()
        except Exception:
            self.cfg.clear();self.cfg.update(old)
            raise

    def churchtools_settings(self):
        from churchtools_client import ChurchTools
        from download_confirmation import approval_for
        import threading, queue, re
        w=self.dialog_window('ChurchTools-Verbindung','Gemeinde und Zugangsdaten verwalten.',(660,440))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Button(f,text='Schließen',command=w.destroy).pack(side='bottom',anchor='e',pady=(12,0))
        from churchtools_connection import load_connection,save_connection
        saved_url=self.cfg.get('churchtools_url','')
        saved_token='';storage_error=False
        try:saved_url,saved_token=load_connection(HOME,saved_url)
        except Exception:storage_error=True
        retained_name=(getattr(self,'churchtools_url','') or saved_url).removeprefix('https://').removesuffix('/api').rstrip('/').removesuffix('.church.tools')
        retained_token=getattr(self,'churchtools_token','') or saved_token
        url=tk.StringVar(master=w,value=retained_name)
        # Keep the actual credential out of the Tk entry. The single star
        # only indicates that we already have a token for this instance.
        token=tk.StringVar(master=w,value='*' if retained_token else '')
        ttk.Label(f,text='Gemeinde').pack(anchor='w')
        address=ttk.Frame(f);address.pack(fill='x')
        ttk.Label(address,text='https://').pack(side='left')
        url_entry=ttk.Entry(address,textvariable=url);url_entry.pack(side='left',fill='x',expand=True)
        ttk.Label(address,text='.church.tools').pack(side='left')
        ttk.Label(f,text='Login-Token').pack(anchor='w')
        token_entry=ttk.Entry(f,textvariable=token,show='*');token_entry.pack(fill='x')
        def begin_token_edit(event=None):
            if retained_token and token.get()=='*':token.set('')
        def finish_token_edit(event=None):
            if retained_token and not token.get().strip():token.set('*')
        token_entry.bind('<FocusIn>',begin_token_edit)
        token_entry.bind('<FocusOut>',finish_token_edit)
        ttk.Label(f,text='* = Token vorhanden. Zum Ändern einen neuen Token eingeben.',style='DialogMuted.TLabel',wraplength=550).pack(anchor='w',pady=(3,0))
        ttk.Label(f,text='Gemeinde und Token bleiben bei Programmupdates automatisch erhalten.',wraplength=550,style='DialogMuted.TLabel').pack(anchor='w',pady=6)
        info=tk.StringVar(master=w,value='Bisheriger Token konnte nicht geladen werden. Bitte bei Bedarf einmal neu eingeben.' if storage_error else ('Verbindung gespeichert' if retained_token else 'Verbindung herstellen'))
        ttk.Label(f,textvariable=info,wraplength=550).pack(anchor='w',pady=8)
        def save():
            nonlocal retained_name,retained_token
            name=url.get().strip().lower()
            if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',name):
                info.set('Bitte nur die Gemeinde-Subdomain eingeben.');return
            entered=token.get().strip()
            if entered in ('','*'):
                if not retained_token or name!=retained_name.strip().lower():
                    info.set('Bitte einen Login-Token für diese Gemeinde eingeben.');return
                entered=retained_token
            try:client=ChurchTools('https://'+name+'.church.tools',entered,confirm_download=approval_for(self,w))
            except ValueError as exc:info.set(str(exc));return
            button.configure(state='disabled');url_entry.configure(state='disabled');token_entry.configure(state='disabled');info.set('Verbindung wird geprüft …')
            q=queue.Queue()
            def worker():
                try:q.put((True,len(client.events())))
                except Exception as exc:q.put((False,str(exc)))
            def poll():
                nonlocal retained_name,retained_token
                if not w.winfo_exists():return
                try:ok,value=q.get_nowait()
                except queue.Empty:w.after(100,poll);return
                button.configure(state='normal');url_entry.configure(state='normal');token_entry.configure(state='normal')
                if not ok:info.set('Verbindung fehlgeschlagen: '+value);return
                self.churchtools_url=client.base;self.churchtools_token=client.token
                try:
                    save_connection(HOME,client.base,client.token)
                    self.cfg['churchtools_url']=client.base
                    self.prefs()
                except Exception as exc:
                    info.set(f'Verbunden · {value} Veranstaltungen · Speicherung fehlgeschlagen ({type(exc).__name__}).')
                    return
                retained_name=name;retained_token=client.token;token.set('*')
                info.set(f'Verbunden · {value} Veranstaltungen · dauerhaft gespeichert')
            threading.Thread(target=worker,daemon=True).start();w.after(100,poll)
        button=ttk.Button(f,text='Verbindung testen & speichern',command=save,style='Accent.TButton')
        button.pack(fill='x',pady=8)

    def save_churchtools_import_preferences(self,sermon,files,weekly,translation):
        versions=installed_versions(self.db)
        if (versions or translation) and translation not in versions:
            raise ValueError('Bitte eine installierte Bibelübersetzung auswählen.')
        old=dict(self.cfg)
        self.cfg.update(zip(CT_IMPORT_FLAGS,map(bool,(sermon,files,weekly))))
        if translation:self.cfg['churchtools_bible_version']=translation
        try:self.prefs()
        except Exception:
            self.cfg.clear();self.cfg.update(old)
            raise

    def churchtools_import_settings(self,parent=None):
        w=self.dialog_window('ChurchTools-Import','Festlegen, welche Inhalte beim Ablaufimport übernommen werden.',(700,470),parent=parent)
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        sermon,files,weekly,default=churchtools_import_preferences(self.cfg,self.db,self.version.get())
        include_sermon=tk.BooleanVar(master=w,value=sermon)
        include_files=tk.BooleanVar(master=w,value=files)
        include_weekly=tk.BooleanVar(master=w,value=weekly)
        versions=installed_versions(self.db)
        translation=tk.StringVar(master=w,value=default)
        ttk.Label(f,text='BIBELSTELLEN',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Checkbutton(f,text='Bibelstellen aus der Spalte Predigt übernehmen',variable=include_sermon).pack(anchor='w',pady=(8,8))
        ttk.Label(f,text='Standardübersetzung (nur ohne Angabe)').pack(anchor='w')
        ttk.Combobox(f,textvariable=translation,values=versions,state='readonly' if versions else 'disabled',width=52).pack(anchor='w',fill='x',pady=(4,4))
        ttk.Label(f,text='Eine in ChurchTools angegebene Übersetzung bleibt erhalten.' if versions else 'Bitte zuerst unter Einstellungen → Bibliothek → Bibelmodule eine Übersetzung installieren.',
                  style='DialogMuted.TLabel',wraplength=620,justify='left').pack(anchor='w')
        ttk.Separator(f).pack(fill='x',pady=12)
        ttk.Label(f,text='WEITERE INHALTE',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Checkbutton(f,text='Event-Anhänge mit importieren (am Ende des Ablaufs)',variable=include_files).pack(anchor='w',pady=(8,4))
        ttk.Checkbutton(f,text='Wochenplan aus ausgewählten CT-Kalendern erstellen (Sonntage)',variable=include_weekly).pack(anchor='w',pady=4)
        ttk.Label(f,text='Die Kalender kannst du separat unter Verbindungen → Wochenplan – Kalenderimport auswählen.',
                  style='DialogMuted.TLabel',wraplength=620,justify='left').pack(anchor='w',pady=(4,12))
        actions=ttk.Frame(f);actions.pack(side='bottom',fill='x')
        def save():
            self.save_churchtools_import_preferences(include_sermon.get(),include_files.get(),include_weekly.get(),translation.get())
            w.destroy()
        ttk.Button(actions,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(actions,text='Speichern',command=lambda:self.guarded(save),style='Accent.TButton').pack(side='right')

    def churchtools_dialog(self):
        from churchtools_client import ChurchTools, agenda_rows, import_agenda_files, attachment_metadata
        from download_confirmation import approval_for,clean
        from presentation_import import import_presentation,choose_presentation_mode
        from churchtools_agenda_info import AgendaInfoLoader
        from workspace_style import ellipsis,refresh_icon_image
        from PIL import ImageTk
        from tkinter import font as tkfont
        import threading, queue, copy
        from urllib.error import HTTPError
        w=self.dialog_window('ChurchTools Import','Veranstaltung auswählen und Ablauf lokal übernehmen.',(920,680))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        info=tk.StringVar(master=w,value='Verbindung wird hergestellt …')
        ttk.Label(f,textvariable=info).pack(anchor='w',pady=8)
        search=tk.StringVar(master=w)
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(4,8))
        ttk.Label(bar,text='Veranstaltungen suchen').pack(side='left',padx=(0,12))
        ttk.Entry(bar,textvariable=search).pack(side='left',fill='x',expand=True)
        table=ttk.Frame(f);table.pack(fill='both',expand=True)
        style=ttk.Style(w)
        bg=style.lookup('Treeview','fieldbackground') or '#f1f4f5'
        ink=style.lookup('Treeview','foreground') or '#172d38'
        muted=style.lookup('DialogMuted.TLabel','foreground') or ink
        accent=style.lookup('Treeview','background',('selected',)) or '#087f86'
        selected_ink=style.lookup('Treeview','foreground',('selected',)) or '#ffffff'
        edge=style.lookup('Treeview','bordercolor') or muted
        row_height=104;visible_rows=4
        name_font=tkfont.Font(root=w,font=('TkDefaultFont',17,'bold'))
        modified_font=tkfont.Font(root=w,font=('TkDefaultFont',11))
        listing=tk.Canvas(table,height=row_height*visible_rows,background=bg,highlightthickness=1,highlightbackground=edge,takefocus=True,yscrollincrement=row_height)
        scroll=ttk.Scrollbar(table,orient='vertical',command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');listing.pack(side='left',fill='x',expand=True)
        events=[];client=None;busy=False
        visible=[];selected=None
        agenda_labels={};agenda_loader=None
        def stop_agenda_lookup():
            nonlocal agenda_loader
            if agenda_loader is not None:agenda_loader.cancel();agenda_loader=None
        w.bind('<Destroy>',lambda e:stop_agenda_lookup() if e.widget is w else None,add='+')
        def paint():
            listing.delete('all')
            width=max(1,listing.winfo_width())
            for pos,(i,name,detail) in enumerate(visible):
                y=pos*row_height
                active=i==selected
                fg=selected_ink if active else ink
                sub=selected_ink if active else muted
                listing.create_rectangle(1,y,width-1,y+row_height,fill=accent if active else bg,outline='')
                listing.create_line(16,y+row_height-1,width-16,y+row_height-1,fill=edge)
                # Vector calendar icon, independent of emoji fonts.
                listing.create_rectangle(22,y+29,49,y+55,outline=sub,width=2)
                listing.create_line(22,y+36,49,y+36,fill=sub,width=2)
                for xx in (29,42):listing.create_line(xx,y+25,xx,y+33,fill=sub,width=2)
                for xx in (29,35,41):
                    for yy in (42,48):listing.create_oval(xx, y+yy,xx+2,y+yy+2,fill=sub,outline='')
                listing.create_text(68,y+23,text=ellipsis(name,name_font,max(40,width-125)),anchor='w',font=name_font,fill=fg)
                listing.create_text(68,y+52,text=detail,anchor='w',font=('TkDefaultFont',13),fill=sub)
                modified=agenda_labels.get(i,'Letzte Änderung wird geladen …')
                listing.create_text(68,y+79,text=ellipsis(modified,modified_font,max(40,width-84)),
                                    anchor='w',font=modified_font,fill=sub)
                if active:
                    listing.create_oval(width-43,y+33,width-21,y+55,fill=selected_ink,outline='')
                    listing.create_line(width-37,y+44,width-33,y+48,width-26,y+40,fill=accent,width=2)
            listing.configure(scrollregion=(0,0,width,max(row_height*visible_rows,len(visible)*row_height)))
        def choose(event):
            nonlocal selected
            pos=int(listing.canvasy(event.y)//row_height)
            if 0<=pos<len(visible):
                selected=visible[pos][0];listing.focus_set();paint()
        def move_selection(delta):
            nonlocal selected
            if not visible:return
            pos=next((p for p,v in enumerate(visible) if v[0]==selected),-1)
            pos=max(0,min(len(visible)-1,pos+delta))
            selected=visible[pos][0];paint()
            top=listing.canvasy(0)
            if pos*row_height<top or (pos+1)*row_height>top+row_height*visible_rows:
                listing.yview_moveto(max(0,pos-2)/max(visible_rows,len(visible)))
        def wheel(event):
            delta=event.delta
            if delta:listing.yview_scroll(-1 if delta>0 else 1,'units')
            return 'break'
        listing.bind('<Configure>',lambda event:paint())
        listing.bind('<Button-1>',choose)
        listing.bind('<MouseWheel>',wheel)
        listing.bind('<Button-4>',lambda event:listing.yview_scroll(-1,'units'))
        listing.bind('<Button-5>',lambda event:listing.yview_scroll(1,'units'))
        listing.bind('<Up>',lambda event:move_selection(-1))
        listing.bind('<Down>',lambda event:move_selection(1))
        def render_events(*args):
            nonlocal selected
            from datetime import datetime
            visible.clear();selected=None
            query=search.get().strip().casefold()
            for i,e in enumerate(events):
                name=str(e.get('name','Veranstaltung'))
                raw=str(e.get('startDate',''))
                try:
                    dt=datetime.fromisoformat(raw.replace('Z','+00:00')).astimezone()
                    day=('Mo','Di','Mi','Do','Fr','Sa','So')[dt.weekday()]+' · '+dt.strftime('%d.%m.%Y')
                    clock=dt.strftime('%H:%M')
                except ValueError:day=raw;clock=''
                if query and query not in (day+' '+clock+' '+name).casefold():continue
                visible.append((i,name,day+(' · '+clock+' Uhr' if clock else '')))
            listing.yview_moveto(0);paint()
            info.set(f'{len(visible)} von {len(events)} Veranstaltungen')
        search.trace_add('write',render_events)
        def background(work,done,missing_agenda=False):
            nonlocal busy
            if busy:return
            busy=True;refresh_button.state(['disabled']);info.set('ChurchTools wird abgefragt …')
            q=queue.Queue()
            def worker():
                try:q.put((True,work()))
                except Exception as exc:q.put((False,exc))
            def poll():
                nonlocal busy
                if not w.winfo_exists():return
                try:ok,value=q.get_nowait()
                except queue.Empty:w.after(100,poll);return
                busy=False;refresh_button.state(['!disabled'])
                if ok:self.guarded(lambda:done(value))
                elif missing_agenda and isinstance(value,HTTPError) and value.code==404:
                    info.set('Kein Ablaufplan vorhanden')
                    mb.showinfo('Kein Ablaufplan vorhanden','Für diese Veranstaltung wurde in ChurchTools noch kein Ablaufplan angelegt.\n\nBitte erstelle zunächst einen Ablaufplan in ChurchTools und versuche es anschließend erneut.',parent=w)
                else:info.set('ChurchTools: '+str(value))
            threading.Thread(target=worker,daemon=True).start();w.after(100,poll)
        def start_agenda_lookup():
            nonlocal agenda_loader
            loader=AgendaInfoLoader(client,events)
            agenda_loader=loader
            def poll():
                if agenda_loader is not loader or not w.winfo_exists():return
                changed=False
                while True:
                    try:index,label=loader.results.get_nowait()
                    except queue.Empty:break
                    agenda_labels[index]=label;changed=True
                if changed:paint()
                if len(agenda_labels)<loader.total:w.after(100,poll)
            poll()
        def connect():
            nonlocal client
            if busy:return
            try:
                from churchtools_connection import load_connection
                address=getattr(self,'churchtools_url','')
                secret=getattr(self,'churchtools_token','')
                if not address or not secret:
                    address,secret=load_connection(HOME,self.cfg.get('churchtools_url',''))
                if not address or not secret:
                    info.set('Bitte zuerst unter Einstellungen → ChurchTools verbinden.');return
                client=ChurchTools(address,secret,confirm_download=approval_for(self,w))
            except Exception as exc:info.set('ChurchTools: '+str(exc));return
            stop_agenda_lookup();agenda_labels.clear()
            events.clear();render_events()
            def loaded(data):
                events.extend(data)
                render_events()
                start_agenda_lookup()
            background(client.events,loaded)
        def take():
            if busy or selected is None or client is None:return
            event=events[selected]
            with_sermon,with_files,weekly_enabled,import_translation=churchtools_import_preferences(self.cfg,self.db,self.version.get())
            from churchtools_weekly import SETTINGS_KEY,event_local_date,imported_weekly_row
            try:event_date=event_local_date(event.get('startDate',''))
            except (ValueError,TypeError,OverflowError):event_date=None
            with_weekly=weekly_enabled and event_date is not None and event_date.weekday()==6
            calendar_settings=copy.deepcopy(self.cfg.get(SETTINGS_KEY))
            weekly_template=copy.deepcopy(self.cfg.get('templates',{}).get('weekly'))
            if import_translation and import_translation not in installed_versions(self.db):
                info.set('Bitte unter Einstellungen → Verbindungen → ChurchTools-Import eine installierte Standardübersetzung wählen.');return
            def loaded(data):
                sermon_warnings=[]
                if with_sermon and data.get('_sermon_warning'):sermon_warnings.append(data['_sermon_warning'])
                rows=agenda_rows(data,book_aliases=ALIASES,versions=translation_catalog(self.db),sermon_warnings=sermon_warnings,
                                 default_translation=import_translation,include_sermon=with_sermon)
                for row in rows:
                    if row.get('churchtools_origin'):row['churchtools_origin']['base']=client.base
                for row in rows:
                    if row.get('kind')=='bible_reference':
                        try:self.resolve_bible(row['reference'])
                        except ValueError:sermon_warnings.append('Bibelstelle nicht verfügbar: '+row['reference'])
                if sermon_warnings:mb.showwarning('Bibelstellen aus ChurchTools','\n'.join(dict.fromkeys(sermon_warnings)),parent=w)
                preview='\n'.join(r['title'] for r in rows[:20])
                if not mb.askyesno('Ablauf übernehmen',f'{len(rows)} Positionen ersetzen den aktuellen Ablauf.\n\n'+preview,parent=w):info.set('Import abgebrochen');return
                baseline=copy.deepcopy(self.rows)
                def finish(result):
                    attachments,warnings=result
                    if self.rows!=baseline and not mb.askyesno('Ablauf wurde geändert','Während des Imports wurde der Ablauf geändert. Trotzdem durch den ChurchTools-Ablauf ersetzen?',parent=w):
                        info.set('Import abgebrochen');return
                    has_weekly=any(item.get('template',{}).get('type')=='weekly' for item in attachments)
                    count=sum(bool(item.get('churchtools_attachment')) and item.get('template',{}).get('type')!='weekly' for item in attachments)
                    rows.extend(attachments)
                    self.record_undo('ChurchTools-Ablauf importiert');self.rows=rows;self.refresh(0)
                    self.status.set(f'ChurchTools-Ablauf lokal gespeichert · {count} Event-Anhänge'+(' · Wochenplan' if has_weekly else ''))
                    if warnings:mb.showwarning('ChurchTools-Import','Hinweise zum Import:\n\n'+'\n'.join(warnings),parent=w)
                    w.destroy()
                def start_files(loaded_files):
                    files,listing_warnings=loaded_files
                    modes={}
                    # The attachment list is fetched before the download
                    # confirmation. All mode choices happen on the UI thread.
                    for item in files[:30]:
                        try:meta=attachment_metadata(item)
                        except (TypeError,ValueError):continue
                        if not meta:continue
                        name,suffix,url=meta
                        if suffix not in ('.ppt','.pptx') or url in modes:continue
                        mode=choose_presentation_mode(w,clean(name),suffix)
                        if mode is None:
                            info.set('Import abgebrochen');return
                        modes[url]=mode
                    def complete(result):
                        attachments,warnings=result
                        finish((attachments,listing_warnings+warnings))
                    def load_files_and_weekly():
                        attachments,warnings=import_agenda_files(client,rows,event['id'],with_files,working_home(self),self.import_image,import_presentation,
                            attachment_files=files,presentation_modes=modes)
                        if with_weekly:
                            try:
                                weekly,calendar_warnings=imported_weekly_row(client,event_date,calendar_settings,weekly_template)
                                if not attachments:
                                    attachments.append({'kind':'heading','title':'Event-Anhänge','project':False,'churchtools_attachment_group':True,
                                                        'heading_bg':'#E7D1B9','heading_fg':'#51352A','heading_size':56})
                                attachments.append(weekly);warnings.extend(calendar_warnings)
                            except Exception as exc:
                                warnings.append('Wochenplan aus ChurchTools nicht erstellt: '+str(exc))
                        return attachments,warnings
                    background(load_files_and_weekly,complete)
                    info.set('ChurchTools-Lieddateien, Anhänge und Wochenplan werden geprüft …' if with_weekly else 'ChurchTools-Lieddateien und Anhänge werden geprüft …')
                def list_attachments():
                    try:return client.event_files(event['id']),[]
                    except Exception:return [],['Event-Anhänge konnten nicht abgerufen werden.']
                if with_files:background(list_attachments,start_files)
                else:start_files(([],[]))
            background(lambda:client.agenda_with_sermon(event['id'],event.get('name'),preview=True) if with_sermon else client.agenda_preview(event['id']),loaded,missing_agenda=True)
        actions=ttk.Frame(f);actions.pack(fill='x',pady=(12,0))
        # Keep a native, keyboard-operable button with a meaningful text label,
        # while displaying only the refresh graphic next to the search.
        refresh_photo=ImageTk.PhotoImage(refresh_icon_image(ink,tk_widget=w),master=w)
        refresh_disabled=ImageTk.PhotoImage(refresh_icon_image(muted,tk_widget=w),master=w)
        refresh_button=ttk.Button(bar,text='Aktualisieren',image=(refresh_photo,'disabled',refresh_disabled),
                                  compound='image',width=0,command=connect)
        refresh_button.photos=(refresh_photo,refresh_disabled)
        refresh_button.pack(side='right',padx=(8,0))
        ttk.Button(actions,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(actions,text='Ablauf übernehmen',command=take,style='Accent.TButton').pack(side='right')
        listing.bind('<Double-1>',lambda event:(choose(event),take()))
        listing.bind('<Return>',lambda event:take())
        w.after(100,connect)

    def open(self,churchtools=None):
        if churchtools is True:
            title='Ablauf aus ChurchTools öffnen';types=[('ChurchTools ZIP','*.zip'),('ChurchTools Ablauf','*.col')]
        elif churchtools is False:
            title='SongBeamer-Ablauf öffnen';types=[('SongBeamer Ablauf','*.col *.zip')]
        else:
            title='Ablauf öffnen';types=[('Ablaufplan','*.zip *.col *.json')]
        p=fd.askopenfilename(parent=self.r,title=title,filetypes=types)
        if p:self.open_path(p,churchtools)
    def open_path(self,p,churchtools=None):
        def run():
            from plan_transfer import load_plan
            rows=load_plan(p,working_home(self),churchtools=churchtools)
            if not isinstance(rows,list) or any(not isinstance(x,dict) or 'kind' not in x for x in rows):raise ValueError('Ungültiger Ablauf')
            recovered=0
            if missing_songs(rows) and self.cfg.get('song_folder'):
                self.refresh_song_folder()
                recovered=recover_missing_songs(self.db,self.cfg['song_folder'],rows)
            for row in rows:
                if row.get('song'):
                    row['song']['metadata'].setdefault('Title',row['title'])
                    if row.get('resolved_source')!='song_folder':self.store(row['song'])
                elif row.get('kind')=='song':
                    row.setdefault('warning','Keine .sng-Lieddatei hinterlegt')
            migrate_combinations(rows)
            normalize_plan_versions(self.db,rows);self.record_undo('Ablauf geöffnet: '+Path(p).name);self.rows=rows;self.refresh(0)
            headings=sum(row.get('kind')=='heading' for row in rows)
            merged=sum(len(row.get('merged_properties',[])) for row in rows if row.get('kind')=='heading')
            self.status.set(f'{len(rows)} Positionen geladen'+(f' · {headings} Überschriften · {merged} Dopplungen zusammengefasst' if headings else '')+(f' · {recovered} Lieder aus Liederordner ergänzt' if recovered else ''))
            from plan_transfer import row_tree
            media_warnings=[f"{row.get('title','Programmpunkt')}: {row['warning']}" for row in row_tree(rows)
                            if row.get('warning') and (row.get('missing_media') or row['warning'].startswith('Datei fehlt oder ist mehrdeutig: '))]
            if media_warnings:
                self.status.set(f'{len(media_warnings)} Position(en) mit fehlenden Mediendateien')
                mb.showwarning('Ablauf unvollständig','Die folgenden Dateien fehlen oder konnten nicht eindeutig zugeordnet werden.\n\n'+'\n'.join(media_warnings[:20])+
                    ('\n…' if len(media_warnings)>20 else '')+'\n\nBitte das vollständige Ablaufpaket verwenden.',parent=self.r)
            missing=missing_songs(rows)
            if missing:
                self.status.set(f'{len(missing)} Lieddatei(en) fehlen'+(f' · {recovered} aus Liederordner ergänzt' if recovered else '')+' · Rechtsklick zum Zuordnen')
                self.missing_song_dialog(missing)
        self.guarded(run)
    def save(self):
        from plan_save_dialog import choose_plan_save_path
        def run():
            p=choose_plan_save_path(self)
            if p is None:return
            p=Path(p)
            workspace=getattr(self,'temporary_home',None)
            if isinstance(workspace,Path) and p.resolve().is_relative_to(workspace.resolve()):
                raise ValueError('Bitte einen dauerhaften Speicherort außerhalb des temporären Ordners auswählen.')
            if p.suffix.casefold()=='.zip':
                from plan_transfer import save_package
                save_package(p,self.rows)
                message='Ablaufpaket inklusive Liedern und Medien gespeichert: '+p.name
            elif p.suffix.casefold()=='.json':
                from plan_transfer import save_local_plan
                save_local_plan(p,self.rows);message='Ablauf inklusive lokaler Mediendateien gespeichert: '+p.name
            else:raise ValueError('Unbekanntes Speicherformat.')
            self.cfg['plan_save_directory']=str(p.parent)
            try:self.prefs()
            except Exception as exc:message+=' · Speicherort konnte nicht gemerkt werden: '+str(exc)
            self.status.set(message)
        self.guarded(run)
    def remove(self):
        i=self.idx()
        if i is not None:
            import copy
            row=self.rows[i]
            self.record_undo(('Kombination aufgelöst: ' if row.get('kind')=='combination' else 'Position entfernt: ')+row.get('title',''))
            if row.get('kind')=='combination':self.refresh(release_combination(self.rows,row))
            else:self.rows.pop(i);self.refresh(min(i,len(self.rows)-1))
    def move(self,d):
        i=self.idx()
        if i is not None:
            import copy
            previous=copy.deepcopy(self.rows);j=move_entry(self.rows,i,d)
            if j!=i:self.record_undo('Position verschoben: '+previous[i].get('title',''),previous);self.refresh(j)
    def drag_move(self,i,slot):
        import copy
        previous=copy.deepcopy(self.rows)
        j=drag_entry(self.rows,i,slot)
        if j!=i:
            self.record_undo('Position verschoben: '+previous[i].get('title',''),previous);self.refresh(j)
            self.status.set('Position verschoben · Live-Ausgabe unverändert')
    def output_clock_layout(self,n):
        from output_layouts import clock_layouts
        return clock_layouts(self.cfg,[n])[n]
    def save_output_layouts(self,drafts):
        from output_layouts import clock_layout
        self.cfg['output_layouts']={p['id']:clock_layout(drafts.get(p['id'])) for p in self.output_profiles}
        self.prefs()
        for n,(w,view) in self.windows.items():
            if w.winfo_exists():view.set_output_clock(self.output_clock_layout(n))
        self.update_preview_clocks()
        n=getattr(self,'live_output_id',None) or self.monitor_output
        if n in self.windows:self.live.set_output_clock(self.output_clock_layout(n))
        n=self.direction_secondary.get('live')
        if n in self.windows:self.direction_panels['live'][1].set_output_clock(self.output_clock_layout(n))
        if getattr(self,'song_live_ids',[]):
            self.sync_song_live_monitors({n:entry for n,entry in self.windows.items() if entry[0].winfo_exists()},self.song_live_ids)
        self.preview_slide()
        self.status.set('Bildschirmlayouts gespeichert')
    def save_next_slide_layout(self,raw):
        # Legacy API: the old global setting remains the inheritance base.
        from output_layouts import next_slide_layout
        self.cfg['next_slide_layout']=next_slide_layout(raw)
        self.prefs();self.parts.schedule();self.preview_slide()
        self.status.set('Nächste Liedfolie gespeichert · Live-Ausgabe unverändert')
    def save_bible_font_sizes(self,minimum,maximum,style=None):
        from slide_layout import validate_bible_font_sizes,bible_alignment
        limits=validate_bible_font_sizes(minimum,maximum)
        old=self.cfg.get('bible_font_sizes')
        old_style=self.cfg.get('bible_style')
        if style is not None:
            updated={**(old_style if isinstance(old_style,dict) else {}),**style}
            updated['align']=bible_alignment(updated.get('align'))
            self.cfg['bible_style']=updated
        self.cfg['bible_font_sizes']=limits
        try:self.prefs()
        except Exception:
            if old is None:self.cfg.pop('bible_font_sizes',None)
            else:self.cfg['bible_font_sizes']=old
            if old_style is None:self.cfg.pop('bible_style',None)
            else:self.cfg['bible_style']=old_style
            raise
        i=self.idx()
        if i is not None:
            row=self.rows[i]
            if row.get('kind')=='bible_reference' or (row.get('kind')=='combination' and row.get('content',{}).get('kind')=='bible_reference'):
                self.select()
        self.status.set('Bibel-Darstellung gespeichert · Live-Ausgabe unverändert')

    def bible_font_settings(self):
        from slide_layout import bible_font_sizes,validate_bible_font_sizes,BIBLE_ALIGNMENTS,bible_alignment
        from font_size_controls import protect_wheel
        from workspace_style import OutputTabs,TEXT_ALIGNMENT_ICONS
        from tkinter import font as tkfont, colorchooser
        w=self.dialog_window('Bibel-Darstellung','Schrift und Farben für Bibelverse auf allen Ausgaben festlegen.',(1000,650))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        controls=ttk.Frame(f);controls.pack(side='right',fill='y',padx=(16,0))
        left=ttk.Frame(f);left.pack(side='left',fill='both',expand=True)
        limits=bible_font_sizes(self.cfg.get('bible_font_sizes'),self.size.get())
        style=self.cfg.get('bible_style',{})
        if not isinstance(style,dict):style={}
        design_theme=self.cfg.get('presentation_theme','Studio')
        design_bg,design_fg=([self.bg.get(),self.fg.get()] if design_theme=='Eigenes' else THEMES.get(design_theme,THEMES['Dunkel']))
        minimum=tk.StringVar(master=w,value=str(limits['min']));maximum=tk.StringVar(master=w,value=str(limits['max']))
        design_font='Design ('+self.font.get()+')'
        family=tk.StringVar(master=w,value=style.get('font') or design_font)
        fg=tk.StringVar(master=w,value=safe_color(style.get('fg'),''))
        bg=tk.StringVar(master=w,value=safe_color(style.get('bg'),''))
        align=tk.StringVar(master=w,value=next(label for label,value in BIBLE_ALIGNMENTS.items() if value==bible_alignment(style.get('align'))))
        ttk.Label(left,text='Vorschau · 16:9').pack(anchor='w',pady=(0,8))
        sample=SlideSurface(left,width=480,height=270);sample.pack(fill='both',expand=True)
        def font_choice():return '' if family.get()==design_font else family.get()
        def preview(*args):
            try:values=validate_bible_font_sizes(minimum.get(),maximum.get())
            except ValueError:return
            sample.text_slide('Bibeltext · Beispiel','Ein kurzer Beispielvers.',bg.get() or design_bg,fg.get() or design_fg,font_choice() or self.font.get(),values['max'],'bible_reference',{'bible_font_sizes':values,'bible_align':BIBLE_ALIGNMENTS[align.get()]})
        families={name for name in tkfont.families(w) if not name.startswith('@')}
        families.add(self.font.get())
        if font_choice():families.add(font_choice())
        for label,var,choices in (('Minimale Schriftgröße (px)',minimum,None),('Maximale Schriftgröße (px)',maximum,None),('Schriftart',family,(design_font,*sorted(families,key=str.casefold)))):
            ttk.Label(controls,text=label).pack(anchor='w',pady=(8,2))
            if choices is not None:protect_wheel(ttk.Combobox(controls,textvariable=var,values=choices,width=24,state='readonly')).pack(fill='x')
            else:font_size_dropdown(controls,var,12,120,width=24).pack(fill='x')
        ttk.Label(controls,text='Textausrichtung').pack(anchor='w',pady=(8,2))
        alignment_row=ttk.Frame(controls);alignment_row.pack(anchor='w')
        alignment_tabs=OutputTabs(alignment_row,align,[(label,label) for label in BIBLE_ALIGNMENTS],lambda:None,self.ui_palette,
                                  icons={label:TEXT_ALIGNMENT_ICONS[value] for label,value in BIBLE_ALIGNMENTS.items()})
        protect_wheel(alignment_tabs).pack(side='left')
        ttk.Label(alignment_row,textvariable=align,style='DialogMuted.TLabel').pack(side='left',padx=(8,0))
        def choose(var,default):
            color=colorchooser.askcolor(color=var.get() or default,parent=w)[1]
            if color:var.set(color)
        for label,var,default in (('Textfarbe',fg,design_fg),('Hintergrundfarbe',bg,design_bg)):
            caption=ttk.Label(controls);caption.pack(anchor='w',pady=(8,2))
            line=ttk.Frame(controls);line.pack(fill='x')
            swatch=tk.Label(line,width=9,pady=4,bd=1,relief='solid');swatch.pack(side='left',padx=(0,6))
            ttk.Button(line,text='Farbe wählen',command=lambda v=var,d=default:choose(v,d)).pack(side='left',fill='x',expand=True)
            ttk.Button(line,text='Design',command=lambda v=var:v.set('')).pack(side='right',padx=(4,0))
            def update_swatch(*args,v=var,d=default,s=swatch,c=caption,name=label):
                color=v.get() or d
                s.configure(text=color.upper(),bg=color,fg=contrast(color))
                c.configure(text=name+(' (Design)' if not v.get() else ''))
            var.trace_add('write',update_swatch);update_swatch()
        ttk.Label(controls,text='Mehrere Verse werden automatisch lesbar auf einer Folie zusammengefasst. Lange Einzelverse werden nur bei Bedarf aufgeteilt.',wraplength=230,style='DialogMuted.TLabel',justify='left').pack(anchor='w',pady=12)
        for var in (minimum,maximum,family,fg,bg,align):var.trace_add('write',preview)
        preview()
        buttons=ttk.Frame(controls);buttons.pack(side='bottom',fill='x',pady=8)
        def save():
            self.save_bible_font_sizes(minimum.get(),maximum.get(),{'font':font_choice(),'fg':fg.get(),'bg':bg.get(),'align':BIBLE_ALIGNMENTS[align.get()]});w.destroy()
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Speichern',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')

    def song_settings_dialog(self,row=None,parent=None,tab='style'):
        from song_settings_dialog import open_song_settings_dialog
        open_song_settings_dialog(self,row,parent,tab)
    def save_song_settings(self,raw,row=None):
        from song_settings import song_settings
        settings=song_settings(raw)
        if row is None:
            old=self.cfg.get('song_settings')
            if settings==song_settings(old):return
            self.cfg['song_settings']=settings
            try:self.prefs()
            except Exception:
                if old is None:self.cfg.pop('song_settings',None)
                else:self.cfg['song_settings']=old
                raise
        else:
            if not any(r is row or (r.get('kind')=='combination' and r.get('content') is row) for r in self.rows) or row.get('kind')!='song':
                raise ValueError('Liedposition ist nicht mehr vorhanden.')
            old=row.get('song_settings')
            if settings==song_settings(old):return
            import copy
            previous=copy.deepcopy(self.rows)
            if settings:row['song_settings']=settings
            else:row.pop('song_settings',None)
            try:self.autosave()
            except Exception:
                if old is None:row.pop('song_settings',None)
                else:row['song_settings']=old
                raise
            self.record_undo('Lied-Einstellungen geändert: '+row.get('title',''),previous=previous)
        # Keep the selected slide and existing live surfaces. The new style is
        # applied only to the next explicitly sent slide.
        self.parts.schedule();self.preview_slide()
        self.status.set('Lied-Einstellungen gespeichert · Live-Ausgabe unverändert')
    def output_format_size(self,n):
        from slide_layout import valid_output_size,geometry_size
        entry=self.windows.get(n)
        if entry and entry[0].winfo_exists():
            size=valid_output_size(entry[1].display_size())
            if size and min(size)>1:return size
        identifier=self.cfg.get('display_assignments',{}).get(n)
        if identifier:
            saved=self.cfg.get('output_screen_sizes',{})
            if isinstance(saved,dict):
                size=valid_output_size(saved.get(identifier))
                if size:return size
        geometry=self.geometry.get(n)
        return (geometry_size(geometry.get()) if geometry is not None else None) or (960,540)

    def refresh_monitor_formats(self):
        main=getattr(self,'live_output_id',None) or self.monitor_output
        preview_id=getattr(self,'preview_output_id',None) or self.monitor_output
        live_size=self.output_format_size(main)
        preview_size=self.output_format_size(preview_id)
        self.live.set_output_size(live_size)
        self.preview.set_output_size(preview_size)
        def label(size):
            w,h=size
            known=((16,9),(16,10),(4,3),(5,4),(21,9),(9,16))
            ratio=next((f'{a}:{b}' for a,b in known if abs(w/h-a/b)<.005),None)
            return f'{w} × {h}'+(f' ({ratio})' if ratio else '')
        offline=vars(self).get('_offline_live_ids',set())
        self.live_format_text.set(self.output_name(main)+' · '+label(live_size)+(' · Nur intern (kein Bildschirm)' if main in offline else ''))
        self.preview_format_text.set('VORBEREITEN · '+self.output_name(preview_id)+' · '+label(preview_size))
        for key,n in self.direction_secondary.items():
            size=self.output_format_size(n)
            self.direction_panels[key][1].set_output_size(size)
            self.direction_format_text[key].set(self.output_name(n)+' · '+label(size))
        App.update_live_output_notice(self)

    def update_live_output_notice(self):
        banner=vars(self).get('live_offline_banner')
        if banner is None:return
        monitor=getattr(self,'live_output_id',None) or self.monitor_output
        message=live_output_notice(vars(self).get('_display_notice_screens'),
            self.cfg.get('display_assignments',{}),monitor,vars(self).get('_offline_live_ids',set()))
        if message:
            if banner.cget('text')!=message:banner.configure(text=message)
            if not banner.winfo_manager():
                # Across the top of the live image, inside its red frame.
                banner.place(relx=0,rely=0,x=3,y=3,relwidth=1,width=-6)
            banner.lift()
        elif banner.winfo_manager():banner.place_forget()

    def remember_screen_sizes(self,screens):
        from slide_layout import valid_output_size
        saved=self.cfg.get('output_screen_sizes',{})
        if not isinstance(saved,dict):saved={}
        for screen in screens:
            size=valid_output_size((screen.get('width'),screen.get('height')))
            if size:saved[screen['id']]=list(size)
        self.cfg['output_screen_sizes']=saved

    def output_view_resized(self,n,view):
        if n not in self.windows or self.windows[n][1] is not view:return
        self.refresh_monitor_formats()

    def update_preview_clocks(self):
        self.refresh_monitor_formats()
        self.preview.set_output_clock(self.output_clock_layout(getattr(self,'preview_output_id',None) or self.monitor_output))
        n=self.direction_secondary.get('preview')
        if n:self.direction_panels['preview'][1].set_output_clock(self.output_clock_layout(n))

    def output_name(self,n):
        return next((p['name'] for p in self.output_profiles if p['id']==n),n)
    @property
    def monitor_output(self):
        return 'Beamer' if 'Beamer' in self.targets else next(iter(self.targets))
    def row_outputs(self,row):
        return selected_outputs(row,self.output_profiles)
    def row_output_hint(self,row):
        return output_hint(row,self.output_profiles)
    def configure_outputs(self,profiles,headers,coords):
        self.output_profiles=profiles
        self.targets={p['id']:tk.BooleanVar(value=p['default']) for p in profiles}
        self.headers={n:tk.BooleanVar(value=headers.get(n,False)) for n in self.targets}
        self.geometry={n:tk.StringVar(value=coords.get(n,'960x540+0+0')) for n in self.targets}
        for n,(w,_) in self.windows.items():
            if n in self.targets and w.winfo_exists():w.title(self.output_name(n))
        App.update_live_monitor_title(self)
        if getattr(self,'song_live_ids',[]):
            self.sync_song_live_monitors({n:entry for n,entry in self.windows.items() if entry[0].winfo_exists()},self.song_live_ids)
        self.select();self.list.schedule()
    def update_output_summary(self,row=None):
        if row is None:
            self.output_summary.set('Position auswählen');return
        if row.get('kind')=='heading' and not row.get('project',False):
            self.output_summary.set('Nur Ablauf · keine Ausgabe');return
        ids=direction_active_outputs(row,self.row_outputs(row))
        self.output_summary.set('Alle Ausgaben' if len(ids)==len(self.output_profiles) else (' + '.join(output_names(ids,self.output_profiles)) if ids else 'Keine Ausgabe'))
    def set_row_outputs(self,row,chosen):
        import copy
        i=next((i for i,r in enumerate(self.rows) if r is row),None)
        if i is None:raise ValueError('Ablauf wurde inzwischen geändert.')
        self.record_undo('Ausgabeauswahl geändert: '+row.get('title',''))
        if chosen is None:row.pop('outputs',None)
        else:save_selection(row,chosen,self.output_profiles)
        self.autosave()
        if self.idx()==i:
            for n,v in self.targets.items():v.set(n in self.row_outputs(row))
            self.update_output_summary(row)
        self.list.schedule();self.parts.schedule();self.preview_slide();self.status.set('Ausgabeauswahl gespeichert · Live-Ausgabe unverändert')
    def route(self):
        i=self.idx()
        if i is not None:
            row=self.rows[i]
            changes={'heading':self.override.get(),'theme':self.theme.get()}
            if any(row.get(k,{'heading':'Standard','theme':'Studio'}[k])!=v for k,v in changes.items()):
                self.record_undo('Präsentationsdesign / Überschrift geändert: '+row.get('title',''));row.update(changes);self.autosave()
        self.preview_slide();self.parts.schedule()
    def select(self,e=None):
        editor=getattr(self,'inline_note_editor',None)
        idx=self.idx();next_row=self.rows[idx] if idx is not None and 0<=idx<len(self.rows) else None
        if editor is not None:
            if not editor.confirm_switch(next_row):
                previous=next((i for i,row in enumerate(self.rows) if row is editor.row),None)
                if previous is not None:self.list.selection_set(previous);self.list.see(previous)
                return
            editor.select_row(next_row)
        loader=vars(self).get('_preview_images')
        if loader is not None:loader.cancel('preview')
        self.sync_audio_selection(next_row)
        self.direction_monitor_layout('preview',False)
        self.preview_output_id=self.monitor_output
        self.update_preview_clocks()
        i=self.idx();self.slides=[];self.parts.delete(0,'end');self.preview.clear('Vorschau');self.slide_count.set('0 Folien')
        self.update_bible_editor(self.rows[i] if i is not None else None)
        if i is None:self.selection_title.set('Wähle einen Programmpunkt');self.update_output_summary();return
        row=self.rows[i]
        self.selection_title.set(row.get('title',''))
        for n,v in self.targets.items():v.set(n in self.row_outputs(row))
        self.update_output_summary(row)
        self.override.set(row.get('heading','Standard'));self.theme.set(row.get('theme',self.cfg.get('presentation_theme','Studio')))
        try:
            if row.get('song'):
                s=normalize_song_sections(row['song']);parts={section_key(x['label']):x for x in s['sections']}
                for key in s['order']:
                    x=parts.get(section_key(key))
                    if not x:raise ValueError('Abschnitt fehlt: '+key)
                    self.slides.extend((x['label'],page) for page in section_pages(x['text'],row.get('song_max_lines',0)))
            elif row['kind']=='song':raise ValueError(row.get('warning','Keine .sng-Lieddatei hinterlegt'))
            elif row['kind']=='heading':
                if not row.get('project',False):
                    self.preview.clear('Nur Ablauf · keine Ausgabe');self.status.set('Überschrift – nur Ablauf');return
                self.slides=[('',row['title'])]
            elif row['kind']=='combination':self.slides=combination_slides(row,self.resolve_bible,section_key,format_timer)
            elif row['kind']=='bible_reference':self.slides=self.resolve_bible(row['reference'])
            elif row['kind']=='template':self.slides=template_slides(row)
            elif row['kind']=='native_presentation':
                self.slides=native_slides(row)
                if not row.get('preview_error'):self.request_native_previews(row)
            elif row['kind']=='presentation':self.slides=[('',f'Folie {j+1}') for j,_ in enumerate(presentation_pages(row))]
            elif row['kind']=='camera':self.slides=[('','Live-Kamera')]
            elif row['kind']=='image':
                if not Path(row.get('path','')).is_file():raise ValueError('Bilddatei fehlt')
                self.slides=[('',row['title'])]
            elif row['kind']=='countdown':
                seconds=int(row.get('seconds',0))
                if not 1<=seconds<=86400:raise ValueError('Ungültige Timerdauer')
                self.slides=[('',format_timer(seconds))]
            elif row.get('warning'):raise ValueError(row['warning'])
            elif row['kind']=='media':
                from media_library import validate_av
                validate_av(row)
                self.slides=[('Video' if row['media_type']=='video' else 'Audio',row['title'])]
            elif row['kind']=='note':self.slides=[('',row.get('body',row['title']))]
            else:self.slides=[('',row['title'])]
            if row['kind']=='bible_reference' or (row['kind']=='combination' and row.get('content',{}).get('kind')=='bible_reference'):
                from slide_layout import paginate_bible_slides,bible_font_sizes
                width,height=960,540
                if row['kind']=='combination':
                    from combination_tools import regions
                    _,(_,_,width,height),_=regions(row['layout'],int(row.get('ratio',50)),row.get('reverse',False),0,0,width,height)
                self.slides=paginate_bible_slides(self.r,self.slides,self.cfg.get('bible_style',{}).get('font') or self.font.get(),bible_font_sizes(self.cfg.get('bible_font_sizes'),self.size.get()),width,height)
            for j,(h,t) in enumerate(self.slides):
                self.parts.insert('end',f'{j+1:02d}  '+(h+' · ' if h else '')+t.replace('\n',' ')[:100])
            self.slide_count.set(f'{len(self.slides)} Folien')
            if self.slides:self.parts.selection_set(0);self.status.set(row['title']);self.sync_countdown_preview();self.preview_slide()
            else:self.status.set('Keine präsentierbaren Folien')
        except Exception as e:
            self.slides=[];self.parts.delete(0,'end');self.slide_count.set('0 Folien');self.preview.clear('Nicht verfügbar');self.status.set(str(e))
    def colors(self):
        i=self.idx()
        if i is not None and self.rows[i].get('kind')=='heading':
            row=self.rows[i];return [safe_color(row.get('heading_bg'),'#E7D1B9'),safe_color(row.get('heading_fg'),'#51352A')]
        return [self.bg.get(),self.fg.get()] if self.theme.get()=='Eigenes' else THEMES.get(self.theme.get(),THEMES['Dunkel'])
    def slide_size(self,row):
        if row['kind']=='heading':return max(18,min(120,int(row.get('heading_size',56))))
        return 92 if row['kind']=='countdown' else self.size.get()
    def image_direction(self,row,index,output):
        return background_direction(*direction_content(row,index,output),background_mode(getattr(self,'output_profiles',[]),output))

    def paint_song_output(self,view,mode,image,payload,rich_runs=None,preview=False):
        if mode=='none':view.clear('Keine Ausgabe' if preview else '')
        elif mode=='black':view.clear()
        elif mode=='image':view.image_slide(image)
        elif mode in ('both','background'):
            # Keep the output-specific preview and explicit lyric color.
            # Uncustomized lyrics retain the legacy white image overlay.
            from song_settings import overlay_text_color
            args=(*payload[:3],overlay_text_color(payload),*payload[4:])
            if mode=='background':view.directed_slide(image,args,rich_runs=rich_runs,cover=True)
            else:view.directed_slide(image,args,rich_runs=rich_runs)
        else:view.text_slide(*payload,rich_runs=rich_runs)

    def set_song_background(self,row,path,*,import_from_pc=False):
        if not any(r is row for r in self.rows) or row.get('kind')!='song' or not row.get('song'):
            raise ValueError('Das Lied ist nicht mehr im Ablauf vorhanden.')
        if path:
            self.combo_image({'path':str(path)})
            if import_from_pc:path=str(self.import_image(path))
            else:path=str(path)
        if song_background_path(row)==(path or ''):return
        self.record_undo('Lied-Hintergrund geändert: '+row.get('title',''))
        if path:row['song_background']=path
        else:row.pop('song_background',None)
        self.autosave();self.list.schedule();self.parts.schedule();self.preview_slide()
        self.status.set('Lied-Hintergrund '+('gespeichert' if path else 'entfernt')+' · Live-Ausgabe unverändert')

    def song_background_dialog(self,row):
        from PIL import Image,ImageTk,ImageOps
        from media_library import catalog,media_title
        from image_direction_tools import direction_background
        w=self.dialog_window('Lied-Hintergrundbild',row.get('title',''),(760,470))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='HINTERGRUNDBILD',style='DialogSection.TLabel').pack(anchor='w',pady=(0,8))
        choices=catalog(working_home(self),'Bilder')
        chosen={'path':song_background_path(row),'external':False};photo=[None]
        body=ttk.Frame(f);body.pack(fill='both',expand=True)
        left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True)
        ttk.Label(left,text='Medienbibliothek').pack(anchor='w')
        listing=tk.Listbox(left,exportselection=False,width=24);listing.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(left,command=listing.yview);scroll.pack(side='right',fill='y');listing.configure(yscrollcommand=scroll.set)
        for path in choices:listing.insert('end',media_title(path))
        right=ttk.Frame(body,padding=(12,0,0,0));right.pack(side='right',fill='y')
        sample=tk.Canvas(right,width=320,height=180,bg='#101820',highlightthickness=0);sample.pack()
        label=ttk.Label(right,wraplength=320,style='DialogMuted.TLabel');label.pack(anchor='w',pady=8)
        def preview():
            sample.delete('all');photo[0]=None;path=chosen['path']
            if not path:
                label.configure(text='Kein Hintergrundbild');return
            try:
                image=self.combo_image({'path':path})
                image=direction_background(ImageOps.fit(image,(320,180),Image.Resampling.LANCZOS))
                photo[0]=ImageTk.PhotoImage(image,master=sample)
                sample.create_image(160,90,image=photo[0])
                sample.create_text(160,90,text='Liedtext',fill='white',font=('TkDefaultFont',22,'bold'))
                label.configure(text=Path(path).name if chosen['external'] else media_title(path))
            except Exception:label.configure(text='Bild nicht verfügbar')
        def select(e=None):
            if listing.curselection():
                chosen.update(path=str(choices[listing.curselection()[0]]),external=False);preview()
        def local():
            path=fd.askopenfilename(parent=w,title='Hintergrundbild auswählen',filetypes=[('Bilder','*.png *.jpg *.jpeg *.webp *.bmp *.gif')])
            if path:
                chosen.update(path=path,external=True);listing.selection_clear(0,'end');preview()
        def remove():
            chosen.update(path='',external=False);listing.selection_clear(0,'end');preview()
        def save():
            try:self.set_song_background(row,chosen['path'],import_from_pc=chosen['external'])
            except Exception as exc:mb.showerror('Hintergrundbild',str(exc),parent=w);return
            w.destroy()
        listing.bind('<<ListboxSelect>>',select)
        for j,path in enumerate(choices):
            if str(path)==chosen['path']:listing.selection_set(j);listing.see(j);break
        preview()
        foot=ttk.Frame(f);foot.pack(fill='x',pady=(12,0))
        ttk.Button(foot,text='Vom PC …',command=local).pack(side='left')
        ttk.Button(foot,text='Hintergrund entfernen',command=remove).pack(side='left',padx=6)
        ttk.Button(foot,text='Abbrechen',command=w.destroy).pack(side='right',padx=(6,0))
        ttk.Button(foot,text='Übernehmen',style='Accent.TButton',command=save).pack(side='right')

    def configure_image_direction(self,row):
        from PIL import Image,ImageTk,ImageOps
        from image_direction_tools import plan_image_choices,effective_direction,NO_IMAGE,DIRECTION_LABELS
        song=row.get('song')
        if not song:return
        song=normalize_song_sections(song)
        parts={section_key(x['label']):x for x in song['sections']}
        w=self.dialog_window('Lied mit Bildregie','Ausgaben je Bildschirm einstellen und Bilder den Liedversen zuordnen.',(960,720))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        enabled=tk.BooleanVar(master=w,value=direction_enabled(row))
        ttk.Checkbutton(f,text='Bildregie aktivieren',variable=enabled).pack(anchor='w',pady=(0,8))
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(10,0))
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        palette=self.ui_palette
        canvas=tk.Canvas(holder,highlightthickness=0,bg=palette['panel'])
        bar=ttk.Scrollbar(holder,command=canvas.yview);bar.pack(side='right',fill='y')
        canvas.configure(yscrollcommand=bar.set);canvas.pack(side='left',fill='both',expand=True)
        inner=ttk.Frame(canvas);win=canvas.create_window((0,0),window=inner,anchor='nw')
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(win,width=e.width))
        ttk.Label(inner,text='BILDSCHIRMZUORDNUNG',style='DialogSection.TLabel').pack(anchor='w',pady=(4,6))
        mode_values={}
        labels={label:mode for mode,label in OUTPUT_MODES.items()}
        for profile in self.output_profiles:
            n=profile['id']
            line=ttk.Frame(inner);line.pack(fill='x',pady=3)
            ttk.Label(line,text=profile['name'],width=28).pack(side='left',padx=(4,8))
            choice=tk.StringVar(master=w,value=OUTPUT_MODES[output_mode(row,n)])
            combo=ttk.Combobox(line,textvariable=choice,values=list(labels),state='readonly',width=24)
            combo.pack(side='left',fill='x',expand=True)
            combo.bind('<<ComboboxSelected>>',lambda e:enabled.set(True))
            mode_values[n]=choice
        ttk.Label(inner,text='Keine Ausgabe: kein neues Fenster; bestehende Ausgaben werden schwarz geschaltet.',wraplength=680,style='DialogMuted.TLabel').pack(anchor='w',pady=(4,10))
        ttk.Separator(inner).pack(fill='x',pady=(0,8))
        ttk.Label(inner,text='VERSE UND BILDER',style='DialogSection.TLabel').pack(anchor='w',pady=(0,6))
        def wheel(e):
            delta=getattr(e,'delta',0)
            if delta or getattr(e,'num',0) in (4,5):canvas.yview_scroll(-2 if delta>0 or getattr(e,'num',0)==4 else 2,'units')
            return 'break'
        w.bind('<MouseWheel>',wheel);w.bind('<Button-4>',wheel);w.bind('<Button-5>',wheel)
        values={};cards={};verse_ends={};index=0
        imported_paths=set()
        thumbs={}
        def paint(target,path,size=(144,81)):
            target.delete('all')
            target.photo=None
            width,height=size
            if path in DIRECTION_LABELS:
                text=DIRECTION_LABELS[path]
                target.create_text(width/2,height/2,text=text,fill='#FFFFFF',font=('TkDefaultFont',10),width=width-10,justify='center')
                return
            try:
                key=(path,size)
                if key not in thumbs:
                    with Image.open(path) as source:
                        im=ImageOps.exif_transpose(source).convert('RGB')
                        im.thumbnail(size,Image.Resampling.LANCZOS)
                    if len(thumbs)>=128:thumbs.clear()
                    thumbs[key]=im
                target.photo=ImageTk.PhotoImage(thumbs[key],master=target)
                target.create_image(width/2,height/2,image=target.photo)
            except Exception:
                target.create_text(width/2,height/2,text='Bild fehlt / ungültig',fill='#FFB6C1',width=width-12,justify='center')
        def choose_plan(v):
            choices=plan_image_choices(self.rows)
            if not choices:
                mb.showinfo('Bilder aus Ablauf','Im aktuellen Ablauf sind keine Bildpositionen vorhanden.',parent=w);return
            picker=self.dialog_window('Bild aus Ablauf wählen','Bildposition auswählen und übernehmen.',(700,460),parent=w)
            body=ttk.Frame(picker,padding=14);body.pack(fill='both',expand=True)
            foot=ttk.Frame(body);foot.pack(side='bottom',fill='x',pady=(8,0))
            left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True)
            listing=tk.Listbox(left,exportselection=False,width=30)
            scroll=ttk.Scrollbar(left,command=listing.yview);scroll.pack(side='right',fill='y')
            listing.configure(yscrollcommand=scroll.set);listing.pack(fill='both',expand=True)
            right=ttk.Frame(body,padding=(10,0,0,0));right.pack(side='left',fill='y')
            sample=tk.Canvas(right,width=224,height=126,bg='#101820',highlightthickness=0);sample.pack()
            detail=ttk.Label(right,wraplength=224);detail.pack(anchor='w',pady=6)
            for title,path in choices:listing.insert('end',title)
            def changed(e=None):
                selected=listing.curselection()
                if selected:
                    title,path=choices[selected[0]];paint(sample,path,(224,126));detail.configure(text=title)
            def take(e=None):
                selected=listing.curselection()
                if not selected:return
                path=choices[selected[0]][1]
                try:self.combo_image({'path':path})
                except Exception as exc:mb.showerror('Bild nicht verfügbar',str(exc),parent=picker);return
                v.set(path);enabled.set(True);picker.destroy()
            ttk.Button(foot,text='Abbrechen',command=picker.destroy).pack(side='right',padx=6)
            ttk.Button(foot,text='Übernehmen',style='Accent.TButton',command=take).pack(side='right')
            listing.bind('<<ListboxSelect>>',changed);listing.bind('<Double-Button-1>',take);listing.bind('<Return>',take)
            listing.selection_set(0);changed();listing.focus_set()
        def choose_pc(v):
            path=fd.askopenfilename(parent=w,title='Bild vom Computer wählen',filetypes=[('Bilder','*.png *.jpg *.jpeg *.webp *.bmp *.gif')])
            if not path:return
            try:self.combo_image({'path':path})
            except Exception as exc:mb.showerror('Bild nicht verfügbar',str(exc),parent=w);return
            imported_paths.add(path);v.set(path);enabled.set(True)
        def refresh_cards(*args):
            mapping={key:v.get() for key,v in values.items()}
            for key,(target,label) in cards.items():
                direct=mapping[key]
                actual=effective_direction(mapping,int(key))
                prefix=('Wie zuvor · ' if actual==NO_IMAGE else 'Vorheriges Bild · ') if not direct and actual else ''
                if actual in DIRECTION_LABELS:
                    name=DIRECTION_LABELS[actual]
                else:name=self.media_title(Path(actual))
                label.configure(text=prefix+name if enabled.get() else 'Bildregie deaktiviert')
                paint(target,actual if enabled.get() else ':lyrics:')
        for occurrence,key in enumerate(song['order'],1):
            part=parts.get(section_key(key))
            if not part:continue
            count=len(section_pages(part['text'],row.get('song_max_lines',0)))
            if not count:continue
            slot=str(index);index+=count;verse_ends[slot]=index
            v=tk.StringVar(master=w,value=row.get('image_direction',{}).get(slot,''))
            values[slot]=v
            line=ttk.Frame(inner,padding=(6,8));line.pack(fill='x')
            target=tk.Canvas(line,width=144,height=81,bg='#101820',highlightthickness=0)
            target.pack(side='left',anchor='n',padx=(0,12))
            controls=ttk.Frame(line);controls.pack(side='left',fill='both',expand=True)
            ttk.Label(controls,text=f'{occurrence:02d} · {part["label"]}',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
            detail=ttk.Label(controls,wraplength=480,style='DialogMuted.TLabel');detail.pack(anchor='w',pady=(2,6))
            buttons=ttk.Frame(controls);buttons.pack(fill='x')
            ttk.Button(buttons,text='Aus Ablauf …',command=lambda v=v:choose_plan(v)).pack(side='left',padx=(0,4))
            ttk.Button(buttons,text='Vom PC …',command=lambda v=v:choose_pc(v)).pack(side='left',padx=(0,4))
            def set_mode(value,v=v):
                v.set(value);enabled.set(True)
            ttk.Button(buttons,text='Bild entfernen',command=lambda fn=set_mode:fn(NO_IMAGE)).pack(side='left')
            options=ttk.Frame(controls);options.pack(fill='x',pady=(4,0))
            ttk.Button(options,text='Vorheriges Bild',command=lambda fn=set_mode:fn('')).pack(side='left')
            ttk.Button(options,text='Liedtext',command=lambda fn=set_mode:fn(':lyrics:')).pack(side='left')
            ttk.Button(options,text='Schwarz',command=lambda fn=set_mode:fn(':black:')).pack(side='left')
            cards[slot]=(target,detail)
            ttk.Separator(inner).pack(fill='x',padx=6)
        for v in values.values():v.trace_add('write',refresh_cards)
        enabled.trace_add('write',refresh_cards);refresh_cards()
        def save():
            if not any(r is row for r in self.rows):
                mb.showerror('Bildregie','Das Lied ist nicht mehr im Ablauf vorhanden.',parent=w);return
            # Retain any old assignments outside the currently displayed
            # verse starts, and IDs for temporarily removed output profiles.
            mapping=dict(row.get('image_direction',{}))
            for k,v in values.items():
                if v.get():mapping[k]=v.get()
                else:mapping.pop(k,None)
                # Explicit removal also clears old page-specific assignments
                # within this verse, without touching other verse starts.
                if v.get()==NO_IMAGE:
                    for page in range(int(k)+1,verse_ends[k]):mapping.pop(str(page),None)
            outputs=dict(row.get('image_direction_outputs',{}))
            outputs.update({n:labels[v.get()] for n,v in mode_values.items()})
            if not enabled.get():mapping={};outputs={}
            try:
                # A missing unchanged legacy image must not block editing only
                # the screen routing. New/changed paths are validated first.
                old=row.get('image_direction',{})
                paths={v for k,v in mapping.items() if old.get(k)!=v and v not in DIRECTION_LABELS}
                for path in paths:self.combo_image({'path':path})
                copied={path:str(self.import_image(path)) for path in paths & imported_paths}
                mapping={k:copied.get(v,v) for k,v in mapping.items()}
            except Exception as e:mb.showerror('Bildregie',str(e),parent=w);return
            if (mapping!=row.get('image_direction',{}) or outputs!=row.get('image_direction_outputs',{}) or enabled.get()!=direction_enabled(row)):
                self.record_undo('Bildregie geändert: '+row.get('title',''))
                save_direction(row,enabled.get(),mapping,outputs)
                self.autosave();self.update_output_summary(self.rows[self.idx()] if self.idx() is not None else None);self.list.schedule();self.parts.schedule();self.preview_slide()
            w.destroy()
        ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(footer,text='Speichern',style='Accent.TButton',command=save).pack(side='right')

    def slide_payload(self,row,head,body,bg,fg,output,index,*,apply_background=True):
        header=self.headers.get(output)
        default=header.get() if header is not None else output=='Stage'
        if row['kind']=='song':
            from song_settings import song_payload
            payload=song_payload(self.cfg,row,self.slides,index,head,body,bg,fg,output,default,
                                self.override.get(),self.font.get(),self.slide_size(row))
        else:
            show=slide_heading(row['kind'],self.override.get(),default)
            size=self.slide_size(row);footer=''
            style=self.cfg.get('bible_style',{}) if row['kind']=='bible_reference' else {}
            if not isinstance(style,dict):style={}
            if row['kind']=='bible_reference':
                from slide_layout import bible_font_sizes,bible_alignment
                limits=bible_font_sizes(self.cfg.get('bible_font_sizes'),size)
                size=limits['max'];footer={'bible_font_sizes':limits,'bible_align':bible_alignment(style.get('align'))}
            payload=(head if show else '',body,style.get('bg') or bg,style.get('fg') or fg,style.get('font') or self.font.get(),size,row['kind'],footer)
        mode=background_mode(getattr(self,'output_profiles',[]),output) if apply_background else 'standard'
        return apply_output_background(payload,mode)
    def refresh_countdown_preview(self):
        self.countdown_preview_job=None
        try:
            self.sync_countdown_preview()
        finally:
            if not self.close_pending:self.countdown_preview_job=self.r.after(200,self.refresh_countdown_preview)
    def sync_countdown_preview(self):
        import time, datetime
        i=self.idx()
        if i is None or not self.slides:return
        row=self.rows[i]
        if row.get('kind')!='countdown':return
        saved=getattr(self,'countdown_deadlines',{}).get(id(row))
        if saved is not None:
            seconds=max(0,saved[1]-time.monotonic())
        elif row.get('end_time'):
            now=datetime.datetime.now()
            date=datetime.date.fromisoformat(row['end_date']) if row.get('end_date') else now.date()
            seconds=max(0,(datetime.datetime.combine(date,datetime.time.fromisoformat(row['end_time']))-now).total_seconds())
        else:seconds=int(row.get('seconds',0))
        body=format_timer(seconds)
        if self.slides[0][1]!=body:
            self.slides[0]=('',body)
            self.parts.schedule()
            self.preview_slide()
    def direction_monitor_layout(self,key,enabled):
        panel,surface=self.direction_panels[key]
        main=self.live if key=='live' else self.preview
        if enabled and not panel.winfo_manager():
            main.pack_forget()
            main.pack(side='left',fill='both',expand=True)
            panel.pack(side='left',fill='both',expand=True,padx=(5,0))
        elif not enabled:
            if panel.winfo_manager():
                panel.pack_forget();main.pack_forget();main.pack(fill='both',expand=True)
            self.direction_secondary.pop(key,None)
            self.direction_monitor_choices.pop(key,None)
            surface.set_output_clock(None);surface.clear()
        if key=='live':
            self.direction_live=enabled
            App.update_live_monitor_title(self)
        return surface

    @staticmethod
    def same_live_content(first,second):
        from output_layouts import clock_visual_signature
        if clock_visual_signature(getattr(first,'output_clock',None))!=clock_visual_signature(getattr(second,'output_clock',None)):return False
        from slide_layout import same_output_aspect
        first_size=first.display_size() if callable(getattr(first,'display_size',None)) else None
        second_size=second.display_size() if callable(getattr(second,'display_size',None)) else None
        if not same_output_aspect(first_size,second_size):return False
        if first.mode!=second.mode:return False
        if first.mode=='text':return first.payload==second.payload and first.rich_runs==second.rich_runs
        if first.mode=='image':return first.original is second.original
        if first.mode=='template':return first.template_page==second.template_page
        if first.mode=='countdown':return first.original is second.original and first.payload==second.payload and first.countdown_style==second.countdown_style
        if first.mode=='directed':return first.original is second.original and first.payload==second.payload and first.rich_runs==second.rich_runs and getattr(first,'directed_cover',False)==getattr(second,'directed_cover',False)
        return False

    @staticmethod
    def copy_song_surface(target,source):
        target.set_output_clock(getattr(source,'output_clock',None))
        if source.mode=='image':target.image_slide(source.original)
        elif source.mode=='template':target.template_slide(source.template_page)
        elif source.mode=='countdown':target.countdown_slide(source.payload[1],*source.payload[2:5],source.countdown_style,source.original)
        elif source.mode=='directed':
            if getattr(source,'directed_cover',False):target.directed_slide(source.original,source.payload,rich_runs=source.rich_runs,cover=True)
            else:target.directed_slide(source.original,source.payload,rich_runs=source.rich_runs)
        elif source.mode=='combination':
            target.combination_slide(source.original,*source.combo_layout,*source.payload[:7],source.rich_runs,transparency=source.combo_transparency,footer=source.payload[-1])
        else:target.text_slide(*source.payload,rich_runs=source.rich_runs)

    def show_monitor_choices(self,key,primary,others,paint):
        """Keep two readable surfaces; choose any additional configured output
        from the secondary selector instead of shrinking every preview."""
        wanted=self.direction_secondary.get(key)
        main=self.live if key=='live' else self.preview
        if key=='live':self.live_output_id=primary
        else:self.preview_output_id=primary
        surface=self.direction_monitor_layout(key,bool(others))
        if others:
            n=wanted if wanted in others else ('Stage' if 'Stage' in others else others[0])
            self.direction_secondary[key]=n
            self.direction_monitor_choices[key]=(list(others),paint)
            combo=self.direction_selectors[key]
            combo.configure(values=[self.output_name(n) for n in others])
            combo.current(others.index(n))
            if len(others)>1:combo.pack(fill='x',before=surface,pady=(0,3))
            else:combo.pack_forget()
        self.refresh_monitor_formats()
        paint(main,primary)
        if others:paint(surface,self.direction_secondary[key])

    def change_secondary_monitor(self,key,index):
        options,paint=self.direction_monitor_choices.get(key,([],None))
        if not 0<=index<len(options):return
        n=options[index]
        self.direction_secondary[key]=n
        self.refresh_monitor_formats()
        paint(self.direction_panels[key][1],n)

    def sync_song_live_monitors(self,prepared,active):
        if not prepared:return
        candidates=[n for n in active if n in prepared] or list(prepared)
        primary=self.monitor_output if self.monitor_output in candidates else ('Stage' if 'Stage' in candidates else candidates[0])
        main=prepared[primary][1]
        others=[n for n in prepared if n!=primary]
        if all(self.same_live_content(main,prepared[n][1]) for n in others):others=[]
        self.show_monitor_choices('live',primary,others,lambda view,n:self.copy_song_surface(view,prepared[n][1]))
        App.update_live_monitor_title(self,active)

    def preview_slide(self,e=None):
        loader=vars(self).get('_preview_images')
        if loader is not None:loader.cancel('preview')
        def load_image(view,path,paint):
            if loader is None:
                paint(self.combo_image({'path':path}));return
            view.clear('Bild wird geladen …')
            def ready(image,error):
                if error:
                    view.clear('Vorschau nicht verfügbar');self.status.set(error)
                else:
                    try:paint(image)
                    except Exception as exc:
                        view.clear('Vorschau nicht verfügbar');self.status.set(str(exc))
            loader.request('preview',view,path,(1600,1600),ready)
        i=self.idx();sel=self.parts.curselection()
        if i is None or not sel or sel[0]>=len(self.slides):return
        row=self.rows[i];h,t=self.slides[sel[0]];bg,fg=self.colors()
        try:
            from song_settings import multiple_song_styles
            if direction_enabled(row) or multiple_song_styles(self.cfg,row,self.output_profiles) or (row['kind'] in TEXT_KINDS and len({background_mode(self.output_profiles,p['id']) for p in self.output_profiles})>1):
                selected=self.row_outputs(row)
                ids=[p['id'] for p in self.output_profiles]
                primary=self.monitor_output
                # One path may be used on multiple screens; decode lazily and
                # share it between the main and selectable secondary previews.
                images={}
                def paint(view,n):
                    mode,path=self.image_direction(row,sel[0],n) if n in selected else ('none','')
                    view.set_output_clock(None if mode=='none' else self.output_clock_layout(n))
                    try:
                        payload=self.slide_payload(row,h,t,bg,fg,n,sel[0]) if mode in ('lyrics','both','background') else None
                        def apply(image):
                            self.paint_song_output(view,mode,image,payload,row.get('rich_runs'),preview=True)
                        if path and loader is not None:load_image(view,path,apply)
                        else:
                            if path and path not in images:images[path]=self.combo_image({'path':path})
                            if loader is not None:loader.discard('preview',view)
                            apply(images.get(path))
                    except Exception as exc:
                        view.clear('Vorschau nicht verfügbar');self.status.set(str(exc))
                self.show_monitor_choices('preview',primary,[n for n in ids if n!=primary],paint)
                return
            self.direction_monitor_layout('preview',False)
            self.preview_output_id=self.monitor_output
            self.update_preview_clocks()
            if row['kind']=='combination':
                visual,content=combination_parts(row)
                if visual['kind']=='image' and loader is not None:
                    load_image(self.preview,visual['path'],lambda image:self.draw_combo_view(self.preview,row,content,image,h,t,bg,fg,self.monitor_output,index=sel[0]))
                    return
                image=self.combo_image(visual) if visual['kind']=='image' else None
                session=self.combo_session
                if session and session['row'] is row and visual['kind']=='camera':image=session['image']
                self.draw_combo_view(self.preview,row,content,image,h,t,bg,fg,self.monitor_output,index=sel[0])
            elif row['kind']=='template':self.preview.template_slide(template_pages(row)[sel[0]])
            elif row['kind']=='native_presentation':
                from native_powerpoint import native_preview_pages
                pages=native_preview_pages(row)
                if pages:load_image(self.preview,pages[sel[0]],self.preview.image_slide)
                else:self.preview.clear('PowerPoint · Original\nVorschau fehlt – Rechtsklick: Vorschau erzeugen' if row.get('preview_error') else 'PowerPoint · Vorschau wird vorbereitet …')
            elif row['kind']=='presentation':load_image(self.preview,row['pages'][sel[0]],self.preview.image_slide)
            elif row['kind']=='image':load_image(self.preview,row['path'],self.preview.image_slide)
            elif row['kind']=='countdown':
                style=countdown_layout(row.get('countdown_layout'))
                self.preview.countdown_slide(t,bg,fg,self.font.get(),style,countdown_image(style))
            elif song_background_path(row) and background_mode(self.output_profiles,self.monitor_output)!='text':
                payload=self.slide_payload(row,h,t,bg,fg,self.monitor_output,sel[0])
                load_image(self.preview,song_background_path(row),lambda image:self.paint_song_output(self.preview,'background',image,payload,row.get('rich_runs'),preview=True))
            elif row['kind']=='media':
                from media_library import poster
                image=poster(row['path'])
                if image:load_image(self.preview,image,self.preview.image_slide)
                else:self.preview.clear(('Video' if row['media_type']=='video' else 'Audio')+' · '+row['title']+' (Vorschau stumm)')
            else:self.preview.text_slide(*self.slide_payload(row,h,t,bg,fg,self.monitor_output,sel[0]),rich_runs=row.get('rich_runs'))
        except Exception as e:self.preview.clear('Vorschau nicht verfügbar');self.status.set(str(e))
    def output_screens(self,active,*,allow_missing=False):
        assignments=self.cfg.get('display_assignments',{})
        try:
            if not any(assignments.get(n) for n in active):return {}
            if allow_missing:
                try:screens=list_displays()
                except ValueError:
                    self._display_notice_screens=None
                    screens=[]
                else:self._display_notice_screens=screens
                return resolve_live_outputs(assignments,active,screens,self.windows)
            return resolve_outputs(assignments,active,list_displays())
        except ValueError as exc:
            message=str(exc)
            for n in active:
                if message.startswith(n+':'):message=self.output_name(n)+message[len(n):];break
            raise ValueError(message) from exc
    def prepare_live_output(self,n,screens):
        if n not in screens or screens[n] is not None:
            return self.window(n,screens.get(n),checked=True)
        # An unmapped canvas retains the exact renderer payload for the
        # internal live monitor, but never opens a new OS window.
        surfaces=vars(self).setdefault('_offline_surfaces',{})
        if n not in surfaces:
            surfaces[n]=SlideSurface(self.r,preview=True)
        view=surfaces[n]
        view.set_output_size(self.output_format_size(n))
        view.set_output_clock(self.output_clock_layout(n));view.cancel_clock()
        return None,view
    def update_live_monitor_title(self,active=None):
        # The heading describes the live routing, not the number of preview
        # panels. Identical images can share a panel without hiding a target.
        if active is not None:self._live_route_ids=tuple(active)
        ids=vars(self).get('_live_route_ids',())
        profiles=vars(self).get('output_profiles')
        names=output_names(ids,profiles) if profiles is not None else [self.output_name(n) for n in ids]
        label=' / '.join(names) if names else self.output_name(self.monitor_output)
        self.live_monitor_title.set('Live · '+label)
    def remember_live_route(self,active,screens):
        self._live_route_ids=tuple(active)
        self._offline_live_ids={n for n in active if n in screens and screens[n] is None}
    def live_route_status(self,title,active):
        App.update_live_monitor_title(self,active)
        offline=vars(self).get('_offline_live_ids',set())
        message='Live: '+title+' · '+', '.join(output_names(active,self.output_profiles))
        if offline:message+=' · Nur intern: '+', '.join(output_names([n for n in active if n in offline],self.output_profiles))+' (Bildschirm nicht verbunden)'
        self.status.set(message)
    def remember_manual_output_geometry(self,n,w):
        # Never replace an assigned display or a newly edited setting with a live window position.
        if n not in self.geometry or self.cfg.get('display_assignments',{}).get(n):return
        if not w.winfo_exists() or w.state()!='normal' or w.overrideredirect() or w.attributes('-fullscreen'):return
        if self.geometry[n].get()!=getattr(w,'configured_geometry',None):return
        actual=w.geometry()
        if w.winfo_width()>1 and w.winfo_height()>1:
            self.geometry[n].set(actual);w.configured_geometry=actual
    def close_output(self,n):
        self._live_route_ids=tuple(key for key in vars(self).get('_live_route_ids',()) if key!=n)
        entry=self.windows.pop(n,None)
        if entry:self.remember_manual_output_geometry(n,entry[0])
        if entry and entry[0].winfo_exists():entry[0].destroy()
        if getattr(self,'media_playback',None) is not None:
            self.media_outputs=[key for key in self.media_outputs if key!=n]
            if not self.media_outputs:
                self.stop_media();self.live_output_id=self.monitor_output
                self.refresh_monitor_formats();self.live.set_output_clock(None);self.live.clear()
                self.live_name.set('Keine Ausgabe');self.parts.mark_live(None,None)
            elif self.live_output_id not in self.media_outputs:
                self.live_output_id=self.monitor_output if self.monitor_output in self.media_outputs else self.media_outputs[0]
                self.refresh_monitor_formats()
                source=self.windows[self.live_output_id][1]
                self.copy_song_surface(self.live,source)
        elif getattr(self,'song_live_ids',[]):
            self.song_live_ids=[key for key in self.song_live_ids if key!=n]
            remaining={key:entry for key,entry in self.windows.items() if entry[0].winfo_exists()}
            if remaining and self.song_live_ids:self.sync_song_live_monitors(remaining,self.song_live_ids)
            else:
                self.live_output_id=self.monitor_output
                self.direction_monitor_layout('live',False)
                self.refresh_monitor_formats()
                self.live.set_output_clock(None);self.live.clear();self.live_name.set('Keine Ausgabe');self.parts.mark_live(None,None)
        elif getattr(self,'live_countdown_row',None) is not None:
            remaining=[key for key in getattr(self,'countdown_outputs',[]) if key in self.windows and self.windows[key][0].winfo_exists()]
            if not remaining:
                self.stop_timer();self.live_output_id=self.monitor_output
                self.refresh_monitor_formats();self.live.set_output_clock(None);self.live.clear()
                self.live_name.set('Keine Ausgabe');self.parts.mark_live(None,None)
            elif n==self.live_output_id:
                self.live_output_id=self.monitor_output if self.monitor_output in remaining else remaining[0]
                self.refresh_monitor_formats()
                self.copy_song_surface(self.live,self.windows[self.live_output_id][1])
        elif n==(getattr(self,'live_output_id',None) or self.monitor_output):
            self.live_output_id=self.monitor_output
            self.refresh_monitor_formats()
            self.live.set_output_clock(None);self.live.clear();self.live_name.set('Keine Ausgabe');self.parts.mark_live(None,None)
        session=self.combo_session
        if session is not None:
            session['active']=[key for key in session['active'] if key!=n]
            if not session['active']:self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        if not self.windows:self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        App.update_live_monitor_title(self)
    def close_all_outputs(self,event=None):
        if not self.stop_native(self.close_all_outputs):return "break"
        for n in list(self.windows):self.close_output(n)
        if vars(self).get('_offline_live_ids'):
            self.black()
        if getattr(self,'audio_owner',None) is not None:self.clear_audio()
        self.r.deiconify();self.r.lift()
        self.status.set('Alle Ausgabefenster geschlossen')
        return 'break'
    def watch_displays(self):
        self.display_watch_job=None
        try:
            tracked=[(n,w,getattr(w,'assigned_screen',None)) for n,(w,_) in list(self.windows.items()) if w.winfo_exists()]
            configured=any(self.cfg.get('display_assignments',{}).values())
            # Also check topology before any output window opens so the
            # operator knows that the live view is internal-only.
            if tracked or configured or vars(self).get('live_offline_banner') is not None:
                try:
                    screens=list_displays()
                    self.remember_screen_sizes(screens)
                    signature=tuple(sorted((s['id'],s['x'],s['y'],s['width'],s['height'],s['primary']) for s in screens))
                    self._display_notice_screens=screens
                except Exception:
                    screens=[];signature=None
                    self._display_notice_screens=None
                previous=getattr(self,'display_signature',None)
                self.display_signature=signature
                by_id={s['id']:s for s in screens}
                closed=[]
                for n,w,assigned in tracked:
                    fullscreen=bool(w.overrideredirect() or w.attributes('-fullscreen'))
                    unsafe=assigned is not None and by_id.get(assigned['id'])!=assigned
                    unsafe=unsafe or (fullscreen and assigned is None and (signature is None or (previous is not None and signature!=previous)))
                    if getattr(self,"native_session",None) is not None and n==self.native_target:
                        # AppKit may report different screens in Office's
                        # Spaces. Only physical CoreGraphics presence matters.
                        online_ids=set(by_id) if assigned and (assigned['id'] in by_id or (sys.platform=='win32' and not assigned['id'].startswith('mac:') and by_id)) else mac_online_display_ids() if assigned else None
                        unsafe=self.native_display_disconnected(assigned,online_ids)
                        if unsafe:self.native_display_lost()
                    if unsafe:
                        self.close_output(n);closed.append(self.output_name(n))
                if tracked or configured:
                    self.sync_output_visibility()
                    self.refresh_monitor_formats()
                else:App.update_live_output_notice(self)
                if closed:
                    if getattr(self,'native_session',None) is None:
                        self.r.deiconify();self.r.lift()
                    self.status.set('Bildschirm getrennt oder geändert: '+', '.join(closed)+' · Ausgabe geschlossen. Erneut Live anzeigen zum Starten.')
        finally:
            if not self.close_pending:self.display_watch_job=self.r.after(500,self.watch_displays)
    def window(self,n,screen=None,checked=False):
        if not checked:screen=self.output_screens([n]).get(n)
        if n not in self.windows or not self.windows[n][0].winfo_exists():
            w=tk.Toplevel(self.r);w.title(self.output_name(n));w.configured_geometry=self.geometry[n].get();w.geometry(w.configured_geometry)
            w.attributes('-topmost',self.output_control_options()['topmost'] and not self.outputs_released)
            view=SlideSurface(w);view.pack(fill='both',expand=True);view.clear()
            def leave_full(e=None):
                w.attributes('-fullscreen',False);w.overrideredirect(False);w.geometry(self.geometry[n].get())
                w.assigned_screen=None
                return 'break'
            def toggle_full(e=None):
                if w.overrideredirect() or w.attributes('-fullscreen'):return leave_full()
                target=self.output_screens([n]).get(n)
                if target:
                    try:place_display(w,target);w.assigned_screen=target
                    except Exception:self.close_output(n);raise
                else:
                    screens=list_displays()
                    self.display_signature=tuple(sorted((s['id'],s['x'],s['y'],s['width'],s['height'],s['primary']) for s in screens))
                    w.attributes('-fullscreen',True)
                return 'break'
            w.bind('<F11>',lambda e:self.guarded(toggle_full))
            w.bind('<Escape>',lambda e:(self.close_output(n),'break')[1])
            w.assigned_screen=None
            def close():self.close_output(n)
            w.protocol('WM_DELETE_WINDOW',close);self.windows[n]=(w,view)
            view.bind('<Configure>',lambda e:self.output_view_resized(n,view),add='+')
        w,v=self.windows[n]
        v.set_output_clock(self.output_clock_layout(n))
        if screen is not None and getattr(w,'assigned_screen',None)!=screen:
            try:place_display(w,screen);w.assigned_screen=screen
            except Exception:
                self.close_output(n);raise
        elif screen is None and getattr(w,'assigned_screen',None) is not None:
            w.attributes('-fullscreen',False);w.overrideredirect(False);w.geometry(self.geometry[n].get());w.assigned_screen=None
        if not (self.native_session is not None and n==self.native_target):
            w.attributes('-topmost',self.output_control_options()['topmost'] and not self.outputs_released)
            if self.outputs_released:w.withdraw()
        self.refresh_monitor_formats()
        return w,v
    def stop_camera(self):
        if self.job is not None:self.r.after_cancel(self.job);self.job=None
        if self.cam_stop is not None:self.cam_stop.set();self.cam_stop=None
    format_combo_timer=staticmethod(format_timer)
    def combo_image(self,visual):
        from collections import OrderedDict
        from PIL import Image,ImageOps
        path=Path(visual['path']).absolute()
        stat=path.stat()
        key=(path,stat.st_mtime_ns,stat.st_size,stat.st_ctime_ns)
        if not hasattr(self,'_static_image_cache'):self._static_image_cache=OrderedDict()
        cache=self._static_image_cache
        if key in cache:
            cache.move_to_end(key);return cache[key]
        with Image.open(path) as im:
            result=ImageOps.exif_transpose(im).convert('RGB');result.thumbnail((4096,4096))
        # Share decoded, read-only originals across the projector, preview
        # and successive song slides. Bound memory, and invalidate edited files.
        for old in list(cache):
            if old[0]==path:del cache[old]
        cache[key]=result
        while len(cache)>1 and (len(cache)>8 or sum(im.width*im.height*3 for im in cache.values())>64*1024*1024):
            cache.popitem(last=False)
        return result
    def draw_combo_view(self,view,row,content,image,head,body,bg,fg,n,settings=None,index=0):
        from song_settings import without_next_slide
        if settings is None:payload=without_next_slide(self.slide_payload(content,head,body,bg,fg,n,index,**({'apply_background':False} if background_mode(getattr(self,'output_profiles',[]),n)!='standard' else {})))
        else:
            saved=settings[n]
            payload=(saved[0],body,*saved[2:])
        view.combination_slide(image,row['layout'],int(row.get('ratio',50)),row.get('reverse',False),
            *payload[:7],content.get('rich_runs'),transparency=row.get('transparency',0),footer=payload[-1])
    def combo_views(self,session):
        for n in session['active']:
            entry=self.windows.get(n)
            if entry and entry[0].winfo_exists():
                yield n,entry[1]
            if n==self.monitor_output:yield n,self.live
    def paint_combo(self,session):
        if self.combo_session is not session:return
        for n,view in self.combo_views(session):
            self.draw_combo_view(view,session['layout'],session['content'],session['image'],session['head'],session['body'],session['bg'],session['fg'],n,session['settings'])
    def combo_camera_frame(self,session,image):
        if self.combo_session is not session:return
        session['image']=image
        for _,view in self.combo_views(session):view.combination_frame(image)
        i=self.idx()
        if i is not None and self.rows[i] is session['row'] and self.preview.mode=='combination':self.preview.combination_frame(image)
    def combo_camera_error(self,session,message):
        if self.combo_session is not session:return
        session['image']=None
        self.paint_combo(session);self.status.set('Kamera nicht verfügbar · '+str(message)+' · Text bleibt sichtbar')
    def combo_timer_tick(self,session):
        import time
        self.timer_job=None
        if self.combo_session is not session:return
        remaining=max(0,session['deadline']-time.monotonic())
        body=format_timer(remaining)
        if body!=session['body']:
            session['body']=body;self.paint_combo(session)
        if remaining>0:self.timer_job=self.r.after(200,lambda:self.combo_timer_tick(session))
    def go_combination(self,row,head,body,active,screens,bg,fg,index):
        import copy,time
        try:
            visual,content=combination_parts(row)
            old=self.combo_session
            reuse=old is not None and old['row'] is row
            image=old['image'] if reuse else (self.combo_image(visual) if visual['kind']=='image' else None)
            for n in active:
                if n not in screens or screens[n] is not None:self.window(n,screens.get(n),checked=True)
        except Exception as e:self.status.set('Kombination nicht verfügbar: '+str(e));return
        if not reuse:
            self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
            session={'row':row,'layout':{k:copy.deepcopy(row[k]) for k in ('layout','ratio','reverse','transparency') if k in row},'content':copy.deepcopy(content),'image':image,'deadline':None}
            self.combo_session=session
        else:session=old
        App.remember_live_route(self,active,screens)
        self.refresh_monitor_formats()
        self.live.set_output_clock(self.output_clock_layout(self.monitor_output) if self.monitor_output in active else None)
        from song_settings import without_next_slide
        session.update(active=list(active),head=head,body=body,bg=bg,fg=fg,settings={n:without_next_slide(self.slide_payload(content,head,body,bg,fg,n,index,**({'apply_background':False} if background_mode(getattr(self,'output_profiles',[]),n)!='standard' else {}))) for n in active})
        if content['kind']=='countdown':
            if session['deadline'] is None:session['deadline']=self.countdown_deadline(row if 'seconds' in row else content)
            session['body']=format_timer(max(0,session['deadline']-time.monotonic()))
        for n in self.targets:
            if n not in active:
                if n in self.windows and self.windows[n][0].winfo_exists():self.windows[n][1].clear()
                if n==self.monitor_output:self.live.clear();self.live_name.set('Schwarz');self.parts.mark_live(None,None)
        self.paint_combo(session)
        if self.monitor_output in active:self.live_name.set(row.get('title','Kombination'));self.parts.mark_live(row,index)
        if visual['kind']=='camera' and (not reuse or self.cam_stop is None):
            self.start_camera(visual.get('device',0),active,on_frame=lambda im:self.combo_camera_frame(session,im),on_error=lambda message:self.combo_camera_error(session,message))
        if content['kind']=='countdown' and not reuse:self.combo_timer_tick(session)
        App.live_route_status(self,row.get('title',''),active)
        from media_library import queue_recent_media
        queue_recent_media(self,row)
    def go_song(self,row,head,body,index,selected,bg,fg):
        active=direction_active_outputs(row,selected)
        if not active:
            # No visual content: blank existing outputs without opening new ones.
            self.black()
            self.status.set('Bildregie · Keine Ausgabe' if direction_enabled(row) and selected else 'Kein Ausgabebildschirm gewählt')
            return
        try:
            screens=self.output_screens(active,allow_missing=True)
            specs={n:self.image_direction(row,index,n) for n in active}
            images={}
            # Decode every required image before altering any live output.
            for mode,path in specs.values():
                if mode in ('image','both','background') and path not in images:
                    images[path]=self.combo_image({'path':path})
            prepared={n:App.prepare_live_output(self,n,screens) for n in active}
        except Exception as e:
            self.status.set('Bildregie / Ausgabe: '+str(e));return
        track=playback_track(row)
        keep_audio=track is not None and getattr(self,'audio_owner',None) is row and self.audio_track==track
        self.combo_session=None
        if keep_audio:self.stop_media(keep_audio=True)
        else:self.stop_media()
        self.stop_camera();self.stop_timer()
        # Map/Configure repaint new surfaces. Do not drain queued thumbnail
        # work before painting existing live outputs.
        for n in self.targets:
            if n not in prepared:
                if n in self.windows and self.windows[n][0].winfo_exists():self.windows[n][1].clear()
                continue
            _,v=prepared[n]
            mode,path=specs[n]
            payload=self.slide_payload(row,head,body,bg,fg,n,index) if mode in ('lyrics','both','background') else None
            self.paint_song_output(v,mode,images.get(path),payload,row.get('rich_runs'))
        App.remember_live_route(self,active,screens)
        self.song_live_ids=list(active)
        monitors={n:entry for n,entry in self.windows.items() if entry[0].winfo_exists()}
        monitors.update(prepared)
        self.sync_song_live_monitors(monitors,active)
        self.live_name.set(row.get('title','Live'));self.parts.mark_live(row,index)
        App.live_route_status(self,row.get('title',''),active)
        if track is not None and not keep_audio:self.arm_audio(row,track)

    def stop_media(self,keep_audio=False):
        if not keep_audio and getattr(self,'audio_owner',None) is not None:
            self.clear_audio()
            if not getattr(self,'close_pending',False) and getattr(self,'audio_selected',None) is not None:self.sync_audio_selection(self.audio_selected)
        session=getattr(self,'media_playback',None)
        self.media_playback=None;self.media_outputs=[]
        if session is not None:
            try:session.close()
            finally:
                if hasattr(self,'media_controls'):self.media_controls.pack_forget()

    def stop_media_live(self):
        if getattr(self,'media_playback',None) is None:return
        outputs=list(self.media_outputs)
        self.stop_media()
        for n in outputs:
            entry=self.windows.get(n)
            if entry and entry[0].winfo_exists():entry[1].clear()
        self.live.clear();self.live_name.set('Medienwiedergabe gestoppt')
        self.parts.mark_live(None,None);self.status.set('Medienwiedergabe gestoppt')

    def pause_media(self):
        session=getattr(self,'media_playback',None)
        if session is not None:
            try:self.media_pause_button.configure(text='Weiter' if session.pause() else 'Pause')
            except Exception as exc:self.stop_media_live();self.status.set('Medienfehler: '+str(exc))

    def set_media_volume(self,value):
        session=getattr(self,'media_playback',None)
        if session is not None:session.set_volume(float(value))

    def set_media_loop(self):
        session=getattr(self,'media_playback',None)
        if session is not None:session.loop=self.media_loop.get()

    def go_media(self,row,active,screens,index):
        from media_playback import MediaPlayback,player_factory
        from media_library import validate_av
        try:
            validate_av(row);factory=player_factory()
            prepared={n:self.window(n,screens.get(n),checked=True) for n in active if n not in screens or screens[n] is not None}
            for w,_ in prepared.values():w.update_idletasks()
        except Exception as exc:self.status.set('Medienausgabe: '+str(exc));return
        self.song_live_ids=[];self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        self.media_outputs=list(active)
        App.remember_live_route(self,active,screens)
        from media_library import playback_options
        volume,loop=playback_options(row)
        self.media_volume.set(volume);self.media_loop.set(loop)
        self.direction_monitor_layout('live',False)
        self.live_output_id=self.monitor_output if self.monitor_output in active else active[0]
        self.refresh_monitor_formats()
        self.live.set_output_clock(self.output_clock_layout(self.live_output_id))
        self.live.clear()
        for n in self.targets:
            entry=self.windows.get(n)
            if entry and entry[0].winfo_exists():entry[1].clear()
        if row['media_type']=='audio':self.live.clear('Audio · '+row['title'])
        def draw(image):
            for n in self.media_outputs:
                entry=self.windows.get(n)
                if entry and entry[0].winfo_exists():entry[1].image_slide(image)
            self.live.image_slide(image)
        def finished(error):
            self.stop_media()
            self.media_controls.pack_forget()
            self.live_name.set(('Medienfehler' if error else 'Wiedergabe beendet')+' · '+row['title'])
            self.parts.mark_live(None,None)
            self.status.set('Medienfehler: '+error if error else 'Wiedergabe beendet')
        try:
            session=MediaPlayback(self.r,row,draw,finished,volume=self.media_volume.get(),
                                  loop=self.media_loop.get(),factory=factory)
            self.media_playback=session;session.start()
        except Exception as exc:
            self.stop_media();finished(str(exc));return
        self.media_pause_button.configure(text='Pause');self.media_controls.pack(fill='x',pady=(4,0))
        self.live_name.set(row['title']);self.parts.mark_live(row,index)
        App.live_route_status(self,row['title'],active)
        from media_library import queue_recent_media
        queue_recent_media(self,row)

    def go(self):
        if self.close_pending:return
        if getattr(self,"outputs_released",False) is True:
            self.status.set("Ausgaben freigegeben · zuerst Ausgaben übernehmen");return
        i=self.idx();sel=self.parts.curselection()
        if i is None or not sel or sel[0]>=len(self.slides):return
        row=self.rows[i];h,t=self.slides[sel[0]];active=self.row_outputs(row);bg,fg=self.colors()
        if getattr(self,'native_session',None) is not None:
            if self.native_session.row is row:return self.native_retry_start()
            if not self.stop_native(self.go):return
        self.native_held_row=None
        if is_audio(row):return self.go_audio(row)
        if row['kind']=='song':
            return self.go_song(row,h,t,sel[0],active,bg,fg)
        if not active:self.black();self.status.set('Kein Ausgabebildschirm gewählt');return
        try:screens=self.output_screens(active,allow_missing=True)
        except Exception as e:self.status.set(str(e));return
        native_preview=row['kind']=='native_presentation'
        if native_preview and any(n not in screens or screens[n] is not None for n in active):
            return self.start_native(row,active,screens)
        if row['kind']=='media':return self.go_media(row,active,screens,sel[0])
        if row['kind']=='combination':
            self.song_live_ids=[]
            self.live_output_id=self.monitor_output
            self.refresh_monitor_formats()
            self.direction_monitor_layout('live',False)
            return self.go_combination(row,h,t,active,screens,bg,fg,sel[0])
        # Decode an image before changing the current live output.
        image=None;template_page=None;timer_style=None
        if row['kind']=='countdown':
            try:
                timer_style=countdown_layout(row.get('countdown_layout'));image=countdown_image(timer_style)
            except Exception as e:self.status.set(str(e));return
        if row['kind']=='template':
            try:
                template_page=template_pages(row)[sel[0]]
                if not template_page['entries']:raise ValueError('Vorlage enthält keine Einträge.')
            except Exception as e:self.status.set(str(e));return
        if native_preview:
            from native_powerpoint import native_preview_pages
            pages=native_preview_pages(row)
            if not pages:
                if row.get('preview_error'):
                    self.status.set('PowerPoint-Standbild fehlt · Rechtsklick: Vorschau erzeugen · '+row['preview_error'])
                else:
                    self.request_native_previews(row)
                    self.status.set('PowerPoint-Vorschau wird vorbereitet · anschließend erneut Live anzeigen')
                return
            try:image=self.combo_image({'path':pages[sel[0]]})
            except Exception as e:self.status.set('PowerPoint-Vorschau nicht verfügbar: '+str(e));return
        if row['kind'] in ('image','presentation'):
            try:
                path=presentation_pages(row)[sel[0]] if row['kind']=='presentation' else row['path']
                image=self.combo_image({'path':path})
            except Exception as e:self.status.set('Bild nicht verfügbar: '+str(e));return
        try:
            prepared={n:App.prepare_live_output(self,n,screens) for n in active}
            if timer_style is not None:deadline=self.countdown_deadline(row)
        except Exception as e:
            self.status.set('Ausgabefenster nicht verfügbar: '+str(e));return
        self.song_live_ids=[]
        self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        App.remember_live_route(self,active,screens)
        self.live_output_id=(self.monitor_output if self.monitor_output in active else active[0]) if timer_style is not None or native_preview else self.monitor_output
        self.refresh_monitor_formats()
        self.direction_monitor_layout('live',False)
        self.live.set_output_clock(self.output_clock_layout(self.live_output_id) if self.live_output_id in active else None)
        for n in self.targets:
            if n not in active:
                if n in self.windows and self.windows[n][0].winfo_exists():self.windows[n][1].clear()
                if n==self.live_output_id:self.live.clear();self.live_name.set('Schwarz');self.parts.mark_live(None,None)
                continue
            w,v=prepared[n]
            if w is not None:w.update_idletasks()
            payload=self.slide_payload(row,h,t,bg,fg,n,sel[0])
            if timer_style is not None:v.countdown_slide(format_timer(max(0,deadline-time.monotonic())),bg,fg,self.font.get(),timer_style,image)
            elif template_page is not None:v.template_slide(template_page)
            elif image is not None:v.image_slide(image)
            else:v.text_slide(*payload,rich_runs=row.get('rich_runs'))
            if n==self.live_output_id:
                if timer_style is not None:self.live.countdown_slide(format_timer(max(0,deadline-time.monotonic())),bg,fg,self.font.get(),timer_style,image)
                elif template_page is not None:self.live.template_slide(template_page)
                elif image is not None:self.live.image_slide(image)
                else:self.live.text_slide(*payload,rich_runs=row.get('rich_runs'))
                self.live_name.set(row.get('title','Live'));self.parts.mark_live(row,sel[0])
        if row['kind'] in TEXT_KINDS and any(background_mode(self.output_profiles,n)!='standard' for n in self.targets):
            self.song_live_ids=list(active)
            monitors={n:entry for n,entry in self.windows.items() if entry[0].winfo_exists()}
            monitors.update(prepared)
            self.sync_song_live_monitors(monitors,active)
            self.live_name.set(row.get('title','Live'));self.parts.mark_live(row,sel[0])
        if row['kind']=='camera':self.start_camera(row.get('device',0),active)
        elif row['kind']=='countdown':
            self.live_countdown_row=row
            self.start_timer(int(row['seconds']),active,bg,fg,deadline=deadline,layout=timer_style,image=image)
        App.live_route_status(self,row.get('title',''),active)
        if native_preview:
            self.live_monitor_title.set('Live · '+' / '.join(self.output_name(n) for n in active)+' · PowerPoint (Standbild-Vorschau)')
            self.status.set('PowerPoint · Nur interne Standbild-Vorschau · Folie '+str(sel[0]+1)+'/'+str(len(self.slides)))
        from media_library import queue_recent_media
        queue_recent_media(self,row)
    def next(self):
        if getattr(self,'native_session',None) is not None:return self.native_submit('next')
        if getattr(self,'native_held_row',None) is not None:return
        sel=self.parts.curselection()
        if sel and sel[0]+1<len(self.slides):self.step_live(sel[0]+1)
    def previous(self):
        if getattr(self,'native_session',None) is not None:return self.native_submit('previous')
        if getattr(self,'native_held_row',None) is not None:return
        sel=self.parts.curselection()
        if sel and sel[0]>0:
            self.step_live(sel[0]-1)
    def step_live(self,index):
        self.parts.selection_clear(0,'end');self.parts.selection_set(index);self.parts.see(index)
        self.go()
        # Only the newest selection needs a preview during rapid stepping.
        if getattr(self,'_live_preview_job',None) is None:
            def refresh():
                self._live_preview_job=None
                if not self.close_pending:self.preview_slide()
            self._live_preview_job=self.r.after_idle(refresh)
    def black(self):
        if not self.stop_native(self.black):return
        self.native_held_row=None
        self._offline_live_ids=set()
        self._live_route_ids=()
        self.song_live_ids=[]
        self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        for w,v in self.windows.values():
            if w.winfo_exists():v.clear()
        self.live_output_id=self.monitor_output
        self.refresh_monitor_formats()
        self.direction_monitor_layout('live',False);self.direction_panels['live'][1].set_output_clock(None);self.direction_panels['live'][1].clear()
        self.live.set_output_clock(self.output_clock_layout(self.monitor_output) if self.monitor_output in self.windows else None)
        self.live.clear();self.live_name.set('Schwarz');self.parts.mark_live(None,None);self.status.set('Ausgaben schwarz · dauerhaft konfigurierte Uhren bleiben sichtbar')
    def note(self):
        self.note_editor()
    def add_bible(self):
        self.bible_browser(BOOKS)
    def add_camera(self):
        self.camera_dialog()
    def start_camera(self,d,active,on_frame=None,on_error=None):
        import threading, queue,time
        from camera_tools import configure_camera_capture,camera_poll_delay
        stop=threading.Event();self.cam_stop=stop
        frames=queue.Queue(maxsize=1)
        def publish(value):
            if stop.is_set():return
            try:frames.get_nowait()
            except queue.Empty:pass
            try:frames.put_nowait(value)
            except queue.Full:pass
        def read():
            cap=None
            try:
                import cv2
                from PIL import Image
                source,backend=camera_source(d)
                if stop.is_set():return
                cap=cv2.VideoCapture(source,backend) if backend is not None else cv2.VideoCapture(source)
                if not cap.isOpened():raise ValueError('Kamera nicht verfügbar (ggf. durch OBS belegt)')
                configure_camera_capture(cap,cv2,source)
                while not stop.is_set():
                    ok,frame=cap.read()
                    if not ok:raise ValueError('Kamera unterbrochen')
                    if frame.shape[1]>1920:
                        h,w=frame.shape[:2];frame=cv2.resize(frame,(1920,max(1,h*1920//w)))
                    publish(('frame',Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))))
            except Exception as e:publish(('error',str(e)))
            finally:
                if cap is not None:cap.release()
        threading.Thread(target=read,daemon=True,name='worship-camera').start()
        def tick():
            self.job=None
            if stop.is_set():return
            began=time.monotonic()
            try:kind,data=frames.get_nowait()
            except queue.Empty:kind=None;data=None
            if kind=='error':
                self.stop_camera()
                if on_error is not None:on_error(data);return
                for n in active:
                    if n in self.windows and self.windows[n][0].winfo_exists():self.windows[n][1].clear()
                if self.monitor_output in active:self.live.clear();self.live_name.set('Kamera nicht verfügbar');self.parts.mark_live(None,None)
                self.status.set(data);return
            if kind=='frame' and on_frame is not None:on_frame(data)
            elif kind=='frame':
                for n in active:
                    if n in self.windows:
                        w,v=self.windows[n]
                        if w.winfo_exists():v.camera_frame(data)
                if self.monitor_output in active:self.live.camera_frame(data)
            if not stop.is_set():
                self.job=self.r.after(camera_poll_delay((time.monotonic()-began)*1000,kind=='frame'),tick)
        tick()
    def settings(self):self.display_settings()
    def design(self):
        from tkinter import colorchooser, font as tkfont
        w=self.dialog_window('Präsentationsdesign','Farben und Schrift für die Ausgabe anpassen.',(600,540))
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        bg=tk.StringVar(master=w,value=self.bg.get());fg=tk.StringVar(master=w,value=self.fg.get())
        family=tk.StringVar(master=w,value=self.font.get());size=tk.StringVar(master=w,value=str(self.size.get()))
        # Keep the existing stored theme identifier for compatibility with saved plans.
        custom='Benutzerdefiniert'
        saved_theme=self.cfg.get('presentation_theme','Studio')
        theme=tk.StringVar(master=w,value=custom if saved_theme=='Eigenes' else saved_theme)
        # List the fonts actually available to Tk on this computer.
        families=sorted({name for name in tkfont.families(root=w) if name and not name.startswith('@')},key=str.casefold)
        current=family.get()
        if current and current not in families:families.insert(0,current)
        if not families:families=['TkDefaultFont']
        if not current:family.set(families[0])
        sample_font=tkfont.Font(root=w,family=family.get(),size=20)
        sample=tk.Label(f,text='Dein Präsentationstext',bg=bg.get(),fg=fg.get(),font=sample_font,pady=30,wraplength=460)
        sample.pack(fill='x',pady=(0,14))
        line=ttk.Frame(f);line.pack(fill='x',pady=5)
        ttk.Label(line,text='Standarddesign').pack(side='left')
        ttk.Combobox(line,textvariable=theme,values=list(self.theme_names)+[custom],state='readonly',width=20).pack(side='right')
        color_controls=[]
        palette=self.ui_palette
        style=ttk.Style(w)
        style.map('DesignColor.TButton',foreground=[('disabled',palette['muted'])],
                  background=[('disabled',palette['well']),('active',palette['raised'])])
        def preview_theme(*args):
            editable=theme.get()==custom
            colors=THEMES.get(theme.get(),[bg.get(),fg.get()]);sample.configure(bg=colors[0],fg=colors[1])
            for label,button,swatch,var in color_controls:
                label.configure(style='TLabel' if editable else 'DialogMuted.TLabel')
                button.configure(state='normal' if editable else 'disabled')
                swatch.configure(bg=var.get() if editable else palette['well'],
                                 fg=contrast(var.get()) if editable else palette['muted'])
        def update_sample(*args):
            try:n=int(size.get())
            except ValueError:return
            if 18<=n<=90:sample_font.configure(family=family.get(),size=max(10,round(n*.45)))
        family.trace_add('write',update_sample);size.trace_add('write',update_sample)
        update_sample()
        for label,v in [('Hintergrund',bg),('Textfarbe',fg)]:
            line=ttk.Frame(f);line.pack(fill='x',pady=4)
            title=ttk.Label(line,text=label);title.pack(side='left')
            swatch=tk.Label(line,textvariable=v,bg=v.get(),fg=contrast(v.get()),width=12,pady=4);swatch.pack(side='right',padx=8)
            def choose(v=v):
                if theme.get()!=custom:return
                c=colorchooser.askcolor(v.get(),parent=w)[1]
                if c:v.set(c);preview_theme()
            button=ttk.Button(line,text='Farbe wählen',style='DesignColor.TButton',command=choose);button.pack(side='right')
            color_controls.append((title,button,swatch,v))
        theme.trace_add('write',preview_theme);preview_theme()
        line=ttk.Frame(f);line.pack(fill='x',pady=5)
        ttk.Label(line,text='Schriftart').pack(side='left',padx=(0,12))
        fonts=ttk.Combobox(line,textvariable=family,values=families,state='readonly',width=20,height=14)
        fonts.pack(side='right')
        line=ttk.Frame(f);line.pack(fill='x',pady=5)
        ttk.Label(line,text='Maximale Schriftgröße').pack(side='left')
        font_size_dropdown(line,size,18,90,width=20).pack(side='right')
        ttk.Label(f,text='Die Liste enthält die auf diesem Computer verfügbaren Schriftarten. Die Vorschau aktualisiert sich sofort.',style='DialogMuted.TLabel',wraplength=520).pack(anchor='w',pady=(8,0))
        def apply():
            n=int(size.get())
            if not 18<=n<=90 or not family.get().strip():raise ValueError('Bitte eine Schriftart und Schriftgröße von 18 bis 90 eingeben.')
            self.bg.set(bg.get());self.fg.set(fg.get());self.font.set(family.get());self.size.set(n)
            self.cfg['presentation_theme']='Eigenes' if theme.get()==custom else theme.get()
            self.prefs();self.select();w.destroy()
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x',pady=(12,0))
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=8)
        ttk.Button(buttons,text='Anwenden',style='Accent.TButton',command=lambda:self.guarded(apply)).pack(side='right')
    def store(self,s,overwrite=False):
        s=normalize_song_sections(s)
        title=s['metadata'].get('Title','').strip()
        if not title:raise ValueError('Titel fehlt')
        with self.db:self.db.execute(('INSERT OR REPLACE' if overwrite else 'INSERT OR IGNORE')+' INTO songs VALUES(?,?)',(title,json.dumps(s,ensure_ascii=False)))
    def import_song_file(self):
        path=fd.askopenfilename(parent=self.r,title='Liedtext importieren',filetypes=[('Liedtexte','*.pdf *.txt *.md *.docx *.sng'),('Alle Dateien','*')])
        if not path:return
        def load():
            from lyric_file_import import read_lyrics,read_pdf_song
            from pathlib import Path
            source=Path(path)
            if source.suffix.lower()=='.sng':
                from importer import song
                parsed=song(source.read_bytes())
            elif source.suffix.lower()=='.pdf':
                parsed=read_pdf_song(source)
            else:
                parsed=paste(read_lyrics(source))
            if not parsed.get('sections'):raise ValueError('Kein Liedtext erkannt')
            self.edit_song(parsed,self.r,export_source=source if source.suffix.lower()=='.pdf' else None)
        self.guarded(load)

    def song_metadata_fields(self,parent,metadata=None):
        metadata=metadata or {}
        ttk.Label(parent,text='LIEDINFORMATIONEN',style='DialogSection.TLabel').pack(anchor='w',pady=(0,8))
        grid=ttk.Frame(parent);grid.pack(fill='x',pady=(0,12))
        variables={}
        for i,(key,label) in enumerate((('Title','Titel'),('Author','Text / Autor'),('Composer','Musik'),('CCLI','CCLI-Nummer'),('Copyright','Copyright'),('Publisher','Verlag'))):
            line=ttk.Frame(grid);line.grid(row=i//2,column=i%2,sticky='ew',padx=(0,12) if i%2==0 else (0,0),pady=4)
            ttk.Label(line,text=label,width=13).pack(side='left')
            v=tk.StringVar(master=parent,value=metadata.get(key,''));variables[key]=v
            entry=ttk.Entry(line,textvariable=v);entry.pack(side='left',fill='x',expand=True)
            if key=='Title':title_entry=entry
        grid.columnconfigure(0,weight=1);grid.columnconfigure(1,weight=1)
        return variables,title_entry

    def new(self,assign_row=None):
        w=self.dialog_window('Neues Lied anlegen' if assign_row is not None else 'Lied einfügen','Liedinformationen eingeben, Liedtext einfügen und Abschnitte erkennen lassen.',(960,720))
        w.minsize(720,520)
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        variables,title_entry=self.song_metadata_fields(f,{'Title':assign_row.get('title','')} if assign_row is not None else None)
        ttk.Label(f,text='LIEDTEXT',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Label(f,text='Abschnitte z. B. mit Vers 1, Refrain oder Vers 2 kennzeichnen. Mit -- kannst du Folien trennen.',style='DialogMuted.TLabel',wraplength=680).pack(anchor='w',pady=(4,8))
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        t=tk.Text(holder,width=65,height=12,padx=12,pady=10,wrap='word',undo=True)
        bar=ttk.Scrollbar(holder,command=t.yview);bar.pack(side='right',fill='y')
        t.pack(side='left',fill='both',expand=True);t.configure(yscrollcommand=bar.set)
        def recognize():
            metadata={k:v.get().strip() for k,v in variables.items()}
            parsed=parse_new_song(metadata,t.get('1.0','end-1c'))
            self.edit_song(parsed,w,assign_row=assign_row)
        footer=ttk.Frame(f);footer.pack(fill='x',pady=(12,0))
        ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(footer,text='Erkennen und prüfen',style='Accent.TButton',command=lambda:self.guarded(recognize)).pack(side='right')
        title_entry.focus_set()

    def edit_song(self,s,parent,assign_row=None,export_source=None):
        from editing_tools import validate_song,confirm_duplicate_sections
        w=self.dialog_window('Lied prüfen und korrigieren','Kontrolliere Text, Metadaten und Reihenfolge vor dem Speichern.',(960,740),parent=parent)
        w.minsize(720,550)
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        variables,_=self.song_metadata_fields(f,s['metadata'])
        if s.get('warnings'):
            ttk.Label(f,text='\n'.join(s['warnings']),wraplength=790,style='DialogMuted.TLabel').pack(anchor='w',pady=(0,8))
        ttk.Label(f,text='LIEDTEXT',style='DialogSection.TLabel').pack(anchor='w',pady=(0,5))
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        t=tk.Text(holder,width=65,height=9,wrap='word',padx=10,pady=8,undo=True)
        bar=ttk.Scrollbar(holder,command=t.yview);bar.pack(side='right',fill='y')
        t.pack(side='left',fill='both',expand=True);t.configure(yscrollcommand=bar.set)
        t.insert('1.0','\n\n'.join(x['label']+'\n'+x['text'] for x in s['sections']))
        order=tk.StringVar(master=w,value=', '.join(s['order']))
        ttk.Label(f,text='Abspielreihenfolge (mit Komma)').pack(anchor='w',pady=(10,4))
        ttk.Entry(f,textvariable=order).pack(fill='x')
        export_sng=tk.BooleanVar(master=w,value=export_source is not None)
        if export_source is not None:
            ttk.Checkbutton(f,text='Zusätzlich als .sng-Datei speichern',variable=export_sng).pack(anchor='w',pady=(10,0))
        def save():
            metadata={k:v.get().strip() for k,v in variables.items()}
            x=parse_new_song(metadata,t.get('1.0','end-1c'))
            x['metadata'].update(metadata)
            sequence=[a.strip() for a in order.get().split(',') if a.strip()]
            x=validate_song(s,x['metadata'],x['sections'],sequence,section_key,
                            confirm_duplicates=lambda duplicates:confirm_duplicate_sections(w,duplicates))
            if x is None:return
            if assign_row is not None:
                self.save_assigned_choice(assign_row,x,w,lambda:(w.destroy(),parent.destroy()));return
            if self.db.execute('SELECT 1 FROM songs WHERE title=?',(x['metadata']['Title'],)).fetchone() and not mb.askyesno('Lied vorhanden','Vorhandenes Lied in der Bibliothek ersetzen?',parent=w):return
            title=x['metadata']['Title']
            saved_file=None
            if export_sng.get():
                from lyric_file_import import save_local_sng
                chosen=fd.asksaveasfilename(parent=w,title='Lied als SNG speichern',defaultextension='.sng',
                    initialdir=self.cfg.get('song_folder') or str(export_source.parent),
                    initialfile=export_source.stem+'.sng',filetypes=[('SongBeamer-Lied','*.sng')])
                if not chosen:return
                saved_file=save_local_sng(chosen,x)
            self.store(x,overwrite=True)
            self.append({'title':title,'kind':'song','song':x})
            w.destroy()
            if parent is not self.r:parent.destroy()
            mb.showinfo('Lied erfolgreich gespeichert',f'„{title}“ wurde in der Liedbibliothek gespeichert und zum Ablaufplan hinzugefügt.'+(f'\n\nSNG-Datei: {saved_file}' if saved_file else ''),parent=self.r)
        footer=ttk.Frame(f);footer.pack(fill='x',pady=(12,0))
        ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(footer,text='Speichern & zuordnen' if assign_row is not None else 'Speichern & hinzufügen',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')

    def retry_missing_song(self,row):
        import copy
        folder=self.cfg.get('song_folder','')
        if not folder:
            mb.showinfo('Liederordner','Bitte zuerst in der Liedbibliothek einen Liederordner auswählen.',parent=self.r);return
        self.refresh_song_folder()
        candidate=copy.deepcopy(row)
        if not recover_missing_songs(self.db,folder,[candidate]):
            mb.showwarning('Lied nicht gefunden',candidate.get('warning','Keine eindeutige Datei im Liederordner gefunden.'),parent=self.r);return
        i=next(i for i,x in enumerate(self.rows) if x is row)
        self.record_undo('Lieddatei ergänzt: '+row.get('title',''));self.rows[i]=candidate;self.refresh(i)
        self.status.set('Lied aus Liederordner ergänzt · Live-Ausgabe unverändert')
    def refresh_song_folder(self):
        folder=self.cfg.get('song_folder','')
        if not folder:return 'Kein Ordner verknüpft'
        try:
            count,errors=scan_folder(self.db,folder)
            message=f'{count} Ordnerlieder eingelesen'+(f' · {len(errors)} Dateien nicht lesbar' if errors else '')
        except (OSError,ValueError) as e:message=str(e)
        self.status.set(message);return message
    def library(self,assign_row=None):
        import threading,queue
        from churchtools_client import ChurchTools
        from churchtools_song_preview import PreviewRequests,preferred_file,read_song_preview
        from churchtools_connection import load_connection
        assigning=assign_row is not None
        action='Lied zuordnen' if assigning else 'Zum Ablauf hinzufügen'
        w=self.dialog_window('Liedbibliothek · Lied zuordnen' if assigning else 'Liedbibliothek',
            ('Fehlende Position: '+assign_row.get('title','')+' · Wähle das passende Lied aus der Bibliothek.') if assigning else
            'Lieder finden, ansehen und zum Ablauf hinzufügen.',(1060,740))
        w.minsize(760,520)
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        q=tk.StringVar(master=w);folder=tk.StringVar(master=w,value=self.cfg.get('song_folder',''))
        info=tk.StringVar(master=w);count_text=tk.StringVar(master=w)
        source=tk.StringVar(master=w,value='ChurchTools')
        top=ttk.Frame(f);top.pack(fill='x',pady=(0,8))
        ttk.Label(top,text='QUELLE',style='DialogSection.TLabel').pack(side='left',padx=(0,8))
        from workspace_style import SourceSwitch,LoadingIndicator
        sources=SourceSwitch(top,source,('ChurchTools','Lokale Lieder'),lambda:switch(),self.ui_palette);sources.pack(side='left')
        ttk.Button(top,text='Aktualisieren',command=lambda:self.guarded(lambda:sync(force=True))).pack(side='right')
        folderbar=ttk.Frame(f);folderbar.pack(fill='x',pady=(0,8))
        ttk.Label(folderbar,text='Pfad:',style='DialogMuted.TLabel').pack(side='left',padx=(0,6))
        ttk.Label(folderbar,textvariable=folder,style='DialogMuted.TLabel',wraplength=430).pack(side='left',fill='x',expand=True)
        ttk.Button(folderbar,text='Ordner wählen …',command=lambda:self.guarded(choose_folder)).pack(side='right',padx=3)
        ttk.Button(folderbar,text='Verknüpfung lösen',command=lambda:self.guarded(unlink)).pack(side='right',padx=3)
        filters=ttk.Frame(f);filters.pack(fill='x',pady=(4,8))
        ttk.Label(filters,text='Suche').pack(side='left',padx=(0,6))
        search=ttk.Entry(filters,textvariable=q);search.pack(side='left',fill='x',expand=True,ipady=3)
        ttk.Label(filters,textvariable=count_text,style='DialogMuted.TLabel').pack(side='right',padx=(12,0))
        ttk.Label(f,textvariable=info,style='DialogMuted.TLabel',wraplength=900).pack(anchor='w',pady=(0,6))
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True)
        left=ttk.Frame(body);right=ttk.Frame(body,padding=(12,0,0,0))
        body.add(left,weight=3);body.add(right,weight=2)
        table=ttk.Treeview(left,columns=('title','source'),show='headings',selectmode='browse',height=12)
        table.heading('title',text='Liedtitel');table.heading('source',text='Herkunft')
        table.column('title',width=290,minwidth=150,stretch=True);table.column('source',width=120,minwidth=90,stretch=False)
        sb=ttk.Scrollbar(left,command=table.yview);sb.pack(side='right',fill='y')
        table.pack(fill='both',expand=True);table.configure(yscrollcommand=sb.set)
        loader=LoadingIndicator(table,self.ui_palette)
        ttk.Label(right,text='LIEDVORSCHAU',style='DialogSection.TLabel').pack(anchor='w')
        preview_title=tk.StringVar(master=w,value='Lied auswählen')
        ttk.Label(right,textvariable=preview_title,font=('TkDefaultFont',14,'bold'),wraplength=310).pack(anchor='w',pady=(6,4))
        preview_meta=tk.StringVar(master=w)
        ttk.Label(right,textvariable=preview_meta,style='DialogMuted.TLabel',wraplength=310).pack(anchor='w',pady=(0,6))
        pane=ttk.Frame(right);pane.pack(fill='both',expand=True)
        preview=tk.Text(pane,wrap='word',width=28,height=10,padx=10,pady=8,state='disabled')
        ps=ttk.Scrollbar(pane,command=preview.yview);ps.pack(side='right',fill='y')
        preview.pack(fill='both',expand=True);preview.configure(yscrollcommand=ps.set)
        data=[];catalog=[];cache={};client=None;busy=False;catalog_loading=False
        catalog_loaded=False;catalog_identity=None
        file_options={};preview_errors={};preview_labels={};arrangement_picker=None
        requests=PreviewRequests();preview_job=None;poll_job=None
        def cancel_preview_timer():
            nonlocal preview_job
            if preview_job is not None:
                w.after_cancel(preview_job);preview_job=None
        def close_preview(event):
            if event.widget is w:
                requests.close();cancel_preview_timer()
                if poll_job is not None:w.after_cancel(poll_job)
        w.bind('<Destroy>',close_preview,add='+')
        def current_key():
            row=current()
            return str(row[3]['id']) if row and row[3] else None
        def current():
            try:sel=table.selection()
            except tk.TclError:return None
            return data[int(sel[0])] if sel and sel[0].isdigit() and int(sel[0])<len(data) else None
        def show_text(value):
            preview.configure(state='normal');preview.delete('1.0','end');preview.insert('1.0',value);preview.configure(state='disabled')
        def selected(e=None):
            row=current();requests.select(current_key());cancel_preview_timer()
            if not row:
                preview_title.set('Lied auswählen');preview_meta.set('');show_text('');return
            title,raw,origin,item=row
            preview_title.set(title);preview_meta.set(origin)
            parsed=cache.get(str(item['id'])) if item else (normalize_song_sections(json.loads(raw)) if raw else None)
            if parsed:
                meta=parsed.get('metadata',{})
                preview_meta.set(' · '.join(v for v in (origin,preview_labels.get(str(item['id']),'') if item else '',meta.get('Author',''),meta.get('CCLI','')) if v))
                show_text('\n\n'.join(part['label']+'\n'+part['text'] for part in parsed.get('sections',[])))
            elif item:
                key=str(item['id'])
                if key in preview_errors:show_text(preview_errors[key]+'\n\nMit „Liedtext neu laden“ erneut versuchen.')
                elif client is None:show_text('ChurchTools ist nicht verbunden. Bitte Verbindung prüfen.')
                else:show_text('Liedtext wird aus ChurchTools geladen …')
            else:show_text('Kein Liedtext vorhanden.')
            schedule_preview()
        def schedule_preview():
            nonlocal preview_job
            if requests.closed:return
            cancel_preview_timer()
            key=current_key()
            if key is None or client is None or key in cache or key in preview_errors or busy or requests.active is not None or arrangement_picker is not None:return
            def load():
                nonlocal preview_job
                preview_job=None
                if current_key()==key:get_song(lambda *_:None,automatic=True)
            preview_job=w.after(220,load)
        def resume_preview():
            if requests.closed or busy or arrangement_picker is not None:return
            pending=requests.take_pending()
            if pending:
                key,done,force=pending
                if current_key()==key:
                    get_song(done,force=force);return
            schedule_preview()
        def update_catalog_indicator():
            if catalog_loading and source.get()=='ChurchTools' and not catalog_loaded:
                count_text.set('Lädt …')
                info.set('ChurchTools wird abgefragt …')
                loader.show()
            else:
                loader.hide()
                count_text.set(f'{len(data)} Lieder')
                if catalog_loading and source.get()=='ChurchTools':
                    info.set('ChurchTools wird aktualisiert …')
        def refresh(*args):
            data.clear();table.delete(*table.get_children())
            if source.get()=='ChurchTools':
                term=q.get().strip().casefold()
                for item in sorted(catalog,key=lambda x:str(x.get('name') or x.get('title') or '').casefold()):
                    title=str(item.get('name') or item.get('title') or 'Unbenanntes Lied')
                    if not term or term in title.casefold():data.append((title,None,'ChurchTools',item))
            else:
                data.extend((title,raw,origin,None) for title,raw,origin in library_entries(self.db,folder.get(),q.get()))
            for n,(title,raw,origin,item) in enumerate(data):
                table.insert('','end',iid=str(n),values=(title,origin if origin in ('Intern','ChurchTools') else 'Liederordner'))
            update_catalog_indicator();selected()
        def background(work,done,on_error=None,*,catalog_request=False):
            nonlocal busy,poll_job,catalog_loading
            if busy or requests.closed:return
            busy=True;info.set('ChurchTools wird abgefragt …')
            if catalog_request:
                catalog_loading=True;update_catalog_indicator()
            out=queue.Queue()
            def worker():
                try:out.put((True,work()))
                except Exception as exc:out.put((False,exc))
            def poll():
                nonlocal busy,poll_job,catalog_loading
                poll_job=None
                if requests.closed:return
                try:ok,value=out.get_nowait()
                except queue.Empty:poll_job=w.after(80,poll);return
                busy=False
                try:
                    if ok:self.guarded(lambda:done(value))
                    else:
                        if catalog_request:
                            catalog_loading=False;update_catalog_indicator()
                        from urllib.error import HTTPError,URLError
                        if isinstance(value,HTTPError):message=f'HTTP {value.code} – '+('Keine Leseberechtigung.' if value.code in (401,403) else 'ChurchTools-Anfrage fehlgeschlagen.')
                        elif isinstance(value,(URLError,TimeoutError)):message='Netzwerkverbindung fehlgeschlagen.'
                        elif isinstance(value,ValueError):message=str(value) if str(value).startswith(('Keine SNG-Datei abrufbar','Kein Liedtext','Externer Download','Server lieferte','Datei überschreitet','Datei ist leer','Download abgebrochen','Downloadziel','Download unvollständig','Dateigröße überschreitet')) else 'Lieddatei konnte nicht verarbeitet werden.'
                        else:message='Liedimport fehlgeschlagen ('+type(value).__name__+').'
                        if on_error is not None:on_error(message)
                        else:
                            info.set('ChurchTools: '+message)
                            mb.showwarning('ChurchTools-Liedimport',message,parent=w)
                finally:
                    if catalog_request:
                        catalog_loading=False
                        if not requests.closed:update_catalog_indicator()
                    resume_preview()
            threading.Thread(target=worker,daemon=True).start();poll_job=w.after(80,poll)
        def sync(force=False):
            nonlocal client,catalog_identity,catalog_loaded
            if busy:return
            if source.get()=='ChurchTools':
                address=getattr(self,'churchtools_url','');secret=getattr(self,'churchtools_token','')
                if not address or not secret:address,secret=load_connection(HOME,self.cfg.get('churchtools_url',''))
                if not address or not secret:
                    self._ct_song_catalog=None
                    catalog.clear();catalog_loaded=False;catalog_identity=None;client=None
                    cache.clear();file_options.clear();preview_errors.clear();preview_labels.clear()
                    refresh();info.set('Bitte zuerst unter Einstellungen → ChurchTools verbinden.');return
                # Session-only cache, scoped to the specific connection and
                # credentials. Never write the song list or token to settings.
                import hashlib
                identity=(address.rstrip('/'),hashlib.sha256(secret.encode('utf-8')).digest())
                if catalog_identity!=identity:
                    catalog_identity=identity;client=ChurchTools(address,secret)
                    cache.clear();file_options.clear();preview_errors.clear();preview_labels.clear()
                    saved=getattr(self,'_ct_song_catalog',None)
                    catalog_loaded=isinstance(saved,tuple) and len(saved)==2 and saved[0]==identity
                    catalog[:]=saved[1] if catalog_loaded else []
                    if not catalog_loaded:self._ct_song_catalog=None
                    refresh()
                if catalog_loaded and not force:
                    info.set(f'{len(catalog)} ChurchTools-Lieder geladen · bei Bedarf aktualisieren.')
                    return
                def loaded(items):
                    nonlocal catalog_loaded
                    catalog[:]=items;catalog_loaded=True
                    self._ct_song_catalog=(identity,list(catalog))
                    cache.clear();file_options.clear();preview_errors.clear();preview_labels.clear();refresh()
                    if source.get()=='ChurchTools':info.set(f'{len(items)} ChurchTools-Lieder geladen.')
                background(client.songs,loaded,catalog_request=True)
            else:
                info.set(self.refresh_song_folder());refresh()
        def switch(e=None):
            if source.get()=='ChurchTools':
                folderbar.pack_forget();refresh();sync()
            else:
                folderbar.pack(fill='x',pady=(0,8),before=filters);info.set('Lokale Lieder · offline verfügbar');refresh()
        def choose_folder():
            p=fd.askdirectory(parent=w,title='Liederordner auswählen',initialdir=folder.get() or str(Path.home()))
            if not p:return
            p=str(Path(p).resolve());count,errors=scan_folder(self.db,p)
            self.cfg['song_folder']=p;self.prefs();folder.set(p)
            info.set(f'{count} Ordnerlieder eingelesen'+(f' · {len(errors)} Dateien nicht lesbar' if errors else ''));refresh()
        def unlink():
            self.cfg['song_folder']='';self.prefs();folder.set('');info.set('Ordnerverknüpfung gelöst. Originaldateien bleiben unverändert.');refresh()
        def imp():
            for p in fd.askopenfilenames(parent=w,filetypes=[('SongBeamer','*.sng')]):
                s=song(Path(p).read_bytes());s['metadata'].setdefault('Title',Path(p).stem);self.store(s)
            refresh()
        def get_song(done,force=False,automatic=False):
            nonlocal arrangement_picker
            cancel_preview_timer()
            row=current()
            if not row:return
            title,raw,origin,item=row
            if not item:
                requests.select(None)
                if raw:done(title,normalize_song_sections(json.loads(raw)))
                return
            key=str(item['id']);requests.select(key)
            if key in cache and not force and requests.active is None:done(title,cache[key]);return
            if not client:
                info.set('Bitte zuerst die ChurchTools-Verbindung aktualisieren.');return
            if busy or requests.active is not None:
                if not automatic:requests.defer(key,done,force)
                return
            request=requests.begin(key);connection=client
            preview_errors.pop(key,None)
            if key not in cache:show_text('Liedtext wird aus ChurchTools geladen …')
            def still_selected():
                return not request.is_set() and not requests.closed and current_key()==key and client is connection
            def failed(message):
                visible=still_selected()
                requests.finish(request)
                if visible:
                    preview_errors[key]=message;info.set('ChurchTools: '+message);selected()
                    if not automatic and message!='Download abgebrochen.':mb.showwarning('ChurchTools-Liedimport',message,parent=w)
            def got_files(files):
                if not still_selected():requests.finish(request);return
                file_options[key]=files
                if not files:
                    failed('Keine SongBeamer-Datei (.sng) für dieses Lied gefunden.');return
                def download(index):
                    if not still_selected():
                        requests.finish(request);resume_preview();return
                    entry=files[index]
                    def loaded(parsed):
                        visible=still_selected()
                        requests.finish(request)
                        if visible:
                            cache[key]=parsed;preview_labels[key]=entry[0];preview_errors.pop(key,None)
                            selected();info.set('Liedtext geladen · '+entry[0]+(' · Weitere Arrangements über „Liedtext neu laden“' if len(files)>1 else ''))
                            done(title,parsed)
                    background(lambda:read_song_preview(connection,item,entry,title,request),loaded,failed)
                # Browsing uses the CT default (or first file) without a modal.
                # Explicit reload allows a different arrangement to be chosen.
                if len(files)==1 or not force:download(preferred_file(connection,item,files));return
                picker=self.dialog_window('Arrangement auswählen','Gewünschte SongBeamer-Datei auswählen.',(640,420),parent=w)
                arrangement_picker=picker;accepted=[False]
                def closed(e):
                    nonlocal arrangement_picker
                    if e.widget is picker:
                        arrangement_picker=None
                        if not accepted[0]:
                            visible=still_selected();requests.finish(request)
                            if visible and key not in cache:
                                preview_errors[key]='Arrangementauswahl abgebrochen.';selected()
                            resume_preview()
                picker.bind('<Destroy>',closed,add='+')
                picker.grab_set()
                frame=ttk.Frame(picker,padding=14);frame.pack(fill='both',expand=True)
                choices=tk.Listbox(frame,exportselection=False);choices.pack(fill='both',expand=True)
                for label,_ in files:choices.insert('end',label)
                def take(e=None):
                    sel=choices.curselection()
                    if sel:accepted[0]=True;picker.destroy();download(sel[0])
                ttk.Button(frame,text='Abbrechen',command=picker.destroy).pack(side='right',pady=8)
                ttk.Button(frame,text='Übernehmen',command=take,style='Accent.TButton').pack(side='right',pady=8)
                choices.bind('<Double-Button-1>',take);choices.selection_set(preferred_file(connection,item,files))
            if key in file_options and file_options[key] and not force:got_files(file_options[key])
            else:background(lambda:connection.song_files(item),got_files,failed)
        def add():
            chosen=current()
            if chosen is None:return
            # Capture the exact chosen source; a later selection or folder
            # change must not change the file identity of this assignment.
            chosen_origin=chosen[2];chosen_folder=folder.get()
            def done(title,parsed):
                def commit():
                    if assigning:self.replace_assigned_song(assign_row,title,parsed,chosen_origin,chosen_folder)
                    else:self.append({'title':title,'kind':'song','song':parsed})
                    w.destroy()
                self.guarded(commit)
            get_song(done)
        def edit():
            def opened(title,parsed):
                key=current_key()
                def updated(result):
                    if key is not None:cache[key]=result;file_options.pop(key,None)
                    refresh()
                self.edit_existing(library_song=parsed,on_saved=refresh,on_result=updated)
            get_song(opened)
        def context(e):
            if getattr(e,'type',None)!=tk.EventType.KeyPress:
                item=table.identify_row(e.y)
                if item:table.selection_set(item)
            row=current()
            if not row:return 'break'
            return self.modern_menu(e,table,[('Bearbeiten','Lied bearbeiten …',edit),('Zuordnen' if assigning else 'Hinzufügen',action,add)],title=row[0])
        bind_context(table,context)
        buttons=ttk.Frame(f);buttons.pack(fill='x',pady=(12,0))
        ttk.Button(buttons,text='SNG importieren',command=lambda:self.guarded(imp)).pack(side='left')
        ttk.Button(buttons,text='Liedtext neu laden',command=lambda:get_song(lambda title,parsed:selected(),force=True)).pack(side='left',padx=6)
        ttk.Button(buttons,text='Abbrechen' if assigning else 'Schließen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text=action,style='Accent.TButton',command=add).pack(side='right')
        ttk.Button(buttons,text='Lied bearbeiten',command=edit).pack(side='right',padx=8)
        table.bind('<<TreeviewSelect>>',selected);table.bind('<Double-Button-1>',lambda e:add())
        q.trace_add('write',refresh)
        switch();search.focus_set()

    def modules(self):
        w=self.dialog_window('Bibelmodule','Übersetzungen importieren, offline verwenden und als XML exportieren.',(700,550))
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        ttk.Label(f,text='STANDARDÜBERSETZUNG',style='DialogSection.TLabel').pack(anchor='w')
        choice=tk.StringVar(master=w,value=default_version(self.db,self.version.get()))
        c=ttk.Combobox(f,textvariable=choice,values=installed_versions(self.db),state='readonly');c.pack(fill='x',pady=(6,12))
        info=tk.StringVar(master=w)
        ttk.Label(f,textvariable=info,style='DialogMuted.TLabel',wraplength=610,justify='left').pack(anchor='w',pady=(0,12))
        def details(e=None):
            name=choice.get()
            export_button.configure(state='normal' if name else 'disabled')
            if not name:info.set('Noch keine Übersetzung installiert.');return
            books,chapters,verses=self.db.execute('SELECT COUNT(DISTINCT book),COUNT(DISTINCT book || ":" || chapter),COUNT(*) FROM verses WHERE version=?',(name,)).fetchone()
            text=f'{books} Bücher · {chapters} Kapitel · {verses} Verse\nLokal gespeichert · offline verfügbar'
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_modules'").fetchone():
                meta=self.db.execute('SELECT copyright FROM bible_modules WHERE version=?',(name,)).fetchone()
                if meta and meta[0]:text+='\n'+meta[0]
            info.set(text)
        def export():
            name=choice.get()
            if name not in installed_versions(self.db):return
            filename=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',name).strip(' .') or 'Bibel'
            destination=fd.asksaveasfilename(parent=w,title='Bibelübersetzung als XML speichern',
                initialfile=filename+'.xml',defaultextension='.xml',filetypes=[('Zefania Bibel-XML','*.xml')])
            if not destination:return
            try:count=export_translation(self.db,name,destination)
            except Exception as exc:
                mb.showerror('XML-Export fehlgeschlagen',str(exc),parent=w);return
            self.status.set(f'Bibelübersetzung exportiert: {name} · {count} Verse')
            mb.showinfo('XML-Export abgeschlossen',f'{name}\n{count} Verse exportiert.\n\nDatei: {destination}',parent=w)
        export_button=ttk.Button(f,text='Ausgewählte Übersetzung als XML exportieren …',command=export)
        export_button.pack(anchor='w',pady=(0,8))
        c.bind('<<ComboboxSelected>>',details);details()
        def rename():
            old=choice.get()
            if not old:return
            new=self.dialog_input('Übersetzung umbenennen','Neuer Anzeigename der Bibelübersetzung',initial=old,parent=w)
            if not new or new.strip()==old:return
            new=rename_translation(self.db,old,new)
            if self.version.get()==old:self.version.set(new)
            normalize_plan_versions(self.db,self.rows)
            if self.undo_rows is not None:normalize_plan_versions(self.db,self.undo_rows)
            c.configure(values=installed_versions(self.db));choice.set(new);details()
            self.prefs();self.bible_editor_row=None;self.refresh(self.idx())
            self.status.set('Bibelübersetzung umbenannt: '+new)
        ttk.Button(f,text='Ausgewählte Übersetzung umbenennen …',command=lambda:self.guarded(rename)).pack(anchor='w',pady=(0,8))
        def remove():
            name=choice.get()
            if name not in installed_versions(self.db):return
            def uses_module(rows):
                for row in rows:
                    if row.get('kind')=='bible_reference':
                        for part in row.get('reference','').split(';'):
                            initial=bible_initial(part,self.version.get())
                            if initial and resolve_version(self.db,initial[4])==name:return True
                    if row.get('kind')=='combination' and uses_module([row[k] for k in ('visual','content') if isinstance(row.get(k),dict)]):return True
                return False
            if uses_module(self.rows) or uses_module(self.undo_rows or []):
                mb.showwarning('Übersetzung wird verwendet','Diese Übersetzung wird im aktuellen Ablauf oder dessen Rückgängig-Stand verwendet. Bitte zuerst die betroffenen Bibelstellen ändern oder einen anderen Ablauf öffnen.',parent=w)
                return
            if not mb.askyesno('Bibelübersetzung löschen',f'Möchtest du die Bibelübersetzung „{name}“ wirklich löschen?\\n\\nDie lokal gespeicherten Verse werden entfernt. Gespeicherte Abläufe mit dieser Übersetzung benötigen einen erneuten Import.',parent=w,default='no'):return
            delete_translation(self.db,name)
            self.version.set(default_version(self.db,self.version.get()))
            c.configure(values=installed_versions(self.db));choice.set(self.version.get());details()
            self.prefs();self.bible_editor_row=None;self.refresh(self.idx())
            self.status.set('Bibelübersetzung gelöscht: '+name)
        ttk.Button(f,text='Ausgewählte Übersetzung löschen …',command=lambda:self.guarded(remove)).pack(anchor='w',pady=(0,8))
        ttk.Separator(f).pack(fill='x',pady=8)
        ttk.Label(f,text='XML-IMPORT',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Label(f,text='Zefania-XML und XML mit book/chapter/verse werden unterstützt. Importiere und exportiere nur Übersetzungen, für die du die erforderlichen Nutzungsrechte hast.',style='DialogMuted.TLabel',wraplength=610).pack(anchor='w',pady=(6,12))
        def apply():
            self.version.set(choice.get());self.prefs();self.select()
        def imp():
            p=fd.askopenfilename(parent=w,filetypes=[('Bibel-XML','*.xml')])
            if not p:return
            metadata,rows=read_bible_xml(p)
            v=self.dialog_input('Übersetzung benennen','Name der Übersetzung',initial=metadata['name'],parent=w)
            if not v:return
            if v in installed_versions(self.db) and not mb.askyesno('Übersetzung ersetzen?','Die bereits installierte Übersetzung mit diesem Namen ersetzen?',parent=w):return
            count=save_translation(self.db,v,metadata,rows)
            c.configure(values=installed_versions(self.db));choice.set(v);apply();details()
            mb.showinfo('Import abgeschlossen',f'{v}\n{count} Verse dauerhaft gespeichert.\nDie Übersetzung ist auch nach einem Neustart verfügbar.',parent=w)
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x',pady=(10,0))
        ttk.Button(buttons,text='XML importieren',command=lambda:self.guarded(imp)).pack(side='left')
        ttk.Button(buttons,text='Schließen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Übernehmen',style='Accent.TButton',command=lambda:self.guarded(lambda:(apply(),w.destroy()))).pack(side='right')

    def request_close(self,event=None):
        self.close()
        return 'break'
    def close(self):
        # Do not stop a running presentation until the operator confirms.
        if self.close_pending:return False
        self.close_pending=True
        accepted=False
        try:
            if not mb.askokcancel('Worship Studio beenden?',
                    'Möchtest du Worship Studio wirklich beenden?\n\nAlle geöffneten Ausgabefenster werden geschlossen. Der aktuelle Ablauf und die Einstellungen werden automatisch gespeichert.',
                    icon=mb.WARNING,default=mb.CANCEL,parent=self.r):
                return False
            editor=getattr(self,'inline_note_editor',None)
            if editor is not None and not editor.confirm_switch(None):return False
            try:
                self.autosave()
                for n,(window,_) in self.windows.items():self.remember_manual_output_geometry(n,window)
                self.prefs()
            except Exception as e:
                mb.showerror('Speichern fehlgeschlagen','Worship Studio bleibt geöffnet.\n\n'+str(e),parent=self.r)
                return False
            if self.native_session is not None:
                self.shutdown_native(self.finish_close)
            else:
                self.finish_close()
            accepted=True
            return True
        finally:
            if not accepted:
                self.close_pending=False
                if self.display_watch_job is None:self.display_watch_job=self.r.after(500,self.watch_displays)
                if self.countdown_preview_job is None:self.countdown_preview_job=self.r.after(200,self.refresh_countdown_preview)

    def finish_close(self, power_point_error=None):
        """The plan is saved; cleanup failures must not veto an approved exit."""
        errors=[]
        if power_point_error:
            errors.append('PowerPoint konnte nicht sicher beendet werden. Bitte eine eventuell noch laufende Bildschirmpräsentation direkt in PowerPoint beenden.\n'+power_point_error)
        def cleanup(action):
            try:action()
            except Exception as exc:errors.append(str(exc))
        if hasattr(self,'global_presenter'):cleanup(self.global_presenter.stop)
        if vars(self).get('_preview_images') is not None:cleanup(self._preview_images.close)
        for action in (self.stop_media,self.stop_camera,self.stop_speech_bible,self.stop_timer):
            cleanup(action)
        for name in ('display_watch_job','countdown_preview_job','reopen_job','_live_preview_job'):
            job=vars(self).get(name)
            if job is not None:
                cleanup(lambda:self.r.after_cancel(job));setattr(self,name,None)
        for job in self.startup_jobs:cleanup(lambda:self.r.after_cancel(job))
        self.startup_jobs.clear()
        cleanup(self.db.close)
        try:
            if errors:
                mb.showwarning('Worship Studio wird beendet','Der Ablauf und die Einstellungen wurden gespeichert. Worship Studio wird jetzt geschlossen.\n\n'+'\n\n'.join(errors),parent=self.r)
        finally:
            self.r.destroy()
if __name__=='__main__':
    if sys.platform=='win32':
        # Associate the running window and installed shortcuts with Worship Studio.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('WorshipStudio.Prototype')
        except (AttributeError,OSError):pass
    from license_gate import authorize
    root=tk.Tk();root.withdraw()
    if authorize(root):
        root.deiconify()
        try:App(root)
        except SettingsError as exc:
            mb.showerror('Einstellungen konnten nicht geladen werden',str(exc),parent=root);root.destroy()
        else:root.mainloop()
    else:
        root.destroy()
