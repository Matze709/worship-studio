"""Opt-in macOS background presenter keys; never monitor ordinary typing."""
import sys
from queue import Empty, Queue
from shortcuts import shortcut_mapping

KEY_CODES = {116:'Prior', 121:'Next', 122:'F1', 120:'F2', 99:'F3', 118:'F4',
             96:'F5', 97:'F6', 98:'F7', 100:'F8', 101:'F9', 109:'F10', 111:'F12'}

def global_action(mapping, code, mods):
    key = KEY_CODES.get(code)
    return mapping.get((tuple(mods), key)) if key else None

class GlobalPresenter:
    def __init__(self, app):
        self.app = app
        self.monitor = None
        self.job = None
        self.events = Queue(maxsize=32)

    def start(self):
        if self.monitor is not None:return
        if sys.platform != 'darwin':
            raise ValueError('Globale Presenter-Steuerung ist derzeit nur unter macOS verfügbar.')
        from AppKit import NSEvent, NSEventMaskKeyDown, NSWorkspace
        from Quartz import AXIsProcessTrusted
        if not AXIsProcessTrusted():
            raise ValueError('Bitte Worship Studio unter Datenschutz & Sicherheit → Bedienungshilfen erlauben und erneut aktivieren.')
        def handle(event):
            if event.isARepeat():return
            # PowerPoint handles its own clicker events when foregrounded.
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            if front and (front.bundleIdentifier() or '').lower() == 'com.microsoft.powerpoint':return
            flags = event.modifierFlags()
            mods = tuple(name for mask,name in ((1<<18,'Strg'),(1<<20,'Cmd'),(1<<19,'Alt'),(1<<17,'Umschalt')) if flags & mask)
            action = global_action(shortcut_mapping(self.app.shortcuts), event.keyCode(), mods)
            if action:
                try:self.events.put_nowait(action)
                except Exception:pass
        self.monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskKeyDown, handle)
        if self.monitor is None:
            raise ValueError('Globale Tasten konnten nicht registriert werden. Bedienungshilfen prüfen.')
        self.job = self.app.r.after(80,self.poll)

    def poll(self):
        self.job=None
        if self.monitor is None:return
        while True:
            try:action=self.events.get_nowait()
            except Empty:break
            app=self.app
            if (getattr(app,'native_session',None) or getattr(app.parts,'live_row',None) is not None) and not app.r.grab_current():
                app.guarded(getattr(app,action))
        self.job=self.app.r.after(80,self.poll)

    def stop(self):
        if self.monitor is not None:
            from AppKit import NSEvent
            NSEvent.removeMonitor_(self.monitor);self.monitor=None
        if self.job is not None:
            self.app.r.after_cancel(self.job);self.job=None
        while not self.events.empty():
            try:self.events.get_nowait()
            except Empty:break
