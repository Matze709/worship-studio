"""Independent audio transport and persistent song/playback association."""
from temporary_storage import working_home
import copy
from pathlib import Path
from media_library import AUDIO_TYPES, catalog, import_medium, media_row, playback_options, validate_av


def is_audio(row):
    return isinstance(row,dict) and row.get('kind')=='media' and row.get('media_type')=='audio'


def playback_track(row):
    track=row.get('playback') if row.get('kind')=='song' else None
    return track if is_audio(track) else None


def playback_file_identity(row):
    """Match the actual referenced file, never merely its displayed title."""
    try:
        path=Path(row.get('path','')).resolve(strict=True)
        if not path.is_file():return None
        info=path.stat()
        # Detect hard links too, but avoid machines reporting zero inode IDs.
        return ('file',info.st_dev,info.st_ino) if info.st_ino else ('path',path)
    except (OSError,ValueError,TypeError,RuntimeError):return None


def playback_sources(rows,home):
    """Keep distinct plan positions; hide their duplicate library choices."""
    sources=[]
    seen=set()
    for i,row in enumerate(rows):
        if not is_audio(row):continue
        sources.append((f'{i+1:02d} · {row.get("title","Audio")}',row,row))
        identity=playback_file_identity(row)
        if identity is not None:seen.add(identity)
    for path in catalog(home,'Audio'):
        track=media_row(path)
        identity=playback_file_identity(track)
        if identity is not None and identity in seen:continue
        sources.append(('Bibliothek · '+track['title'],track,None))
        if identity is not None:seen.add(identity)
    return sources


def associate_playback(rows,song,track,source=None):
    """Move a plan audio entry into a song, or attach a library track.
    Release a replaced track as a separate position; preserve all metadata.
    """
    if not any(r is song for r in rows) or song.get('kind')!='song' or not song.get('song'):
        raise ValueError('Das Lied ist nicht mehr verfügbar.')
    if not is_audio(track):raise ValueError('Bitte eine Audiodatei auswählen.')
    validate_av(track)
    if source is not None:
        if source is not track or not any(r is source for r in rows):
            raise ValueError('Die Audio-Ablaufposition ist nicht mehr verfügbar.')
        rows.pop(next(i for i,r in enumerate(rows) if r is source))
    i=next(i for i,r in enumerate(rows) if r is song)
    previous=playback_track(song)
    song['playback']=copy.deepcopy(track)
    if previous is not None:rows.insert(i+1,previous)
    return i


def detach_playback(rows,song):
    i=next((i for i,r in enumerate(rows) if r is song),None)
    track=playback_track(song)
    if i is None or track is None:raise ValueError('Kein Playback zugeordnet.')
    song.pop('playback')
    rows.insert(i+1,track)
    return i


def format_audio_time(seconds):
    if seconds is None:return '–:––'
    seconds=max(0,int(seconds))
    return f'{seconds//3600}:{seconds//60%60:02d}:{seconds%60:02d}' if seconds>=3600 else f'{seconds//60:02d}:{seconds%60:02d}'

def meter_segments(peak,count=14):
    """Logarithmic peak meter, from -48 dBFS to 0; green/amber/red."""
    import math
    peak=max(0.,min(1.,float(peak)))
    level=max(0.,1+20*math.log10(peak)/48) if peak else 0.
    active=round(level*count)
    return tuple(('#E05252' if (i+1)/count>.93 else '#E4AA38' if (i+1)/count>.76 else '#38AB79') if i<active else None for i in range(count))


