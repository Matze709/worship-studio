"""Opt-in background presenter keys; never monitor ordinary typing."""
import sys
from queue import Empty, Queue
from shortcuts import shortcut_mapping

KEY_CODES = {116:'Prior', 121:'Next', 122:'F1', 120:'F2', 99:'F3', 118:'F4',
             96:'F5', 97:'F6', 98:'F7', 100:'F8', 101:'F9', 109:'F10', 111:'F12'}

WIN_KEY_CODES={0x21:"Prior",0x22:"Next",**{0x6f+i:f"F{i}" for i in (*range(1,11),12)}}

def global_action(mapping, code, mods, platform="darwin"):
    key = (WIN_KEY_CODES if platform=="win32" else KEY_CODES).get(code)
    return mapping.get((tuple(mods), key)) if key else None

class GlobalPresenter:
    def __init__(self, app):
        self.app = app
        self.monitor = None
        self.job = None
        self.events = Queue(maxsize=32)

    def start(self):
        if self.monitor is not None:return
        if sys.platform == 'win32':
            self.start_windows()
            return
        if sys.platform != 'darwin':
            raise ValueError('Globale Presenter-Steuerung benötigt macOS oder Windows.')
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

    def start_windows(self):
        import ctypes as c
        from ctypes import wintypes as t
        self.win_user=c.WinDLL('user32',use_last_error=True)
        self.win_kernel=c.WinDLL('kernel32',use_last_error=True)
        self.win_user.GetForegroundWindow.restype=t.HWND
        self.win_user.GetWindowThreadProcessId.argtypes=[t.HWND,c.POINTER(t.DWORD)]
        self.win_user.GetAsyncKeyState.argtypes=[c.c_int]
        self.win_user.GetAsyncKeyState.restype=c.c_short
        self.win_kernel.OpenProcess.argtypes=[t.DWORD,t.BOOL,t.DWORD]
        self.win_kernel.OpenProcess.restype=t.HANDLE
        self.win_kernel.QueryFullProcessImageNameW.argtypes=[t.HANDLE,t.DWORD,t.LPWSTR,c.POINTER(t.DWORD)]
        self.win_kernel.CloseHandle.argtypes=[t.HANDLE]
        self.win_down={key for key in WIN_KEY_CODES if self.win_user.GetAsyncKeyState(key)&0x8000}
        self.monitor='windows'
        self.job=self.app.r.after(25,self.windows_poll)

    def windows_other_app(self):
        import ctypes as c
        from ctypes import wintypes as t
        import os
        pid=t.DWORD()
        self.win_user.GetWindowThreadProcessId(self.win_user.GetForegroundWindow(),c.byref(pid))
        if not pid.value or pid.value==os.getpid():return False
        handle=self.win_kernel.OpenProcess(0x1000,False,pid.value)
        if not handle:return False
        try:
            name=c.create_unicode_buffer(32768);size=t.DWORD(len(name))
            if not self.win_kernel.QueryFullProcessImageNameW(handle,0,name,c.byref(size)):return False
            return os.path.basename(name.value).casefold()!='powerpnt.exe'
        finally:self.win_kernel.CloseHandle(handle)

    def windows_poll(self):
        self.job=None
        if self.monitor!='windows':return
        try:
            # Only Page Up/Down and configured F-keys, no text input.
            down={key for key in WIN_KEY_CODES if self.win_user.GetAsyncKeyState(key)&0x8000}
            pressed=down-self.win_down;self.win_down=down
            native=getattr(self.app,"native_clicker",None)
            if native:pressed-=native.registered
            app=self.app
            if (pressed and self.windows_other_app() and
                (getattr(app,'native_session',None) or getattr(app.parts,'live_row',None) is not None)
                and not app.r.grab_current()):
                mods=tuple(name for code,name in ((0x11,'Strg'),(0x12,'Alt'),(0x10,'Umschalt'))
                           if self.win_user.GetAsyncKeyState(code)&0x8000)
                if self.win_user.GetAsyncKeyState(0x5b)&0x8000 or self.win_user.GetAsyncKeyState(0x5c)&0x8000:return
                mapping=shortcut_mapping(app.shortcuts)
                for key in sorted(pressed):
                    action=global_action(mapping,key,mods,'win32')
                    if action:app.guarded(getattr(app,action))
        finally:
            if self.monitor=='windows':self.job=self.app.r.after(25,self.windows_poll)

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
        if self.monitor=='windows':
            self.monitor=None
        elif self.monitor is not None:
            from AppKit import NSEvent
            NSEvent.removeMonitor_(self.monitor);self.monitor=None
        if self.job is not None:
            self.app.r.after_cancel(self.job);self.job=None
        while not self.events.empty():
            try:self.events.get_nowait()
            except Empty:break


class NativePresenter:
    """Own PageUp/Down only for the lifetime of a Windows native show."""
    def __init__(self):
        import threading
        self.events=Queue(maxsize=16)
        self.closed=threading.Event()
        self.registered=set()
        threading.Thread(target=self.run,daemon=True,name='worship-pp-presenter').start()

    def run(self):
        import ctypes as c
        from ctypes import wintypes as t
        u=c.WinDLL('user32',use_last_error=True)
        actions={1:(0x22,'next'),2:(0x21,'previous')}
        msg=t.MSG()
        try:
            for ident,(key,_) in actions.items():
                if u.RegisterHotKey(None,ident,0x4000,key):self.registered.add(key)
            while not self.closed.is_set():
                while u.PeekMessageW(c.byref(msg),None,0x0312,0x0312,1):
                    action=actions.get(msg.wParam)
                    if action:
                        try:self.events.put_nowait(action[1])
                        except Exception:pass
                self.closed.wait(.02)
        finally:
            for ident,(key,_) in actions.items():
                if key in self.registered:u.UnregisterHotKey(None,ident)
            self.registered.clear()

    def stop(self):self.closed.set()
