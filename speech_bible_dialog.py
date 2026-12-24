"""Non-modal Bible assistant. Recognition never changes the live output."""
import datetime as dt
import re
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox as mb
from bible_import import installed_versions
from bible_speech import ReferenceDetector,confirmed_reference
from song_follow import SongFollower,SongTranscriptDetector
from speech_runtime import (AudioDevice,SpeechSession,SpeechCancelled,audio_devices,
                            model_directory,model_ready,download_model,MODEL_REPO,MODEL_LIMIT,
                            audio_input_preference,audio_input_choice,audio_input_record)


def use_suggestion(app,reference,version,live=False):
    """Only invoked by the operator's buttons, never by recognition events."""
    ref=confirmed_reference(reference,version)
    if version not in installed_versions(app.db):raise ValueError('Bibelübersetzung nicht installiert.')
    app.resolve_bible(ref)
    row={'kind':'bible_reference','title':ref,'reference':ref}
    app.append(row)
    if live:
        # A note editor can veto a selection change. Never send a different
        # position on the assumption the newly inserted one was selected.
        index=app.idx()
        if index is None or app.rows[index] is not row or not app.slides or app.parts.curselection()!=(0,):
            return False
        app.go()
    return True


class SpeechBibleTools:
    def inline_bible_speech(self,parent,row):
        frame=ttk.Frame(parent);frame.pack(fill='x',pady=(0,6))
        ttk.Label(frame,text='BIBEL-SPRACHASSISTENT',style='DialogSection.TLabel').pack(anchor='w')
        bar=ttk.Frame(frame);bar.pack(fill='x')
        enabled=tk.BooleanVar(master=frame)
        status=tk.StringVar(master=frame)
        heard=tk.StringVar(master=frame)
        suggestion=tk.StringVar(master=frame)
        def controller():
            c=getattr(self,'speech_bible_controller',None)
            return c if c is not None and not c.closed and not c.lyrics else None
        def toggle():
            if not enabled.get():
                self.inline_speech_requested=False
                c=controller()
                if c:c.stop()
                return
            existing=getattr(self,'speech_bible_controller',None)
            if existing and (existing.lyrics or existing.closed) and (not existing.closed or existing.busy()):
                enabled.set(False);mb.showinfo('Bibel-Assistent','Bitte zuerst den anderen Sprachassistenten beenden.',parent=self.r);return
            c=controller()
            if c is None:
                c=SpeechBibleDialog(self);self.speech_bible_controller=c
            self.inline_speech_requested=True
            if model_ready(c.path):c.window.withdraw()
            else:c.window.deiconify()
        ttk.Checkbutton(bar,text='Sprachassistent aktivieren',variable=enabled,command=toggle).pack(side='left')
        ttk.Button(bar,text='Audio / Modell …',command=self.speech_bible_dialog).pack(side='right')
        ttk.Label(frame,textvariable=status,style='DialogMuted.TLabel').pack(anchor='w')
        transcript=tk.Text(frame,height=4,wrap='word',state='disabled',relief='flat',bg=self.ui_palette['raised'],fg=self.ui_palette['ink'])
        transcript.pack(fill='x')
        actions=ttk.Frame(frame);actions.pack(fill='x')
        ttk.Label(actions,textvariable=suggestion).pack(side='left')
        def apply():
            c=controller()
            if not c or not c.latest_reference:return
            try:
                initial=self.bible_editor_initial(row['reference'])
                version=initial[4] if initial else self.version.get()
                ref=confirmed_reference(c.latest_reference,version)
                self.resolve_bible(ref)
                self.replace_bible_passage(row,ref)
            except Exception as exc:mb.showerror('Bibel-Assistent',str(exc),parent=self.r)
        button=ttk.Button(actions,text='In Vorschau übernehmen',command=apply,state='disabled');button.pack(side='right')
        def poll():
            if not frame.winfo_exists():return
            c=controller()
            active=bool(c and c.session and not c.session.stop_event.is_set() and c.busy())
            enabled.set(active or bool(c and getattr(self,'inline_speech_requested',False)))
            status.set(c.status.get() if c else 'Spracherkennung aus')
            value='\n'.join(c.recent_sentences) if c else ''
            if heard.get()!=value:
                heard.set(value);transcript.configure(state='normal');transcript.delete('1.0','end');transcript.insert('1.0',value);transcript.see('end');transcript.configure(state='disabled')
            suggestion.set('Erkannt: '+c.latest_reference if c and c.latest_reference else 'Noch keine Bibelstelle erkannt')
            button.configure(state='normal' if c and c.latest_reference else 'disabled')
            frame.after(250,poll)
        poll()

    def speech_bible_dialog(self):
        existing=getattr(self,'speech_bible_controller',None)
        if existing is not None:
            if not existing.closed:
                existing.window.deiconify();existing.window.lift();existing.window.focus_set();return
            if existing.busy():
                mb.showinfo('Bibel-Assistent','Die vorherige Spracherkennung wird noch beendet. Bitte kurz warten.',parent=self.r);return
        self.speech_bible_controller=SpeechBibleDialog(self)

    def speech_song_dialog(self):
        existing=getattr(self,'speech_bible_controller',None)
        if existing is not None and not existing.closed and existing.lyrics:
            existing.window.deiconify();existing.window.lift();return
        if existing is not None and (not existing.closed or existing.busy()):
            mb.showinfo('KI-Liedassistent','Bitte zuerst den anderen Sprachassistenten schließen.',parent=self.r);return
        self.speech_bible_controller=SpeechBibleDialog(self,lyrics=True)

    def stop_speech_bible(self):
        existing=getattr(self,'speech_bible_controller',None)
        if existing is not None:existing.close()