class AudioPlaybackTools:
    def playback_dialog(self,song):
        import tkinter as tk
        from tkinter import ttk,filedialog as fd
        sources=playback_sources(self.rows,working_home(self))
        w=self.dialog_window('Playback zuordnen','Audio aus dem Ablauf, der Medienbibliothek oder einer Datei auswählen. Ablaufpositionen werden beim Zuordnen mit dem Lied kombiniert.',(680,460))
        box=ttk.Frame(w,padding=16);box.pack(fill='both',expand=True)
        existing=playback_track(song)
        if existing:ttk.Label(box,text='Aktuell: '+existing.get('title','Playback')).pack(anchor='w',pady=(0,8))
        body=ttk.Frame(box);body.pack(fill='both',expand=True)
        listing=tk.Listbox(body,exportselection=False)
        scroll=ttk.Scrollbar(body,orient='vertical',command=listing.yview)
        listing.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y')
        listing.pack(side='left',fill='both',expand=True)
        for label,_,_ in sources:listing.insert('end',label)

        def attach(track,source=None):
            # Validate before making the undo snapshot.
            validate_av(track)
            self.record_undo('Playback zugeordnet: '+song.get('title',''))
            idx=associate_playback(self.rows,song,track,source)
            self.refresh(idx);w.destroy()
        def choose():
            sel=listing.curselection()
            if not sel:raise ValueError('Bitte ein Playback auswählen.')
            _,track,source=sources[sel[0]]
            attach(track,source)
        def file():
            path=fd.askopenfilename(parent=w,title='Playback auswählen',filetypes=[('Audio',' '.join('*'+s for s in sorted(AUDIO_TYPES)))])
            if not path:return
            if Path(path).suffix.lower() not in AUDIO_TYPES:raise ValueError('Bitte eine unterstützte Audiodatei auswählen.')
            imported=import_medium(path,working_home(self),None,None)
            attach(media_row(imported))
        buttons=ttk.Frame(box);buttons.pack(fill='x',pady=(10,0))
        ttk.Button(buttons,text='Datei auswählen …',command=lambda:self.guarded(file)).pack(side='left')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Zuordnen',style='Accent.TButton',command=lambda:self.guarded(choose)).pack(side='right')
        listing.bind('<Double-Button-1>',lambda e:self.guarded(choose))

    def remove_playback(self,song):
        self.record_undo('Playback getrennt: '+song.get('title',''))
        self.refresh(detach_playback(self.rows,song))

    def combine_audio_dialog(self,track):
        import tkinter as tk
        from tkinter import ttk
        choices=[(i,r) for i,r in enumerate(self.rows) if r.get('kind')=='song' and r.get('song')]
        if not choices:raise ValueError('Bitte zuerst ein Lied zum Ablauf hinzufügen.')
        w=self.dialog_window('Audio mit Lied kombinieren','Wähle das Lied für dieses Playback.',(620,400))
        box=ttk.Frame(w,padding=16);box.pack(fill='both',expand=True)
        body=ttk.Frame(box);body.pack(fill='both',expand=True)
        listing=tk.Listbox(body,exportselection=False)
        scroll=ttk.Scrollbar(body,orient='vertical',command=listing.yview)
        listing.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y')
        listing.pack(side='left',fill='both',expand=True)
        for i,row in choices:listing.insert('end',f'{i+1:02d} · {row.get("title","Lied")}')
        def save():
            sel=listing.curselection()
            if not sel:raise ValueError('Bitte ein Lied auswählen.')
            song=choices[sel[0]][1]
            validate_av(track)
            self.record_undo('Playback zugeordnet: '+song.get('title',''))
            self.refresh(associate_playback(self.rows,song,track,track));w.destroy()
        ttk.Button(box,text='Kombinieren',style='Accent.TButton',command=lambda:self.guarded(save)).pack(anchor='e',pady=8)
        listing.bind('<Double-Button-1>',lambda e:self.guarded(save))

    def sync_audio_selection(self,row):
        # Preparing a different item must not cut off a running playback.
        self.audio_selected=row
        if getattr(self,'audio_session',None) is not None:return
        track=(row if is_audio(row) else playback_track(row)) if row else None
        if track is None:
            self.clear_audio()
        elif getattr(self,'audio_owner',None) is not row or self.audio_track!=track:
            self.arm_audio(row,track)

    def arm_audio(self,owner,track):
        self.clear_audio()
        self.audio_owner=owner;self.audio_track=copy.deepcopy(track)
        from audio_output import audio_duration
        _,loop=playback_options(track)
        self.audio_loop.set(loop)
        self.audio_duration_seconds=audio_duration(track)
        self.audio_position=0.;self.audio_seek_dragging=False
        self.audio_seekbar.set_range(self.audio_duration_seconds)
        self.update_audio_time(0.)
        self.audio_title.set('Playback · '+str(track.get('title','Audio')) if owner.get('kind')=='song' else str(track.get('title','Audio')))
        self.audio_meter.set_level(0);self.audio_device.set('System-Tonausgabe')
        self.audio_controls.pack(fill='x',pady=(0,8),before=self.parts)
        self.audio_state('Bereit')

    def audio_state(self,message):
        session=getattr(self,'audio_session',None)
        self.audio_status.set(message)
        paused=session is not None and session.paused
        playing=session is not None and not paused
        self.audio_toggle_button.icon='pause' if playing else 'play'
        self.audio_toggle_button.set_text('Pause' if playing else 'Weiter' if paused else 'Start')
        self.audio_toggle_button.set_enabled(True)
        self.audio_stop_button.set_enabled(session is not None)
        if session is None or session.paused:self.audio_meter.set_level(0)

    def toggle_audio(self):
        if getattr(self,'audio_session',None) is None:self.start_audio()
        else:self.pause_audio()

    def toggle_audio_loop(self):
        self.audio_loop.set(not self.audio_loop.get())
        self.set_audio_loop()

    def start_audio(self):
        track=getattr(self,'audio_track',None)
        if not track or getattr(self,'audio_session',None) is not None:return
        from audio_output import AudioPlayback
        if getattr(self,'media_playback',None) is not None:self.stop_media(keep_audio=True)
        session=None
        def finished(error):
            if self.audio_session is not session:return
            self.audio_session=None
            if not error:
                if session.position>0:self.audio_duration_seconds=session.position
                self.audio_seekbar.set_range(self.audio_duration_seconds)
                self.audio_seek_dragging=False
                self.update_audio_time(self.audio_duration_seconds or session.position)
                self.audio_position=0.  # Start again from the beginning.
            self.audio_state('Fehler: '+str(error) if error else 'Beendet')
            self.status.set('Audiofehler: '+str(error) if error else 'Audiowiedergabe beendet')
            if not error and getattr(self,'audio_selected',self.audio_owner) is not self.audio_owner:
                self.sync_audio_selection(self.audio_selected)
        try:
            session=AudioPlayback(self.r,track,finished,progress=self.audio_progress,volume=1.,loop=self.audio_loop.get(),duration=self.audio_duration_seconds,start_position=self.audio_position)
            self.audio_session=session
            session.start()
            self.audio_state('Audiogerät wird geöffnet …')
            from media_library import queue_recent_media
            queue_recent_media(self,track)
        except Exception as exc:
            self.audio_session=None
            if session is not None:
                try:session.close()
                except Exception:pass
            self.audio_state('Fehler: '+str(exc));self.status.set('Audiofehler: '+str(exc))

    def audio_progress(self,session):
        if self.audio_session is not session:return
        if session.duration is not None and session.duration!=self.audio_duration_seconds:
            self.audio_duration_seconds=session.duration
            self.audio_seekbar.set_range(session.duration)
        if not self.audio_seek_dragging:
            self.audio_position=session.position
            self.update_audio_time(session.position)
        if session.device:self.audio_device.set('Ausgabe: '+session.device)
        self.audio_meter.set_level(0 if session.paused else session.peak)
        if getattr(session,'seeking',False):self.audio_status.set('Spulen …')
        elif session.paused:self.audio_status.set('Pausiert')
        elif session.started:self.audio_status.set('Wird abgespielt')

    def pause_audio(self):
        session=getattr(self,'audio_session',None)
        if session is not None:
            try:
                paused=session.pause()
                self.audio_state('Pausiert' if paused else 'Wird abgespielt')
                self.status.set('Audiowiedergabe pausiert' if paused else 'Audiowiedergabe fortgesetzt')
            except Exception as exc:
                self.stop_audio();self.audio_state('Fehler: '+str(exc));self.status.set('Audiofehler: '+str(exc))

    def stop_audio(self,follow_selection=True):
        session=getattr(self,'audio_session',None)
        self.audio_session=None
        try:
            if session is not None:
                session.close();self.status.set('Audiowiedergabe gestoppt')
        except Exception as exc:self.status.set('Audiofehler: '+str(exc))
        if getattr(self,'audio_owner',None) is not None:
            self.audio_state('Gestoppt');self.audio_position=0.;self.audio_seek_dragging=False;self.update_audio_time(0.)
        if follow_selection and getattr(self,'audio_selected',self.audio_owner) is not self.audio_owner:
            self.sync_audio_selection(self.audio_selected)

    def close_audio_controls(self):
        if getattr(self,'audio_session',None) is not None:
            from tkinter import messagebox
            if not messagebox.askyesno('Audioplayer schließen','Die Audiowiedergabe wird beendet. Audioplayer wirklich schließen?',parent=self.r):return
        self.clear_audio()

    def clear_audio(self):
        self.stop_audio(follow_selection=False)
        self.audio_owner=None;self.audio_track=None
        if hasattr(self,'audio_controls'):self.audio_controls.pack_forget()

    def update_audio_time(self,position):
        from audio_output import clamp_position
        duration=getattr(self,'audio_duration_seconds',None)
        position=clamp_position(position,duration)
        self.audio_seek_value.set(position)
        self.audio_elapsed.set(f'{format_audio_time(position)} / {format_audio_time(duration)}')
        self.audio_remaining.set('Rest '+format_audio_time(max(0,duration-position) if duration is not None else None))

    def seek_audio(self,seconds):
        from audio_output import clamp_position
        duration=getattr(self,'audio_duration_seconds',None)
        if duration is None:return
        target=clamp_position(seconds,duration)
        session=getattr(self,'audio_session',None)
        if session is not None and not session.seek(target):return
        self.audio_position=target
        self.update_audio_time(target)
        if session is not None:self.audio_status.set('Spulen …')

    def audio_seek_pointer(self,event,phase):
        # Absolute click/drag position, not Tk's default small step on click.
        duration=getattr(self,'audio_duration_seconds',None)
        if not duration:return 'break'
        if phase=='press':
            event.widget.focus_set();self.audio_seek_dragging=True
        if not self.audio_seek_dragging:return 'break'
        width=max(1,event.widget.winfo_width()-16)
        target=max(0.,min(1.,(event.x-8)/width))*duration
        self.update_audio_time(target)
        if phase=='release':
            self.audio_seek_dragging=False;self.seek_audio(target)
        return 'break'

    def audio_seek_relative(self,seconds):
        if getattr(self,'audio_duration_seconds',None):
            self.seek_audio(self.audio_seek_value.get()+seconds)
        return 'break'

    def set_audio_loop(self):
        session=getattr(self,'audio_session',None)
        if session is not None:session.loop=self.audio_loop.get()

    def go_audio(self,row):
        # Sound is not an output window. Never blank or open a projector.
        if getattr(self,'audio_owner',None) is not row:
            self.stop_media();self.arm_audio(row,row)
        self.start_audio()
