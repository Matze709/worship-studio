"""Independent audio transport and persistent song/playback association."""
import copy
from pathlib import Path
from media_library import AUDIO_TYPES, catalog, import_medium, media_row, playback_options, validate_av


def is_audio(row):
    return isinstance(row,dict) and row.get('kind')=='media' and row.get('media_type')=='audio'


def playback_track(row):
    track=row.get('playback') if row.get('kind')=='song' else None
    return track if is_audio(track) else None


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


class AudioPlaybackTools:
    def playback_dialog(self,song):
        import tkinter as tk
        from tkinter import ttk,filedialog as fd
        sources=[(f'{i+1:02d} · {r.get("title","Audio")}',r,r)
                 for i,r in enumerate(self.rows) if is_audio(r)]
        for path in catalog(self.data_home,'Audio'):
            track=media_row(path)
            sources.append(('Bibliothek · '+track['title'],track,None))
        w=self.dialog_window('Playback zuordnen','Audio aus dem Ablauf, der Medienbibliothek oder einer Datei auswählen.',(680,460))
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
            imported=import_medium(path,self.data_home,None,None)
            attach(media_row(imported))
        buttons=ttk.Frame(box);buttons.pack(fill='x',pady=(10,0))
        ttk.Button(buttons,text='Datei auswählen …',command=lambda:self.guarded(file)).pack(side='left')
        ttk.Button(buttons,text='Zuordnen',style='Accent.TButton',command=lambda:self.guarded(choose)).pack(side='right')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=6)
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
        volume,loop=playback_options(track)
        self.audio_volume.set(volume);self.audio_loop.set(loop)
        self.audio_title.set('Playback · '+str(track.get('title','Audio')) if owner.get('kind')=='song' else str(track.get('title','Audio')))
        self.audio_elapsed.set('00:00');self.audio_meter['value']=0;self.audio_device.set('System-Tonausgabe')
        self.audio_controls.pack(fill='x',pady=(0,8),before=self.parts)
        self.audio_state('Bereit')

    def audio_state(self,message):
        session=getattr(self,'audio_session',None)
        self.audio_status.set(message)
        self.audio_start_button.set_enabled(session is None)
        self.audio_pause_button.set_enabled(session is not None)
        self.audio_pause_button.set_text('Weiter' if session is not None and session.paused else 'Pause')
        self.audio_stop_button.set_enabled(session is not None)
        if session is None or session.paused:self.audio_meter['value']=0

    def start_audio(self):
        track=getattr(self,'audio_track',None)
        if not track or getattr(self,'audio_session',None) is not None:return
        from audio_output import AudioPlayback
        if getattr(self,'media_playback',None) is not None:self.stop_media(keep_audio=True)
        session=None
        def finished(error):
            if self.audio_session is not session:return
            self.audio_session=None
            self.audio_state('Fehler: '+str(error) if error else 'Beendet')
            self.status.set('Audiofehler: '+str(error) if error else 'Audiowiedergabe beendet')
            if not error and getattr(self,'audio_selected',self.audio_owner) is not self.audio_owner:
                self.sync_audio_selection(self.audio_selected)
        try:
            session=AudioPlayback(self.r,track,finished,progress=self.audio_progress,volume=self.audio_volume.get(),loop=self.audio_loop.get())
            self.audio_session=session
            session.start()
            self.audio_state('Audiogerät wird geöffnet …')
        except Exception as exc:
            self.audio_session=None
            if session is not None:
                try:session.close()
                except Exception:pass
            self.audio_state('Fehler: '+str(exc));self.status.set('Audiofehler: '+str(exc))

    def audio_progress(self,session):
        if self.audio_session is not session:return
        seconds=int(session.position)
        self.audio_elapsed.set(f'{seconds//60:02d}:{seconds%60:02d}')
        if session.device:self.audio_device.set('Ausgabe: '+session.device)
        self.audio_meter['value']=0 if session.paused else min(100,round(session.peak*100))
        if session.started and not session.paused:self.audio_status.set('Wird abgespielt')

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
            self.audio_state('Gestoppt');self.audio_elapsed.set('00:00')
        if follow_selection and getattr(self,'audio_selected',self.audio_owner) is not self.audio_owner:
            self.sync_audio_selection(self.audio_selected)

    def clear_audio(self):
        self.stop_audio(follow_selection=False)
        self.audio_owner=None;self.audio_track=None
        if hasattr(self,'audio_controls'):self.audio_controls.pack_forget()

    def set_audio_volume(self,value):
        session=getattr(self,'audio_session',None)
        if session is not None:
            try:session.set_volume(float(value))
            except Exception as exc:self.status.set('Audiofehler: '+str(exc))

    def set_audio_loop(self):
        session=getattr(self,'audio_session',None)
        if session is not None:session.loop=self.audio_loop.get()

    def go_audio(self,row):
        # Sound is not an output window. Never blank or open a projector.
        if getattr(self,'audio_owner',None) is not row:
            self.stop_media();self.arm_audio(row,row)
        self.start_audio()
