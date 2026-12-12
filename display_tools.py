"""Discover connected displays and route output windows without guessing."""
import sys
import tkinter as tk
from tkinter import ttk, messagebox as mb

def windows_displays():
    import ctypes as c
    from ctypes import wintypes as t
    user=c.WinDLL('user32',use_last_error=True)
    class INFO(c.Structure):
        _fields_=[('cbSize',t.DWORD),('rcMonitor',t.RECT),('rcWork',t.RECT),('dwFlags',t.DWORD),('szDevice',t.WCHAR*32)]
    class DEVICE(c.Structure):
        _fields_=[('cb',t.DWORD),('DeviceName',t.WCHAR*32),('DeviceString',t.WCHAR*128),('StateFlags',t.DWORD),('DeviceID',t.WCHAR*128),('DeviceKey',t.WCHAR*128)]
    callback_type=c.WINFUNCTYPE(t.BOOL,t.HANDLE,t.HDC,c.POINTER(t.RECT),t.LPARAM)
    user.GetMonitorInfoW.argtypes=[t.HANDLE,c.POINTER(INFO)]
    user.GetMonitorInfoW.restype=t.BOOL
    user.EnumDisplayDevicesW.argtypes=[t.LPCWSTR,t.DWORD,c.POINTER(DEVICE),t.DWORD]
    user.EnumDisplayDevicesW.restype=t.BOOL
    user.EnumDisplayMonitors.argtypes=[t.HDC,c.POINTER(t.RECT),callback_type,t.LPARAM]
    user.EnumDisplayMonitors.restype=t.BOOL
    result=[]
    @callback_type
    def visit(handle,dc,rect,param):
        info=INFO();info.cbSize=c.sizeof(info)
        if not user.GetMonitorInfoW(handle,c.byref(info)):return True
        dev=DEVICE();dev.cb=c.sizeof(dev)
        found=user.EnumDisplayDevicesW(info.szDevice,0,c.byref(dev),1)
        r=info.rcMonitor
        result.append(dict(id='win:'+(dev.DeviceID if found and dev.DeviceID else info.szDevice),
            name=dev.DeviceString if found and dev.DeviceString else info.szDevice,
            x=r.left,y=r.top,width=r.right-r.left,height=r.bottom-r.top,primary=bool(info.dwFlags&1)))
        return True
    if not user.EnumDisplayMonitors(None,None,visit,0):raise OSError('Windows-Bildschirme konnten nicht ermittelt werden.')
    return result

def mac_displays():
    from AppKit import NSScreen
    from Quartz import CGDisplayCreateUUIDFromDisplayID
    from CoreFoundation import CFUUIDCreateString
    screens=list(NSScreen.screens())
    if not screens:return []
    primary=screens[0].frame();top=primary.origin.y+primary.size.height
    result=[]
    for i,screen in enumerate(screens):
        frame=screen.frame()
        display=int(screen.deviceDescription()['NSScreenNumber'])
        try:
            uid=CGDisplayCreateUUIDFromDisplayID(display)
            identifier=str(CFUUIDCreateString(None,uid)) if uid is not None else str(display)
        except Exception:identifier=str(display)
        name=str(screen.localizedName()) if hasattr(screen,'localizedName') else 'Bildschirm '+str(i+1)
        result.append(dict(id='mac:'+identifier,name=name,x=round(frame.origin.x),y=round(top-frame.origin.y-frame.size.height),
                           width=round(frame.size.width),height=round(frame.size.height),primary=i==0))
    return result

def list_displays():
    if sys.platform=='win32':screens=windows_displays()
    elif sys.platform=='darwin':screens=mac_displays()
    else:raise ValueError('Automatische Bildschirmerkennung ist für Windows und macOS verfügbar.')
    if len({s['id'] for s in screens})!=len(screens):raise ValueError('Bildschirme nicht eindeutig identifizierbar. Bitte manuell zuordnen.')
    return sorted(screens,key=lambda s:(not s['primary'],s['x'],s['y'],s['id']))

def display_label(screen):
    return f"{screen['name']} · {screen['width']} × {screen['height']}"+(' · Hauptbildschirm' if screen['primary'] else '')+f" · ({screen['x']}, {screen['y']})"