class SpeechBibleDialog:
    def __init__(self,app,lyrics=False):
        self.lyrics=lyrics;self.last_context=None;self.pending=None;self.follower=SongFollower() if lyrics else None
        self.app=app;self.closed=False;self.session=None
        self.download_thread=None;self.download_stop=threading.Event()
        self.device_thread=None;self.events=queue.SimpleQueue()
        self.path=model_directory(app.data_home);self.devices=[];self.last_seen={}
        self.recent_sentences=[];self.latest_reference='';self.history={};self.counter=0;self.job=None;self.session_error=False
        self.window=app.dialog_window('KI-Liedassistent' if lyrics else 'Bibel-Assistent',
            'Experimentelle lokale Gesangserkennung. Nur das aktuelle Live-Lied wird gesteuert.' if lyrics else 'Erkennt gesprochene Bibelstellen auf Deutsch. Nur du entscheidest, was live angezeigt wird.',(800,810))
        w=self.window;w.minsize(660,660)
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.bind('<Escape>',lambda e:(self.close(),'break')[1])
        w.bind('<Destroy>',self.destroyed,add='+')
        f=ttk.Frame(w,padding=(16,10));f.pack(fill='both',expand=True)
        settings=ttk.Frame(f);settings.pack(fill='x')
        settings.columnconfigure(1,weight=1)
        self.status=tk.StringVar(master=w,value='Spracherkennung aus')
        self.model_status=tk.StringVar(master=w)
        self.source=tk.StringVar(master=w);self.channel=tk.StringVar(master=w,value='1')
        ttk.Label(settings,text='Audioquelle').grid(row=0,column=0,sticky='w',padx=(0,8),pady=3)
        self.device_box=ttk.Combobox(settings,textvariable=self.source,state='readonly')
        self.device_box.grid(row=0,column=1,sticky='ew',pady=3)
        self.refresh_button=ttk.Button(settings,text='Aktualisieren',command=self.scan_devices)
        self.refresh_button.grid(row=0,column=2,padx=(6,0))
        self.device_box.bind('<<ComboboxSelected>>',lambda e:(self.update_channels(),self.remember_audio_input()))
        ttk.Label(settings,text='Eingangskanal').grid(row=1,column=0,sticky='w',pady=3)
        self.channel_box=ttk.Combobox(settings,textvariable=self.channel,values=['1'],state='readonly',width=8)
        self.channel_box.grid(row=1,column=1,sticky='w')
        self.channel_box.bind('<<ComboboxSelected>>',lambda e:self.remember_audio_input())
        ttk.Label(settings,textvariable=self.model_status,style='DialogMuted.TLabel',wraplength=390).grid(row=2,column=0,columnspan=2,sticky='w',pady=(5,3))
        self.download_button=ttk.Button(settings,text='Modell herunterladen …',command=self.install_model)
        self.download_button.grid(row=2,column=2,sticky='e')
        self.download_cancel=ttk.Button(settings,text='Download abbrechen',command=self.cancel_download,state='disabled')
        self.download_cancel.grid(row=3,column=2,sticky='e')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(7,8))
        self.start_button=ttk.Button(bar,text='Spracherkennung starten',style='Accent.TButton',command=self.start)
        self.start_button.pack(side='left')
        self.stop_button=ttk.Button(bar,text='Stopp',command=self.stop,state='disabled');self.stop_button.pack(side='left',padx=6)
        ttk.Label(f,textvariable=self.status,style='DialogMuted.TLabel',wraplength=610).pack(anchor='w',fill='x',pady=(0,5))
        meter=ttk.Frame(f);meter.pack(fill='x',pady=(0,5))
        ttk.Label(meter,text='Mikrofonpegel').pack(side='left',padx=(0,8))
        self.level=ttk.Progressbar(meter,maximum=60,mode='determinate');self.level.pack(side='left',fill='x',expand=True)
        self.level_text=tk.StringVar(master=w,value='Aus')
        ttk.Label(meter,textvariable=self.level_text,width=24,anchor='w').pack(side='left',padx=(8,0))
        ttk.Label(f,text='ZULETZT ERKANNTER TEXT (nur lokal)',style='DialogSection.TLabel').pack(anchor='w')
        self.transcript=tk.Text(f,height=3,wrap='word',state='disabled',font=('TkDefaultFont',11),
                                bg=app.ui_palette['raised'],fg=app.ui_palette['ink'],relief='flat',padx=8,pady=5)
        self.transcript.pack(fill='x',pady=(3,6))
        self.set_transcript('')
        if lyrics:
            self.mode=tk.StringVar(master=w,value='Manuell')
            self.sensitivity=tk.DoubleVar(master=w,value=.85)
            self.suggestion=tk.StringVar(master=w,value='Kein Vorschlag')
            ttk.Label(f,text='Betriebsart').pack(anchor='w')
            ttk.Combobox(f,textvariable=self.mode,values=('Manuell','KI-Assistent','Vollautomatik'),state='readonly').pack(fill='x')
            ttk.Label(f,text='Mindestübereinstimmung (höher = vorsichtiger)').pack(anchor='w')
            ttk.Scale(f,from_=.75,to=.98,variable=self.sensitivity).pack(fill='x')
            ttk.Label(f,textvariable=self.suggestion,wraplength=600).pack(fill='x',pady=8)
            ttk.Button(f,text='Vorgeschlagene Folie live senden',command=self.apply_song).pack(anchor='w')
            ttk.Button(f,text='Pause / Manuell',command=lambda:self.mode.set('Manuell')).pack(anchor='w')
            ttk.Button(f,text='Im Arbeitsbereich weiterhören',command=w.withdraw).pack(anchor='e',pady=4)
            ttk.Button(f,text='Schließen',command=self.close).pack(anchor='e')
            self.mode.trace_add('write',lambda *args:self.song_mode_changed())
            self.update_controls();self.scan_devices();self.poll();return
        # Suggestions remain in this window only, no automatic plan changes.
        ttk.Label(f,text='ERKANNTE BIBELSTELLEN',style='DialogSection.TLabel').pack(anchor='w',pady=(3,4))
        frame=ttk.Frame(f);frame.pack(fill='both',expand=True)
        frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        self.tree=ttk.Treeview(frame,columns=('reference','time'),show='headings',selectmode='browse',height=4)
        self.tree.heading('reference',text='Bibelstelle');self.tree.heading('time',text='Erkannt')
        self.tree.column('reference',width=410,minwidth=150);self.tree.column('time',width=95,minwidth=70,stretch=False)
        self.tree.grid(row=0,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);scroll.grid(row=0,column=1,sticky='ns');self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind('<<TreeviewSelect>>',self.select_reference)
        ttk.Button(f,text='Verlauf leeren',command=self.clear_history).pack(anchor='e',pady=(3,5))
        row=ttk.Frame(f);row.pack(fill='x',pady=3);row.columnconfigure(1,weight=1)
        self.reference=tk.StringVar(master=w)
        ttk.Label(row,text='Bibelstelle').grid(row=0,column=0,sticky='w',padx=(0,8),pady=3)
        ttk.Entry(row,textvariable=self.reference).grid(row=0,column=1,sticky='ew',pady=3)
        versions=installed_versions(app.db)
        self.version=tk.StringVar(master=w,value=app.version.get() if app.version.get() in versions else versions[0] if versions else '')
        ttk.Label(row,text='Übersetzung').grid(row=1,column=0,sticky='w',padx=(0,8),pady=3)
        self.version_box=ttk.Combobox(row,textvariable=self.version,values=versions,state='readonly')
        self.version_box.grid(row=1,column=1,sticky='ew')
        self.preview=tk.Text(f,height=5,wrap='word',state='disabled',font=('TkDefaultFont',11),
                             bg=app.ui_palette['raised'],fg=app.ui_palette['ink'],relief='flat',padx=8,pady=8)
        self.preview.pack(fill='both',expand=True,pady=5)
        self.reference.trace_add('write',lambda *a:self.update_preview())
        self.version.trace_add('write',lambda *a:self.update_preview())
        actions=ttk.Frame(f);actions.pack(fill='x',pady=(5,0))
        self.add_button=ttk.Button(actions,text='Zum Ablauf hinzufügen',command=lambda:self.apply(False),state='disabled')
        self.add_button.pack(side='right',padx=(6,0))
        self.live_button=ttk.Button(actions,text='Live senden …',style='Accent.TButton',command=lambda:self.apply(True),state='disabled')
        self.live_button.pack(side='right')
        ttk.Button(actions,text='Schließen',command=self.close).pack(side='left')
        self.update_controls();self.scan_devices();self.update_preview();self.poll()

    def busy(self):
        return bool((self.session and self.session.thread and self.session.thread.is_alive()) or
                    (self.download_thread and self.download_thread.is_alive()))

    def scan_devices(self):
        if self.closed or self.busy() or (self.device_thread and self.device_thread.is_alive()):return
        self.status.set('Audioquellen werden gesucht …')
        self.refresh_button.configure(state='disabled')
        def worker():
            try:self.events.put(('devices',audio_devices()))
            except Exception as exc:self.events.put(('device-error',str(exc)))
        self.device_thread=threading.Thread(target=worker,daemon=True,name='bible-speech-devices')
        self.device_thread.start();self.update_controls()

    def update_channels(self):
        i=self.device_box.current()
        channels=self.devices[i].channels if 0<=i<len(self.devices) else 1
        self.channel_box.configure(values=[str(i+1) for i in range(channels)])
        if not self.channel.get().isdigit() or not 1<=int(self.channel.get())<=channels:self.channel.set('1')
        self.update_controls()

    def remember_audio_input(self):
        index=self.device_box.current()
        if not 0<=index<len(self.devices):return
        cfg=self.app.cfg
        if not isinstance(cfg,dict):return
        mode='lyrics' if self.lyrics else 'bible'
        saved=audio_input_record(self.devices[index],self.channel.get())
        if saved==audio_input_preference(cfg,mode):return
        old=cfg.get('speech_inputs')
        cfg['speech_inputs']={**(old if isinstance(old,dict) else {}),mode:saved}
        try:self.app.prefs()
        except Exception as exc:
            if old is None:cfg.pop('speech_inputs',None)
            else:cfg['speech_inputs']=old
            self.status.set('Audioquelle gewählt, aber nicht gespeichert: '+str(exc))

    def install_model(self):
        if self.closed or self.busy() or model_ready(self.path):return
        if not mb.askyesno('Sprachmodell herunterladen?',
            f'Quelle: https://huggingface.co/{MODEL_REPO}\n\nWhisper Base, mehrsprachig (ca. 148 MB, maximal {MODEL_LIMIT//1024**2} MiB). '
            'Das Modell wird lokal gespeichert. Es werden keine Mikrofonaufnahmen übertragen.\n\nJetzt herunterladen?',
            default=mb.NO,parent=self.window):return
        self.download_stop=threading.Event();self.model_status.set('Sprachmodell wird heruntergeladen …')
        def worker():
            last=[0]
            def progress(total):
                if total-last[0]>=1024**2:last[0]=total;self.events.put(('download-progress',total))
            try:
                download_model(self.path,self.download_stop,progress);self.events.put(('download-done',None))
            except SpeechCancelled:self.events.put(('download-cancelled',None))
            except Exception as exc:self.events.put(('download-error',str(exc)))
        self.download_thread=threading.Thread(target=worker,daemon=True,name='bible-speech-model')
        self.download_thread.start();self.update_controls()

    def cancel_download(self):
        self.download_stop.set();self.model_status.set('Download wird abgebrochen …')

    def start(self):
        if self.closed or self.busy() or not model_ready(self.path):return
        i=self.device_box.current()
        if not 0<=i<len(self.devices):return
        self.remember_audio_input()
        self.recent_sentences=[];self.latest_reference='';self.last_seen.clear()
        self.session_error=False;self.set_transcript('');self.level.configure(value=0);self.level_text.set('Warte auf Audio …')
        self.session=SpeechSession(self.path,self.devices[i],int(self.channel.get()),(SongTranscriptDetector() if self.lyrics else ReferenceDetector(self.app.bible_books)))
        self.status.set('Spracherkennung startet …');self.session.start();self.update_controls()
        if self.lyrics:
            self.last_context=None;self.sync_song_context();self.show_song_status('Hört zu · warte auf Gesang')

    def stop(self):
        if self.session and not self.session.stop_event.is_set():
            self.session.stop();self.status.set('Spracherkennung wird beendet …')
            self.set_transcript('');self.level.configure(value=0);self.level_text.set('Aus')
        if self.lyrics:self.clear_song_tracking()
        self.update_controls()

    def set_transcript(self,value):
        self.transcript.configure(state='normal');self.transcript.delete('1.0','end')
        self.transcript.insert('1.0',value or 'Noch kein Text erkannt.');self.transcript.configure(state='disabled')

    def update_meter(self):
        active=self.session and not self.session.stop_event.is_set()
        level=self.session.meter() if active else None
        self.level.configure(value=0 if level is None else level+60)
        self.level_text.set(('Warte auf Audio …' if active else 'Aus') if level is None else
                            ('Kein / sehr leises Signal' if level<=-55 else f'{level:.0f} dBFS'))

    def update_controls(self):
        if self.closed:return
        busy=self.busy()
        scanning=bool(self.device_thread and self.device_thread.is_alive())
        downloading=bool(self.download_thread and self.download_thread.is_alive())
        listening=bool(self.session and self.session.thread and self.session.thread.is_alive())
        ready=model_ready(self.path)
        if not downloading:self.model_status.set('Lokales Whisper-Modell installiert' if ready else 'Whisper Base · einmaliger Download ca. 148 MB')
        self.download_button.configure(state='disabled' if busy or ready else 'normal')
        self.download_cancel.configure(state='normal' if downloading else 'disabled')
        self.refresh_button.configure(state='disabled' if busy or scanning else 'normal')
        self.device_box.configure(state='disabled' if busy or scanning else 'readonly')
        self.channel_box.configure(state='disabled' if busy or scanning else 'readonly')
        self.start_button.configure(state='normal' if ready and not busy and not scanning and 0<=self.device_box.current()<len(self.devices) else 'disabled')
        self.stop_button.configure(state='normal' if listening and not self.session.stop_event.is_set() else 'disabled')

    def add_reference(self,reference):
        now=time.monotonic()
        old_latest=self.latest_reference
        # Overlapping windows often first yield a chapter and then the full
        # verse. Do not let a later clipped chapter replace a precise result.
        if now-self.last_seen.get(reference,-10000)<12:return
        if old_latest and old_latest.startswith(reference+',') and now-self.last_seen.get(old_latest,-10000)<15:return
        try:
            version=self.version.get()
            if version not in installed_versions(self.app.db):raise ValueError('Keine Bibelübersetzung installiert')
            self.app.resolve_bible(confirmed_reference(reference,version))
        except Exception as exc:
            self.status.set('Bibelstelle erkannt, aber nicht verfügbar: '+reference+' · '+str(exc));return
        self.latest_reference=reference
        self.last_seen[reference]=now
        # Keep manual edits/older chosen entries intact; follow new suggestions
        # automatically if the operator is still on the last recognized one.
        follow=not self.reference.get().strip() or self.reference.get()==old_latest
        previous=next((key for key,ref in self.history.items() if ref==reference),None)
        stamp=dt.datetime.now().strftime('%H:%M:%S')
        if previous is not None:
            self.tree.item(previous,values=(reference,stamp));self.tree.move(previous,'',0)
        else:
            self.counter+=1;key=str(self.counter);self.history[key]=reference
            self.tree.insert('',0,iid=key,values=(reference,stamp));previous=key
            while len(self.history)>40:
                old=self.tree.get_children()[-1];removed=self.history.pop(old)
                self.last_seen.pop(removed,None);self.tree.delete(old)
        if follow:
            self.tree.selection_set(previous);self.reference.set(reference)
        self.status.set('Erkannt: '+reference+' · hört weiter zu')

    def select_reference(self,event=None):
        selected=self.tree.selection()
        if selected and selected[0] in self.history:self.reference.set(self.history[selected[0]])

    def clear_history(self):
        self.tree.delete(*self.tree.get_children());self.history.clear();self.last_seen.clear()
        self.reference.set('');self.latest_reference=''

    def update_preview(self):
        valid=False
        try:
            if not self.reference.get().strip():raise ValueError('Erkannte Bibelstelle wählen oder manuell korrigieren.')
            if self.version.get() not in installed_versions(self.app.db):raise ValueError('Keine Bibelübersetzung installiert. Bitte unter Einstellungen → Bibelmodule importieren.')
            ref=confirmed_reference(self.reference.get(),self.version.get())
            slides=self.app.resolve_bible(ref)
            preview='\n\n'.join(body for _,body in slides);valid=bool(slides)
        except Exception as exc:preview=str(exc)
        self.preview.configure(state='normal');self.preview.delete('1.0','end');self.preview.insert('1.0',preview);self.preview.configure(state='disabled')
        for button in (self.add_button,self.live_button) if hasattr(self,'add_button') else ():
            button.configure(state='normal' if valid else 'disabled')

    def apply(self,live):
        try:
            if live and not mb.askyesno('Bibelstelle live senden?',
                'Diese Bibelstelle zum Ablauf hinzufügen und den ersten Vers jetzt an die vorgesehenen Ausgaben senden?',
                parent=self.window,default=mb.NO):return
            success=use_suggestion(self.app,self.reference.get(),self.version.get(),live)
            self.status.set('Bibelstelle hinzugefügt' if not live else 'Bibelstelle an Live-Ausgabe übergeben' if success else 'Bibelstelle hinzugefügt · bitte im Ablauf auswählen')
        except Exception as exc:mb.showerror('Bibel-Assistent',str(exc),parent=self.window)

    def poll(self):
        self.job=None
        if self.closed:return
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='devices':
                    self.devices,default=value;self.device_box.configure(values=[d.label for d in self.devices])
                    saved=audio_input_preference(self.app.cfg,'lyrics' if self.lyrics else 'bible')
                    index,channel,missing=audio_input_choice(self.devices,default,saved)
                    if index>=0:self.device_box.current(index);self.channel.set(str(channel))
                    else:self.device_box.set('')
                    self.status.set('Gespeicherte Audioquelle nicht verfügbar · bitte Quelle prüfen' if missing and self.devices else
                                    'Spracherkennung aus' if self.devices else 'Keine Audioquelle gefunden')
                    self.update_channels()
                elif kind=='device-error':
                    self.devices=[];self.device_box.configure(values=[]);self.device_box.set('')
                    self.status.set('Audioquellen nicht verfügbar: '+value+' · Mikrofon und Installation prüfen.')
                elif kind=='download-progress':self.model_status.set(f'Download: {value/1024**2:.1f} MiB von ca. 141 MiB')
                elif kind=='download-error':self.status.set('Download fehlgeschlagen: '+value)
                elif kind=='download-cancelled':self.status.set('Download abgebrochen')
                elif kind=='download-done':self.status.set('Sprachmodell installiert · bereit')
        except queue.Empty:pass
        if self.session:
            if self.lyrics and not self.session.stop_event.is_set():
                self.sync_song_context()
                if self.pending and time.monotonic()-self.pending[2]>4.0:
                    from dataclasses import replace
                    self.pending=None
                    if self.last_context:
                        self.app.parts.set_song_tracking(self.app.parts.live_row,self.last_context[1],replace(self.follower.last_result,suggested=None,automatic=False))
                    self.show_song_status('Vorschlag abgelaufen · warte auf frischen Gesang')
            try:
                while True:
                    kind,value=self.session.events.get_nowait()
                    if kind=='reference' and not self.session.stop_event.is_set():self.add_reference(value)
                    elif kind=='status' and not self.session.stop_event.is_set():self.status.set(value)
                    elif kind=='transcript' and not self.session.stop_event.is_set():
                        self.set_transcript(value)
                        for sentence in re.split(r'(?<=[.!?])\s+',value.strip()):
                            if sentence and (not self.recent_sentences or sentence!=self.recent_sentences[-1]):self.recent_sentences.append(sentence)
                        self.recent_sentences=self.recent_sentences[-5:]
                    elif kind=='song-observation' and self.lyrics and not self.session.stop_event.is_set():self.match_song(value)
                    elif kind=='error':
                        self.session_error=True;self.status.set(value)
                        if self.lyrics:self.clear_song_tracking()
                    elif kind=='done':
                        if not self.session_error:self.status.set('Spracherkennung aus')
                        self.set_transcript('')
                        if self.lyrics:self.clear_song_tracking()
            except queue.Empty:pass
        self.update_meter();self.update_controls()
        if not self.lyrics and getattr(self.app,'inline_speech_requested',False) and self.start_button.cget('state')=='normal':
            self.app.inline_speech_requested=False;self.start();self.window.withdraw()
        self.job=self.window.after(200,self.poll)

    def song_context(self):
        app=self.app;i=app.idx()
        if i is None or not getattr(app,'song_live_ids',[]) or getattr(app,'close_pending',False) or getattr(app,'outputs_released',False):return None
        row=app.rows[i];index=app.parts.live_index
        if row.get('kind')!='song' or app.parts.live_row is not row or index is None or app.parts.curselection()!=(index,):return None
        return (id(row),index,tuple(app.slides))

    def show_song_status(self,message):
        self.suggestion.set(message)
        self.app.show_song_follow_status(message,self.mode.get(),self.pending is not None and self.mode.get()!='Manuell')

    def clear_song_tracking(self):
        self.pending=None;self.last_context=None
        try:self.app.parts.clear_song_tracking();self.app.clear_song_follow_status()
        except tk.TclError:pass

    def song_mode_changed(self):
        self.pending=None
        if self.session and not self.session.stop_event.is_set():
            self.last_context=None;self.sync_song_context()
            self.show_song_status('Modus geändert · warte auf neue Textauswertung')

    def sync_song_context(self):
        context=self.song_context()
        if context!=self.last_context:
            self.last_context=context;self.pending=None
            self.app.parts.clear_song_tracking()
            self.follower.reset(context[2] if context else (),context[1] if context else 0,time.monotonic())
            self.show_song_status('Warte auf eindeutigen Gesang …' if context else 'Warte auf ein aktives Lied · Automatik pausiert')
        return context

    def match_song(self,observation):
        context=self.sync_song_context()
        if not context:return
        now=time.monotonic()
        result=self.follower.observe(observation,now,self.sensitivity.get())
        self.pending=(context,result.suggested,now) if result.suggested is not None and self.mode.get()!='Manuell' else None
        self.app.parts.set_song_tracking(self.app.parts.live_row,context[1],result)
        message=result.message
        if result.score:message+=f' · letzte bestätigte Übereinstimmung {result.score:.0%}'
        self.show_song_status(message)
        if self.pending and result.automatic and self.mode.get()=='Vollautomatik':self.apply_song()

    def apply_song(self):
        if not self.pending or self.mode.get()=='Manuell' or not self.session or self.session.stop_event.is_set():return
        context,i,created=self.pending;self.pending=None
        if context!=self.song_context() or time.monotonic()-created>4.0:
            self.show_song_status('Vorschlag nicht mehr aktuell');return
        app=self.app
        app.parts.selection_clear(0,'end');app.parts.selection_set(i);app.parts.see(i)
        app.preview_slide();app.go()
        self.sync_song_context()

    def destroyed(self,event):
        if event.widget is self.window:self.shutdown()

    def shutdown(self):
        if self.closed:return
        self.closed=True
        if not self.lyrics:self.app.inline_speech_requested=False
        else:self.clear_song_tracking()
        self.download_stop.set()
        if self.session:self.session.stop()
        if self.job is not None:
            try:self.window.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None

    def close(self):
        if self.closed:return
        self.shutdown()
        if self.window.winfo_exists():self.window.destroy()
