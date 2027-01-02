"""Tk integration for native PowerPoint sessions; Office calls run off the UI thread."""
from temporary_storage import working_home
import sys
import threading
import time
from queue import Queue, Empty
from tkinter import messagebox as mb
from native_powerpoint import PowerPointSession, powerpoint_available,native_preview_pages,build_native_previews,PENDING,APP_CLOSED,SHOW_ENDED

class NativePowerPointUI:
    native_session = None
    native_pending = False
    native_poll_job = None
    native_shutdown_callback = None
    native_shutdown_job = None
    native_after_stop = None
    native_error = None
    native_last_index = None
    native_missing_screen_polls = 0
    native_started_at = 0
    native_stop_reason = None
    native_end_hold = False
    native_held_row = None
    native_mirror_ids = ()
    native_mirror = None
    native_clicker = None
    native_io_job = None
    native_mirror_index = None
    native_frame_seen = False
    native_curtain = False

    def native_stop_io(self):
        if self.native_io_job is not None:
            self.r.after_cancel(self.native_io_job);self.native_io_job=None
        if self.native_clicker is not None:
            self.native_clicker.stop();self.native_clicker=None
        if self.native_mirror is not None:
            self.native_mirror.stop();self.native_mirror=None
        self.native_frame_seen=False

    def native_stage_still(self,session,index):
        pages=native_preview_pages(session.row)
        for key in self.native_mirror_ids:
            entry=self.windows.get(key)
            if not entry or not entry[0].winfo_exists():continue
            if 0<=index<len(pages):
                try:self.draw_image(entry[1],pages[index]);continue
                except Exception:pass
            entry[1].clear()

    def native_update_io(self,session,index):
        if self.native_mirror_ids and index!=self.native_mirror_index:
            self.native_mirror_index=index
            if not self.native_frame_seen:self.native_stage_still(session,index)
        if sys.platform!='win32':return
        if self.native_clicker is None:
            from presenter import NativePresenter
            self.native_clicker=NativePresenter()
        handle=session.window_handle
        if self.native_mirror_ids and isinstance(handle,int) and handle>0:
            if self.native_mirror is None or self.native_mirror.hwnd!=handle:
                if self.native_mirror is not None:self.native_mirror.stop()
                from native_mirror import NativeMirror
                self.native_mirror=NativeMirror(handle)
                self.native_frame_seen=False
        if self.native_io_job is None:self.native_io_job=self.r.after(60,self.native_io_poll)

    def native_io_poll(self):
        self.native_io_job=None
        session=self.native_session
        if session is None:return
        clicker=self.native_clicker
        if clicker is not None:
            while True:
                try:action=clicker.events.get_nowait()
                except Empty:break
                if not self.r.grab_current():self.native_submit(action)
        mirror=self.native_mirror
        if mirror is not None:
            try:frame=mirror.frames.get_nowait()
            except Empty:pass
            else:
                if frame is not None:
                    self.native_frame_seen=True
                    for key in self.native_mirror_ids:
                        entry=self.windows.get(key)
                        if entry and entry[0].winfo_exists():entry[1].camera_frame(frame)
                elif self.native_frame_seen:
                    self.native_frame_seen=False
                    self.native_stage_still(session,self.native_last_index)
        self.native_io_job=self.r.after(60,self.native_io_poll)


    def native_cover_output(self,hold=False):
        """Put Worship Studio in front of the projector before closing Office."""
        entry=getattr(self,'windows',{}).get(getattr(self,'native_target',None))
        if not entry or not entry[0].winfo_exists():return False
        w,view=entry
        view.clear()
        shown=False
        if hold and self.native_last_index is not None:
            pages=native_preview_pages(self.native_session.row)
            if 0<=self.native_last_index<len(pages):
                try:
                    self.draw_image(view,pages[self.native_last_index])
                    shown=True
                except Exception:pass
        try:
            w.attributes('-topmost',True)
            w.deiconify();w.lift();w.update_idletasks()
        except Exception as exc:
            self.native_session.record_event('Projektor konnte vor Stopp nicht eingeblendet werden: '+str(exc))
            return False
        return shown

    def native_reveal_output(self,session):
        """Reveal only the already positioned native slideshow, never the editor."""
        if not self.native_curtain:return True
        if session.placement_warning is True:return False
        if session.bounds and not session.placement_attempted:return False
        entry=self.windows.get(self.native_target)
        if not entry or not entry[0].winfo_exists():return False
        if getattr(session,'platform',None)=='win32':
            from windows_powerpoint import reveal_window
            try:
                if not reveal_window(session.window_handle,session.bounds):return False
            except Exception as exc:
                session.record_event('PowerPoint-Fenster noch nicht bereit: '+str(exc));return False
        entry[0].withdraw()
        self.native_curtain=False
        return True

    def native_hold_external_end(self,session):
        return (self.native_last_index is not None
                and self.native_last_index+1==session.terminal_index
                and 'stop' not in self.native_queue and self.native_after_stop is None
                and not self.native_stop_reason)

    def native_restore_focus(self):
        # Raise only the control window, never hide the projector slideshow.
        self.r.deiconify();self.r.lift();self.r.focus_force()

    def request_native_previews(self,row,force=False):
        if native_preview_pages(row) and not force:return
        if self.native_session is not None:
            if force:mb.showinfo('PowerPoint-Vorschau','Bitte zuerst die laufende PowerPoint-Präsentation beenden.',parent=self.r)
            return
        jobs=getattr(self,'native_preview_jobs',None)
        if jobs is None:self.native_preview_jobs=jobs=set()
        key=id(row)
        if key in jobs:return
        jobs.add(key)
        snapshot=dict(row);results=Queue()
        if force:row.pop('preview_error',None)
        def work():results.put(build_native_previews(snapshot,working_home(self)))
        def poll():
            try:result=results.get_nowait()
            except Empty:self.r.after(100,poll);return
            jobs.discard(key)
            if not any(r is row for r in self.rows):return
            row.update(result);self.autosave()
            if self.idx() is not None and self.rows[self.idx()] is row:
                self.parts.schedule();self.preview_slide()
                if result.get('preview_error'):
                    self.status.set('PowerPoint-Vorschau nicht verfügbar: '+result['preview_error'])
                    if force:mb.showwarning('PowerPoint-Vorschau',result['preview_error'],parent=self.r)
        threading.Thread(target=work,daemon=True,name='worship-pp-preview').start();self.r.after(100,poll)

    def start_native(self, row, active, screens):
        if not powerpoint_available():
            message='Microsoft PowerPoint (Desktopversion) ist nicht installiert. Die Originaldatei bleibt gespeichert.'
            self.status.set(message);mb.showerror('PowerPoint nicht verfügbar',message,parent=self.r)
            return
        if getattr(self,'native_preview_jobs',set()):
            message='PowerPoint-Vorschaubilder werden noch erzeugt. Bitte kurz warten und erneut „Live anzeigen“ wählen.'
            self.status.set(message);mb.showinfo('PowerPoint wird vorbereitet',message,parent=self.r)
            return
        connected=[key for key in active if key not in screens or screens[key] is not None]
        if not connected:return
        target=self.monitor_output if self.monitor_output in connected else connected[0]
        screen=screens.get(target)
        for key in connected:self.window(key,screens.get(key),checked=True)
        self.native_mirror_ids=tuple(key for key in connected if key!=target)
        self.native_mirror_index=None
        self.native_frame_seen=False
        for key in self.native_mirror_ids:
            self.windows[key][1].set_output_clock(None)
        window=self.windows[target][0]
        bounds=screen
        if bounds is None:
            # Manual output geometry is also supported when no screen ID is assigned.
            window.update_idletasks()
            values=(window.winfo_x(),window.winfo_y(),window.winfo_width(),window.winfo_height())
            if all(isinstance(v,int) for v in values) and min(values[2:])>=100:
                bounds=dict(zip(('x','y','width','height'),values))
        session=PowerPointSession(row,working_home(self),bounds=bounds)
        self.song_live_ids=[];self.combo_session=None;self.stop_media();self.stop_camera();self.stop_timer()
        for key,(w,v) in self.windows.items():
            if w.winfo_exists():v.clear()
        # Keep a black, topmost curtain on the projector while Office opens
        # and moves its own window. Never expose the desktop/editor early.
        self.windows[target][1].set_output_clock(None)
        window.attributes('-topmost',True);window.deiconify();window.lift();window.update_idletasks()
        self.native_curtain=True
        self.native_session=session
        self.native_queue=[]
        self.native_after_stop=None
        self.native_error=None
        self.native_last_index=None
        self.native_end_hold=False
        self.native_held_row=None
        self.native_missing_screen_polls=0
        self.native_started_at=time.monotonic()
        self.native_stop_reason=None
        self.native_target=target
        self._live_route_ids=tuple(active)
        self._offline_live_ids=set(active)-set(connected)
        self.live_output_id=target
        self.refresh_monitor_formats()
        self.direction_monitor_layout('live',False)
        self.live.set_output_clock(None)
        self.live.clear('PowerPoint startet …')
        self.live_name.set(row['title'])
        self.status.set('PowerPoint startet · '+self.output_name(target))
        self.native_submit('start')

    def native_retry_start(self):
        # A second Live click is a deliberate retry only if Office has
        # not confirmed playback. Never reopen/restart a healthy show.
        if self.native_session is None or self.native_pending or not self.native_error:return
        self.status.set('PowerPoint wird erneut gestartet …')
        self.native_submit('start')

    def native_display_disconnected(self, assigned, online_ids):
        """Use physical CoreGraphics enumeration, not the Tk/AppKit window.
        Allow a long startup grace period and require persistent absence.
        """
        if (assigned is None or not online_ids or assigned['id'] in online_ids
                or time.monotonic()-self.native_started_at<15):
            self.native_missing_screen_polls=0
            return False
        self.native_missing_screen_polls+=1
        return self.native_missing_screen_polls>=6

    def native_display_lost(self):
        if self.native_session is None or self.native_stop_reason:return
        self.native_stop_reason='PowerPoint beendet: zugeordneter Bildschirm ist laut System (CoreGraphics / Windows) nicht mehr verbunden.'
        self.native_session.record_event(self.native_stop_reason)
        self.native_submit('stop')

    def native_submit(self, action):
        session=self.native_session
        if session is None:return
        if action=='stop':self.native_stop_io()
        if self.native_shutdown_callback is not None and action!='stop':return
        if self.native_pending:
            if action=='stop':self.native_queue=['stop']
            elif action in ('next','previous') and len(self.native_queue)<8 and 'stop' not in self.native_queue:self.native_queue.append(action)
            return
        self.native_pending=True
        if self.native_poll_job is not None:
            self.r.after_cancel(self.native_poll_job);self.native_poll_job=None
        results=Queue(maxsize=1)
        def work():
            try:results.put((True,session.command(action)))
            except Exception as exc:results.put((False,str(exc)))
        def complete():
            try:ok,value=results.get_nowait()
            except Empty:
                self.r.after(60,complete);return
            if self.native_session is not session:return
            self.native_pending=False
            if self.native_shutdown_callback is not None:
                # Quitting takes priority over navigation, polling and error dialogs.
                if ok and value in (None,APP_CLOSED):
                    self.native_shutdown_done()
                elif action=='stop':
                    self.native_shutdown_done(str(value) if not ok else 'PowerPoint hat das Ende nicht bestätigt.')
                else:
                    self.native_submit('stop')
                return
            if not ok:
                self.status.set(value)
                if action=='start':
                    self.native_error=value
                    self.live.clear('PowerPoint-Start nicht bestätigt')
                    if not session.open_requested:
                        # Preparation failed before Office received a document.
                        self.native_finished()
                    elif 'stop' in self.native_queue:
                        self.native_queue=[]
                        self.native_submit('stop')
                    else:
                        # A failed status/start reply does NOT mean the slide
                        # show is closed. Keep the document open and recover.
                        self.native_queue=[]
                        self.native_poll_job=self.r.after(1500,self.native_poll)
                elif 'stop' in self.native_queue and action!='stop':
                    self.native_queue=[]
                    self.native_submit('stop')
                elif action=='status':
                    if not self.native_error:self.native_error=value
                    if self.native_last_index is None:
                        self.live.clear('PowerPoint-Status nicht verfügbar · Stopp / erneut versuchen')
                    self.native_poll_job=self.r.after(3000,self.native_poll)
                elif action=='stop':
                    self.native_after_stop=None
                    self.live.clear('PowerPoint konnte nicht beendet werden · bitte manuell beenden')
                elif self.native_queue:self.native_submit(self.native_queue.pop(0))
                else:self.native_poll_job=self.r.after(1500,self.native_poll)
                return
            if value == APP_CLOSED:
                self.native_error='PowerPoint-Anwendung hat sich beendet. Diagnose: '+str(session.log_path)
                if self.native_hold_external_end(session):
                    self.native_end_hold=self.native_cover_output(True)
                self.native_finished()
                return
            if value == SHOW_ENDED:
                # The slideshow was closed directly in Office, leaving its
                # editor behind. Cover the projector first, then close only
                # our disposable show. If we were at the end, retain a still.
                self.native_end_hold=self.native_cover_output(self.native_hold_external_end(session))
                self.native_error=None
                self.native_queue=[]
                self.native_submit('stop')
                return
            if value is None:
                if action=='status' and self.native_hold_external_end(session):
                    self.native_end_hold=self.native_cover_output(True)
                if action in ('start','status') and self.native_last_index is None and not self.native_error:
                    self.native_error='PowerPoint wurde geschlossen, bevor die Bildschirmpräsentation bestätigt wurde. Bitte erneut Live anzeigen.'
                self.native_finished()
                return
            if value == PENDING:
                message='PowerPoint-Show noch nicht erkannt · ggf. Bildschirmpräsentation in PowerPoint starten oder Ausblenden'
                if not self.native_error:self.native_error=message
                self.status.set(self.native_error)
                if self.native_last_index is None:self.live.clear('PowerPoint · warte auf Folienstatus …')
                if self.native_queue:self.native_submit(self.native_queue.pop(0))
                else:self.native_poll_job=self.r.after(1500,self.native_poll)
                return
            if self.native_curtain:
                if 'stop' in self.native_queue:
                    self.native_queue=[];self.native_submit('stop');return
                if not self.native_reveal_output(session):
                    self.native_error='PowerPoint wird vorbereitet · Fensterposition noch nicht bestätigt'
                    self.status.set(self.native_error)
                    self.native_queue=[]
                    self.native_poll_job=self.r.after(1500,self.native_poll)
                    return
            self.native_error=None
            if self.native_last_index is None:
                from media_library import queue_recent_media
                queue_recent_media(self,session.row)
            self.native_last_index=value
            # Do not force Tk to the foreground here: on a Mac with one
            # screen that can switch Spaces and hide the native slideshow.
            row=session.row
            previews=native_preview_pages(row)
            names=' / '.join(self.output_name(n) for n in vars(self).get('_live_route_ids',(self.native_target,*self.native_mirror_ids)))
            self.live_monitor_title.set('Live · '+names+' · PowerPoint (Standbild-Vorschau)')
            if previews:
                try:self.draw_image(self.live,previews[value])
                except Exception:self.live.clear(f'PowerPoint · Folie {value+1} / {session.count}')
            else:self.live.clear(f'PowerPoint · Folie {value+1} / {session.count}\nOriginalausgabe in PowerPoint')
            self.live_name.set(row['title'])
            self.parts.mark_live(row,value)
            if "stop" not in self.native_queue:self.native_update_io(session,value)
            warning=' · Fensterposition bitte in PowerPoint prüfen' if session.placement_warning is True else ''
            self.status.set(f'PowerPoint live · {self.output_name(self.native_target)} · Folie {value+1}/{session.count}'+warning)
            if self.native_mirror_ids and not self.native_frame_seen:
                self.status.set(f'PowerPoint live · Folie {value+1}/{session.count} · weitere Ausgaben: Standbild'+warning)
            if session.held_at_end is True:
                self.status.set(f'PowerPoint live · {self.output_name(self.native_target)} · Letzte Folie bleibt live'+warning)
            offline=vars(self).get('_offline_live_ids',set())
            if offline:
                self.status.set(f'PowerPoint live · Folie {value+1}/{session.count} · Bildschirm fehlt: '+', '.join(self.output_name(n) for n in sorted(offline))+warning)
            if self.native_queue:self.native_submit(self.native_queue.pop(0))
            else:self.native_poll_job=self.r.after(1500,self.native_poll)
        threading.Thread(target=work,daemon=True,name='worship-native-powerpoint').start()
        self.r.after(60,complete)

    def native_poll(self):
        self.native_poll_job=None
        self.native_submit('status')

    def native_finished(self):
        self.native_stop_io()
        target=self.native_target
        session=self.native_session
        self.native_session=None
        self.native_curtain=False
        if self.native_poll_job is not None:
            self.r.after_cancel(self.native_poll_job);self.native_poll_job=None
        entry=self.windows.get(target)
        hold=self.native_end_hold and self.native_after_stop is None
        if entry and entry[0].winfo_exists():
            if not hold:entry[1].clear()
            entry[0].deiconify();entry[0].lift()
            options=self.output_control_options() if hasattr(self,'output_control_options') else {'topmost':False,'keep_minimized':True}
            entry[0].attributes('-topmost',options['topmost'])
            if self.r.state()=='iconic' and not options['keep_minimized']:entry[0].withdraw()
        for key in self.native_mirror_ids:
            secondary=self.windows.get(key)
            if secondary and secondary[0].winfo_exists() and not hold:secondary[1].clear()
        self._live_route_ids=(target,*self.native_mirror_ids) if hold else ()
        self._offline_live_ids=set()
        self.native_mirror_ids=()
        if not hold:self.live.clear('PowerPoint beendet')
        names=' / '.join(self.output_name(n) for n in self._live_route_ids)
        self.live_monitor_title.set('Live · '+(names or self.output_name(self.monitor_output)))
        if hold:
            self.native_held_row=session.row
            self.parts.mark_live(session.row,self.native_last_index)
        else:
            self.live_name.set('Keine Ausgabe');self.parts.mark_live(None,None)
        if self.r.state()!='iconic':self.native_restore_focus()
        self.status.set(self.native_stop_reason or
            ('PowerPoint extern beendet · letzte Folie als Standbild gehalten' if hold else
             self.native_error or 'PowerPoint beendet · Worship Studio wieder aktiv'))
        self.native_stop_reason=None
        self.native_end_hold=False
        callback=self.native_after_stop
        self.native_after_stop=None
        if callback is not None:self.r.after_idle(callback)

    def shutdown_native(self, callback):
        """Close the app exactly once, even when Office is busy or unreachable."""
        if self.native_session is None:
            callback(None)
            return
        self.native_stop_io()
        self.native_after_stop=None
        self.native_shutdown_callback=callback
        self.native_session.record_event('Stopp: Worship Studio wird beendet')
        self.native_queue=[]
        self.status.set('Worship Studio wird beendet · PowerPoint wird geschlossen …')
        # A start command can hang for up to 60 s. Never make quitting depend
        # on that subprocess or on a successful Apple Events response.
        self.native_shutdown_job=self.r.after(10000,lambda:self.native_shutdown_done(
            'PowerPoint antwortet nicht rechtzeitig.'))
        self.native_submit('stop')

    def native_shutdown_done(self, error=None):
        callback=self.native_shutdown_callback
        if callback is None:return
        self.native_shutdown_callback=None
        if self.native_shutdown_job is not None:
            self.r.after_cancel(self.native_shutdown_job);self.native_shutdown_job=None
        if self.native_poll_job is not None:
            self.r.after_cancel(self.native_poll_job);self.native_poll_job=None
        # Do not delete the session file if Office may still be using it.
        # Do not restore the output window or display another start/stop dialog.
        self.native_session=None
        self.native_curtain=False
        self.native_pending=False
        self.native_queue=[]
        callback(error)

    def stop_native(self, callback=None):
        """For switching live content: do not replace output until Office confirms stop."""
        if self.native_session is None:return True
        if callback is not None:self.native_after_stop=callback
        self.native_stop_io()
        self.native_end_hold=False
        self.native_cover_output()
        self.native_session.record_event('Stopp: Bedienbefehl (Ausblenden / Wechsel)')
        self.status.set('PowerPoint wird im Hintergrund beendet …')
        self.native_submit('stop')
        return False