def resolve_outputs(assignments,active,screens):
    by_id={s['id']:s for s in screens};result={}
    for name in active:
        identifier=assignments.get(name,'')
        if not identifier:continue
        if identifier not in by_id:raise ValueError(name+': zugeordneter Bildschirm nicht verbunden. Bitte in Einstellungen prüfen.')
        if any(s['id']==identifier for s in result.values()):raise ValueError('Mehrere aktive Ausgaben sind demselben Bildschirm zugeordnet.')
        result[name]=by_id[identifier]
    return result

def screen_geometry(screen):
    return f"{screen['width']}x{screen['height']}+{screen['x']}+{screen['y']}"

def place_display(window,screen):
    window.attributes('-fullscreen',False)
    window.overrideredirect(True)
    window.geometry(screen_geometry(screen))
    window.update_idletasks()
    if sys.platform=='win32':
        import ctypes as c
        from ctypes import wintypes as t
        user=c.WinDLL('user32',use_last_error=True)
        user.GetAncestor.argtypes=[t.HWND,t.UINT];user.GetAncestor.restype=t.HWND
        user.SetWindowPos.argtypes=[t.HWND,t.HWND,c.c_int,c.c_int,c.c_int,c.c_int,t.UINT]
        user.SetWindowPos.restype=t.BOOL
        handle=user.GetAncestor(window.winfo_id(),2)
        if not user.SetWindowPos(handle,None,screen['x'],screen['y'],screen['width'],screen['height'],0x0014):
            raise OSError('Ausgabefenster konnte nicht positioniert werden.')

class DisplayTools:
    def software_settings(self):
        w=self.dialog_window('Einstellungen','Worship Studio an deinen Arbeitsplatz anpassen.',(820,680))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        f.columnconfigure(0,weight=1);f.columnconfigure(1,weight=1)
        options=[
            ('Bildschirme / Beamer','Angeschlossene Displays erkennen und Ausgaben zuordnen.',self.settings),
            ('Präsentationsdesign','Schriften, Farben und Präsentationsvorlagen.',self.design),
            ('Abschnittsfarben','Farbige Markierungen für Verse und Refrains.',self.section_color_settings),
            ('Liedbibliothek','Lokalen Liederordner verknüpfen und Lieder verwalten.',self.library),
            ('Bibelmodule','Übersetzungen importieren und Standardbibel wählen.',self.modules),
            ('Oberfläche','Helles oder dunkles Design (beim Neustart).',self.switch_appearance),
            ('Eigenes Logo','Individuelles Oberflächenlogo auswählen.',self.choose_logo),
            ('Standardlogo','Originales Worship-Studio-Logo wiederherstellen.',self.reset_logo),
            ('Über Worship Studio','Versionsinformationen anzeigen.',self.about)]
        for i,(title,desc,fn) in enumerate(options):
            line=ttk.Frame(f,padding=8);line.grid(row=i//2,column=i%2,sticky='nsew',padx=4,pady=4)
            ttk.Label(line,text=title,font=('TkDefaultFont',11,'bold')).pack(anchor='w')
            ttk.Label(line,text=desc,style='DialogMuted.TLabel',wraplength=280).pack(anchor='w')
            ttk.Button(line,text='Öffnen',command=lambda fn=fn:self.guarded(fn)).pack(anchor='w',pady=(4,0))
        ttk.Button(w,text='Schließen',style='Accent.TButton',command=w.destroy).pack(anchor='e',padx=20,pady=(0,12))

    def display_settings(self):
        w=self.dialog_window('Bildschirme / Beamer','Ordne die Ausgaben den angeschlossenen Bildschirmen zu.',(900,690))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        info=tk.StringVar(master=w);screens=[]
        draft=dict(self.cfg.get('display_assignments',{}))
        headers={n:tk.BooleanVar(master=w,value=v.get()) for n,v in self.headers.items()}
        behavior=tk.StringVar(master=w,value=self.behavior.get())
        coords={n:tk.StringVar(master=w,value=v.get()) for n,v in self.geometry.items()}
        combos={};ids={}
        top=ttk.Frame(f);top.pack(fill='x')
        ttk.Label(top,text='ANGESCHLOSSENE BILDSCHIRME',style='DialogSection.TLabel').pack(side='left')
        ttk.Button(top,text='Aktualisieren',command=lambda:refresh()).pack(side='right')
        ttk.Label(f,textvariable=info,style='DialogMuted.TLabel',wraplength=790,justify='left').pack(anchor='w',pady=(4,8))
        for n in self.targets:
            box=ttk.Frame(f,padding=(0,4));box.pack(fill='x')
            ttk.Label(box,text=n,font=('TkDefaultFont',12,'bold')).pack(anchor='w')
            combo=ttk.Combobox(box,state='readonly',width=58);combo.pack(fill='x',pady=3);combos[n]=combo
            def change(e,n=n):
                i=combos[n].current()
                if i>=0:draft[n]=ids[n][i]
            combo.bind('<<ComboboxSelected>>',change)
            line=ttk.Frame(box);line.pack(fill='x')
            ttk.Checkbutton(line,text='Überschriften',variable=headers[n]).pack(side='left')
            ttk.Label(line,text='Manuelle Position:').pack(side='left',padx=(12,4))
            ttk.Entry(line,textvariable=coords[n],width=22).pack(side='left')
            ttk.Separator(f).pack(fill='x',pady=2)
        def refresh():
            try:
                screens[:]=list_displays();info.set(f'{len(screens)} Bildschirm(e) erkannt. Auflösungen und Positionen entsprechen der Systemanzeige.')
            except Exception as e:
                screens.clear();info.set('Erkennung nicht verfügbar: '+str(e))
            for n,combo in combos.items():
                values=['Manuell / separates Fenster']+[display_label(s) for s in screens]
                keys=['']+[s['id'] for s in screens]
                selected=draft.get(n,'')
                if selected not in keys:
                    keys.append(selected);values.append('Nicht verbunden · gespeicherter Bildschirm')
                ids[n]=keys;combo.configure(values=values);combo.current(keys.index(selected))
        bottom=ttk.Frame(f);bottom.pack(fill='x',pady=(8,0))
        ttk.Label(bottom,text='Nicht gewählte Ausgaben').pack(side='left')
        ttk.Combobox(bottom,textvariable=behavior,values=['Schwarz','Beibehalten'],state='readonly',width=13).pack(side='left',padx=8)
        ttk.Label(f,text='Zuordnungen gelten bei der nächsten Live-Ausgabe bzw. beim Öffnen eines Ausgabefensters. Escape beendet Vollbild.',style='DialogMuted.TLabel',wraplength=790).pack(anchor='w',pady=6)
        buttons=ttk.Frame(f);buttons.pack(fill='x')
        def save():
            selected=[v for v in draft.values() if v]
            if len(set(selected))!=len(selected):raise ValueError('Bitte jeder Ausgabe einen eigenen Bildschirm zuordnen.')
            if any(s['primary'] and s['id'] in selected for s in screens):
                if not mb.askyesno('Hauptbildschirm','Der Hauptbildschirm ist einer Ausgabe zugeordnet. Die Bedienoberfläche kann dadurch verdeckt werden. Fortfahren?',parent=w):return
            self.cfg['display_assignments']=dict(draft)
            for n,v in headers.items():self.headers[n].set(v.get())
            for n,v in coords.items():self.geometry[n].set(v.get())
            self.behavior.set(behavior.get());self.prefs()
            self.status.set('Bildschirmzuordnungen gespeichert · Live-Ausgabe unverändert')
            w.destroy()
        def open_saved():
            if draft!=self.cfg.get('display_assignments',{}):
                mb.showinfo('Zuordnung speichern','Bitte die neue Zuordnung zuerst speichern.',parent=w);return
            self.guarded(lambda:self.window(output.get()))
        output=tk.StringVar(master=w,value='Beamer')
        ttk.Combobox(buttons,textvariable=output,values=list(self.targets),state='readonly',width=9).pack(side='left')
        ttk.Button(buttons,text='Ausgabefenster öffnen',command=open_saved).pack(side='left',padx=4)
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=4)
        ttk.Button(buttons,text='Speichern',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')
        refresh()
