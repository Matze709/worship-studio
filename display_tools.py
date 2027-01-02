"""Discover connected displays and route output windows without guessing."""
import sys
import tkinter as tk
from tkinter import ttk, messagebox as mb
from output_profiles import validate_outputs, new_output, selected_outputs, output_names, BACKGROUND_MODES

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

def mac_display_uuid(display):
    # PyObjC 11.1 does not expose this symbol on all macOS runners.
    # Call the native framework directly, retaining stable IDs when available.
    import ctypes as c
    cg=c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    cg.CGDisplayCreateUUIDFromDisplayID.argtypes=[c.c_uint32]
    cg.CGDisplayCreateUUIDFromDisplayID.restype=c.c_void_p
    cf.CFUUIDCreateString.argtypes=[c.c_void_p,c.c_void_p];cf.CFUUIDCreateString.restype=c.c_void_p
    cf.CFStringGetCString.argtypes=[c.c_void_p,c.c_void_p,c.c_long,c.c_uint32];cf.CFStringGetCString.restype=c.c_bool
    cf.CFRelease.argtypes=[c.c_void_p];cf.CFRelease.restype=None
    uid=cg.CGDisplayCreateUUIDFromDisplayID(display)
    if not uid:return str(display)
    value=None
    try:
        value=cf.CFUUIDCreateString(None,uid)
        buf=c.create_string_buffer(128)
        if value and cf.CFStringGetCString(value,buf,len(buf),0x08000100):return buf.value.decode('utf-8')
        return str(display)
    finally:
        if value:cf.CFRelease(value)
        cf.CFRelease(uid)

def mac_displays():
    from AppKit import NSScreen
    screens=list(NSScreen.screens())
    if not screens:return []
    primary=screens[0].frame();top=primary.origin.y+primary.size.height
    result=[]
    for i,screen in enumerate(screens):
        frame=screen.frame()
        display=int(screen.deviceDescription()['NSScreenNumber'])
        try:
            identifier=mac_display_uuid(display)
        except Exception:identifier=str(display)
        name=str(screen.localizedName()) if hasattr(screen,'localizedName') else 'Bildschirm '+str(i+1)
        result.append(dict(id='mac:'+identifier,name=name,x=round(frame.origin.x),y=round(top-frame.origin.y-frame.size.height),
                           width=round(frame.size.width),height=round(frame.size.height),primary=i==0))
    return result

def mac_online_display_ids():
    """Physical CoreGraphics monitor IDs, independent of AppKit Spaces.
    None means detection was inconclusive; never use that as a disconnect.
    """
    if sys.platform!='darwin':return None
    import ctypes as c
    try:
        cg=c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        get_online=cg.CGGetOnlineDisplayList
        get_online.argtypes=[c.c_uint32,c.POINTER(c.c_uint32),c.POINTER(c.c_uint32)]
        get_online.restype=c.c_int32
        displays=(c.c_uint32*64)();count=c.c_uint32()
        if get_online(64,displays,c.byref(count))!=0 or not 0<count.value<64:return None
        result=set()
        for display in displays[:count.value]:
            stable=mac_display_uuid(display)
            # If UUID resolution failed, absence of an assigned UUID cannot
            # be established safely.
            if not stable or stable==str(display):return None
            result.update(('mac:'+stable,'mac:'+str(display)))
        return result
    except Exception:return None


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

def resolve_live_outputs(assignments,active,screens,existing=()):
    """None means internal-only, not an unassigned manual window.

    Never move a disconnected output onto the operator's display. When a
    configured screen is missing and only the operator's display remains,
    don't open additional unassigned windows either. Ordinary manual
    output setups and already opened manual windows remain usable.
    """
    available={s['id'] for s in screens}
    missing=[n for n in active if assignments.get(n) and assignments[n] not in available]
    routed=resolve_outputs(assignments,[n for n in active if n not in missing],screens)
    if missing and len(screens)<=1:
        missing.extend(n for n in active if not assignments.get(n) and n not in existing)
    routed.update({n:None for n in missing})
    return routed

def live_output_notice(screens,assignments,monitor,offline=()):
    """Short operator-only warning, independent of the rendered slide.

    None means display detection failed or has not yet run. An empty list
    means detection succeeded but found no screens. Don't claim a screen is
    disconnected just because the OS query failed.
    """
    if screens is None:
        return 'Bildschirmausgabe nicht verfügbar' if offline else ''
    if not any(not screen['primary'] for screen in screens):
        return 'Kein externer Bildschirm verbunden'
    online={screen['id'] for screen in screens}
    if offline:
        missing={n for n in offline if assignments.get(n) and assignments[n] not in online}
        if monitor in missing:return 'Bildschirm nicht verbunden · nur intern'
        if missing:return 'Weitere Bildschirmausgabe fehlt'
        return 'Ausgabe noch nicht live · erneut live schalten'
    if assignments.get(monitor) and assignments[monitor] not in online:
        return 'Zugeordneter Bildschirm nicht verbunden'
    return ''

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
    def license_settings(self):
        import json, threading, queue, webbrowser
        from license_gate import STATE, request_license, save_license, license_summary, license_customer_label
        w=self.dialog_window('Lizenzverwaltung','Eigene Lizenz einsehen und zentral verwalten.',(820,740))
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        try:
            state=json.loads(STATE.read_text(encoding='utf-8'))
            key=state.get('key','');device=state.get('device','')
        except (OSError,ValueError,AttributeError):
            key=device=''
        ttk.Label(f,text='MEINE LIZENZ',style='DialogSection.TLabel').pack(anchor='w')
        # A palette-controlled label avoids native readonly Entry rendering issues on macOS.
        p=self.ui_palette
        value=tk.StringVar(master=w)
        entry=tk.Label(f,textvariable=value,bg=p['well'],fg=p['ink'],anchor='w',justify='left',
                       padx=12,pady=10,wraplength=620,highlightthickness=1,
                       highlightbackground=p['edge'],font=('TkFixedFont',11))
        entry.pack(fill='x',pady=8)
        entry.bind('<Configure>',lambda e:entry.configure(wraplength=max(80,e.width-26)))
        actions=ttk.Frame(f);actions.pack(fill='x')
        visible=tk.BooleanVar(master=w,value=False)
        def show_key():
            value.set((key if visible.get() else 'WS-••••-••••-••••-••••') if key else 'Kein Lizenzschlüssel gespeichert')
        show_key()
        ttk.Checkbutton(actions,text='Lizenzschlüssel anzeigen',variable=visible,command=show_key,state='normal' if key else 'disabled').pack(side='left')
        def copy_key():
            if key:
                w.clipboard_clear();w.clipboard_append(key)
        ttk.Button(actions,text='Kopieren',command=copy_key,state='normal' if key else 'disabled').pack(side='right')
        info=tk.StringVar(master=w,value='Noch nicht geprüft' if key else 'Keine lokale Lizenz vorhanden')
        ttk.Label(f,textvariable=info,wraplength=700,font=('TkDefaultFont',12,'bold')).pack(anchor='w',pady=(12,6))
        holder_card=tk.Frame(f,bg=p['well'],padx=12,pady=8)
        holder_card.pack(fill='x',pady=(0,4))
        tk.Label(holder_card,text='Lizenziert für',bg=p['well'],fg=p['muted'],anchor='w').pack(fill='x')
        holder=tk.StringVar(master=w,value='—')
        holder_label=tk.Label(holder_card,textvariable=holder,bg=p['well'],fg=p['ink'],font=('TkDefaultFont',14,'bold'),anchor='w',wraplength=620,justify='left')
        holder_label.pack(fill='x',pady=(3,0))
        holder_label.bind('<Configure>',lambda e:holder_label.configure(wraplength=max(80,e.width-4)),add='+')
        stats=ttk.Frame(f);stats.pack(fill='x',pady=8)
        fields={}
        for n,(field,label) in enumerate((('duration','Gültig bis / Restlaufzeit'),('used','Geräte benutzt'),('free','Geräte frei'))):
            card=tk.Frame(stats,bg=p['well'],padx=10,pady=10)
            card.grid(row=0,column=n,sticky='nsew',padx=3);stats.columnconfigure(n,weight=1)
            tk.Label(card,text=label,bg=p['well'],fg=p['muted'],anchor='w').pack(fill='x')
            fields[field]=tk.StringVar(master=w,value='—')
            tk.Label(card,textvariable=fields[field],bg=p['well'],fg=p['ink'],font=('TkDefaultFont',12,'bold'),wraplength=210,justify='left',anchor='w').pack(fill='x',pady=(4,0))
        controls=ttk.Frame(f);controls.pack(fill='x',pady=6)
        busy=[False];latest=[None]
        reasons={'active':'Lizenz aktiv · Dieses Gerät aktiviert','inactive':'Dieses Gerät ist nicht aktiviert','limit':'Gerätelimit erreicht','blocked':'Lizenz gesperrt','expired':'Lizenz abgelaufen','device_blocked':'Dieses Gerät wurde administrativ gesperrt','invalid':'Lizenz ungültig'}
        def buttons():
            current=latest[0] or {}
            check_button.configure(state='normal' if key and device and not busy[0] else 'disabled')
            active=current.get('device_active') is True
            toggle.configure(text='Lizenz freigeben' if active else 'Lizenz aktivieren')
            permitted=active or (current.get('reason')=='inactive' and current.get('free_devices',0)>0)
            toggle.configure(state='normal' if permitted and not busy[0] else 'disabled')
        def check(action='status'):
            if not key or not device or busy[0]:return
            busy[0]=True;buttons();info.set('Lizenzserver wird abgefragt …');holder.set('—')
            q=queue.Queue()
            def worker():
                try:q.put((True,request_license(key,device,action)))
                except Exception:q.put((False,None))
            def poll():
                try:ok,result=q.get_nowait()
                except queue.Empty:w.after(100,poll);return
                busy[0]=False
                if not ok:
                    latest[0]=None
                    info.set('Lizenzserver nicht erreichbar oder Antwort ungültig. Bitte erneut prüfen.')
                    for variable in fields.values():variable.set('—')
                    buttons();return
                latest[0]=result
                holder.set(license_customer_label(result))
                info.set(reasons.get(result.get('reason'),'Lizenzstatus unbekannt'))
                try:fields['duration'].set(license_summary(result))
                except (ValueError,TypeError):fields['duration'].set('Unbekannt')
                fields['used'].set(str(result['used_devices'])+' / '+str(result['max_devices']) if 'used_devices' in result else '—')
                fields['free'].set(str(result.get('free_devices','—')))
                if action=='activate' and result.get('valid'):
                    try:save_license(key,device)
                    except OSError:info.set('Aktiviert, aber lokaler Lizenzstatus konnte nicht gespeichert werden.')
                if action=='release' and not result.get('device_active') and result.get('reason')!='invalid':
                    # The app must stop using the released seat. Keep the key for next launch.
                    try:save_license(key,device,released=True)
                    except OSError:pass
                    self.stop_camera();self.stop_timer()
                    self.db.close();self.r.destroy();return
                buttons()
            threading.Thread(target=worker,daemon=True).start();w.after(100,poll)
        def change():
            if busy[0] or not latest[0]:return
            if latest[0].get('device_active'):
                if not mb.askyesno('Lizenz freigeben','Lizenz auf diesem Gerät freigeben? Der Geräteplatz wird frei. Worship Studio wird danach beendet. Deine Daten bleiben erhalten.',parent=w):return
                try:
                    self.autosave()
                    for n,(window,_) in self.windows.items():self.remember_manual_output_geometry(n,window)
                    self.prefs()
                    save_license(key,device,released=True)
                except OSError:
                    info.set('Daten konnten nicht gespeichert werden. Freigabe abgebrochen.');return
                check('release')
            else:check('activate')
        check_button=ttk.Button(controls,text='Lizenzstatus aktualisieren',command=check)
        check_button.pack(side='left')
        toggle=ttk.Button(controls,text='Lizenz aktivieren',command=change,style='Accent.TButton',state='disabled')
        toggle.pack(side='right')
        buttons()
        def close_dialog():
            if not busy[0]:w.destroy()
        w.protocol('WM_DELETE_WINDOW',close_dialog)
        ttk.Separator(f).pack(fill='x',pady=16)
        ttk.Label(f,text='ADMINISTRATION',style='DialogSection.TLabel').pack(anchor='w')
        ttk.Label(f,text='Zentrale Lizenz- und Geräteverwaltung im geschützten Supabase-Dashboard. Nur für berechtigte Projektadministratoren.',wraplength=650).pack(anchor='w',pady=8)
        base='https://supabase.com/dashboard/project/szghjglrdrykifxoxhnu/editor'
        ttk.Button(f,text='Lizenzverwaltung im Browser öffnen',command=lambda:webbrowser.open(base)).pack(anchor='w')
        ttk.Button(f,text='Schließen',command=close_dialog).pack(side='bottom',anchor='e')
        if key and device:w.after(100,check)

    def shortcut_settings(self):
        from shortcuts import ACTIONS, DEFAULTS, capture_shortcut, validate_shortcuts, install_shortcuts, shortcut_keycap
        description='Tasten und Tastenkombinationen frei festlegen.'
        if sys.platform=='win32' and any('Alt' in value.split(' + ') for value in self.shortcuts.values()):
            description+=' Falls Alt früher unbeabsichtigt erfasst wurde, die gewünschte Taste ohne Alt neu festlegen und speichern.'
        w=self.dialog_window('Tastenkürzel',description,(720,500))
        w.minsize(680,470)
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='PRÄSENTATIONSSTEUERUNG',style='DialogSection.TLabel').pack(anchor='w',pady=(0,8))
        variables={};buttons={};listening=[None]
        error=tk.StringVar(master=w)
        hint=tk.StringVar(master=w,value='„Taste festlegen“ anklicken und die gewünschte Taste oder Kombination drücken.')
        def stop():
            key=listening[0];listening[0]=None
            if key is not None:buttons[key].configure(text='Taste festlegen …')
            hint.set('„Taste festlegen“ anklicken und die gewünschte Taste oder Kombination drücken.')
        def begin(key):
            stop();error.set('');listening[0]=key
            buttons[key].configure(text='Taste drücken …')
            buttons[key].focus_set()
            hint.set('Jetzt gewünschte Tastenkombination drücken. Escape bricht die Eingabe ab.')
        def capture(event,key):
            if listening[0]!=key:return
            if event.keysym=='Escape':stop();return 'break'
            try:value=capture_shortcut(event)
            except ValueError as exc:error.set(str(exc));return 'break'
            if value is not None:
                variables[key].set(value);stop();error.set('')
            return 'break'
        def clear(key):
            stop();variables[key].set('Nicht belegt');error.set('')
        # One shared grid guarantees identical column boundaries for all
        # action labels and keycaps, even when the window is resized.
        table=ttk.Frame(f);table.pack(fill='x')
        table.columnconfigure(0,weight=1)
        table.columnconfigure(1,minsize=184)
        p=self.ui_palette
        for index,(key,label,default) in enumerate(ACTIONS):
            row=index*2
            ttk.Label(table,text=label).grid(row=row,column=0,sticky='w',padx=(4,14),pady=8)
            value=tk.StringVar(master=w,value=self.shortcuts[key]);variables[key]=value
            displayed=tk.StringVar(master=w,value=shortcut_keycap(value.get()))
            cap=tk.Label(table,textvariable=displayed,anchor='center',justify='center',
                         font=('TkDefaultFont',12,'bold'),wraplength=164,padx=8,pady=8,
                         bg=p['well'],fg=p['muted'] if value.get()=='Nicht belegt' else p['ink'],
                         highlightthickness=1,highlightbackground=p['edge'],highlightcolor=p['edge'])
            cap.grid(row=row,column=1,sticky='ew',pady=5)
            def update_cap(*args,value=value,displayed=displayed,cap=cap):
                displayed.set(shortcut_keycap(value.get()))
                cap.configure(fg=p['muted'] if value.get()=='Nicht belegt' else p['ink'])
            value.trace_add('write',update_cap)
            button=ttk.Button(table,text='Taste festlegen …',width=17,command=lambda k=key:begin(k))
            button.grid(row=row,column=2,sticky='ew',padx=(12,6),pady=5);buttons[key]=button
            button.bind('<KeyPress>',lambda e,k=key:capture(e,k))
            button.bind('<FocusOut>',lambda e,k=key:stop() if listening[0]==k else None)
            ttk.Button(table,text='Löschen',width=9,command=lambda k=key:clear(k)).grid(row=row,column=3,sticky='ew',pady=5)
            if index<len(ACTIONS)-1:ttk.Separator(table).grid(row=row+1,column=0,columnspan=4,sticky='ew',pady=2)
        ttk.Label(f,textvariable=hint,wraplength=630,style='DialogMuted.TLabel').pack(anchor='w',pady=(12,5))
        ttk.Label(f,text='Einzeltasten oder Kombinationen mit Strg, Cmd, Alt und Umschalt. Kürzel gelten nur im Hauptfenster außerhalb von Texteingaben. Systemkürzel, Öffnen, Speichern, Rückgängig, Beenden, F11 und der Notfall-Shortcut bleiben reserviert.',wraplength=630,style='DialogMuted.TLabel').pack(anchor='w',pady=(0,8))
        ttk.Label(f,textvariable=error,foreground=self.ui_palette['red'],wraplength=630).pack(anchor='w')
        def reset():
            stop()
            for key,default in DEFAULTS.items():variables[key].set(default)
            error.set('')
        def save():
            stop();old=self.shortcuts
            try:
                self.shortcuts=validate_shortcuts({key:v.get() for key,v in variables.items()})
                self.prefs()
            except Exception as exc:
                self.shortcuts=old;error.set(str(exc));return
            install_shortcuts(self);self.status.set('Tastenkürzel gespeichert');w.destroy()
        bottom=ttk.Frame(f);bottom.pack(side='bottom',fill='x')
        ttk.Button(bottom,text='Standard wiederherstellen',command=reset).pack(side='left')
        ttk.Button(bottom,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(bottom,text='Speichern',style='Accent.TButton',command=save).pack(side='right')

    def software_settings(self):
        from churchtools_weekly import calendar_settings_dialog
        from developer_features import developer_settings_dialog
        from temporary_storage import retention_dialog as open_retention
        from plan_color_dialog import open_plan_color_dialog
        from workspace_style import draw_toolbar_icon
        w=self.dialog_window('Einstellungen','Worship Studio an deinen Arbeitsplatz anpassen.',(880,650))
        w.minsize(680,480)
        p=self.ui_palette
        bg=p['panel'];surface=p['well'];ink=p['ink'];muted=p['muted'];edge=p['edge']
        groups=[
            ('Allgemein',[
                ('◐','Oberfläche','Helles oder dunkles Design auswählen.',self.switch_appearance),
                ('palette','Ablaufplan-Farben','Farben der Ablaufpositionen für helle und dunkle Ansicht anpassen.',lambda:open_plan_color_dialog(self,w)),
                ('folder','Temporäre Dateien','Aufbewahrungsdauer für automatische Sicherungen und Medien festlegen.',lambda:open_retention(self,w))]),
            ('Präsentation',[
                ('▣','Bildschirme / Beamer','Displays erkennen und Ausgaben zuordnen.',self.settings),
                ('screen_layout','Bildschirmlayout','Uhrzeit je Ausgabe konfigurieren.',self.output_layout_settings),
                ('Aa','Präsentationsdesign','Schriften und Farben der Präsentation.',self.design),
                ('palette','Vorlagen verwalten','Gestaltung, Schriftgrößen und wiederverwendbare Inhalte für Vorlagen festlegen.',lambda:self.manage_templates(parent=w)),
                ('▣','Folienschaltung','Ein-Klick- oder Doppelklick-Liveschaltung festlegen.',lambda:self.slide_switch_settings(w)),
                ('keyboard','Tastenkürzel','Weiter, zurück, live anzeigen und Ausgaben ausblenden.',self.shortcut_settings)]),
            ('Lieder',[
                ('Aa','Lieddarstellung und nächste Folie','Überschriften, Schriftgrößen, Liedtext, CCLI und Vorschau je Ausgabe gestalten.',self.song_settings_dialog),
                ('section_colors','Abschnittsfarben','Farbige Markierungen für Verse und Refrains.',self.section_color_settings),
                ('♫','Liedbibliothek','Lokalen Liederordner verknüpfen und Lieder verwalten.',self.library)]),
            ('Bibliothek',[
                ('book','Bibelmodule','Übersetzungen importieren und Standardbibel wählen.',self.modules),
                ('Aa','Bibel-Darstellung','Schrift, Ausrichtung und Farben für Bibelverse.',self.bible_font_settings)]),
            ('Verbindungen',[
                ('↔','ChurchTools','Gemeinde verbinden und Login-Token verwalten.',self.churchtools_settings),
                ('⇩','ChurchTools-Import','Bibelstellen, Standardübersetzung, Event-Anhänge und Wochenplan festlegen.',lambda:self.churchtools_import_settings(w)),
                ('calendar','Wochenplan – Kalenderimport','ChurchTools-Kalender für den automatischen Wochenplan auswählen (ohne Geburtstage).',lambda:calendar_settings_dialog(self,w))]),
            ('Lizenz & Info',[
                ('✓','Lizenzverwaltung','Lizenzschlüssel und Status einsehen.',self.license_settings),
                ('ⓘ','Über Worship Studio','Versionsinformationen anzeigen.',self.about),
                ('⚙','Entwicklermodus','Experimentelle KI-Module einzeln aktivieren.',lambda:developer_settings_dialog(self,w))])]
        footer=ttk.Frame(w,padding=(16,8));footer.pack(side='bottom',fill='x')
        ttk.Button(footer,text='Schließen',style='Accent.TButton',command=w.destroy).pack(side='right')
        outer=ttk.Frame(w,padding=16);outer.pack(fill='both',expand=True)
        nav=tk.Frame(outer,bg=surface,padx=10,pady=12);nav.pack(side='left',fill='y',padx=(0,16))
        main=ttk.Frame(outer);main.pack(side='left',fill='both',expand=True)
        query=tk.StringVar(master=w)
        ttk.Label(main,text='Einstellungen suchen',style='DialogMuted.TLabel').pack(anchor='w')
        ttk.Entry(main,textvariable=query).pack(fill='x',pady=(4,14))
        heading=tk.StringVar(master=w)
        ttk.Label(main,textvariable=heading,font=('TkDefaultFont',18,'bold')).pack(anchor='w',pady=(0,10))
        holder=ttk.Frame(main);holder.pack(fill='both',expand=True)
        canvas=tk.Canvas(holder,bg=bg,highlightthickness=0)
        scroll=ttk.Scrollbar(holder,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        content=tk.Frame(canvas,bg=bg)
        window=canvas.create_window((0,0),window=content,anchor='nw')
        content.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda event:canvas.itemconfigure(window,width=event.width))
        current=['Allgemein'];buttons={}
        def wheel(event):
            if event.delta:canvas.yview_scroll(-1 if event.delta>0 else 1,'units')
            return 'break'
        def render(*args):
            p=self.ui_palette
            bg=p['panel'];surface=p['well'];ink=p['ink'];muted=p['muted'];edge=p['edge'];accent=p['active']
            nav.configure(bg=surface);nav_label.configure(bg=surface,fg=muted)
            canvas.configure(bg=bg);content.configure(bg=bg)
            for child in content.winfo_children():child.destroy()
            term=query.get().strip().casefold()
            heading.set('Suchergebnisse' if term else current[0])
            for name,b in buttons.items():
                selected=name==current[0] and not term
                b.configure(bg=accent if selected else surface,fg='#ffffff' if selected else ink,highlightbackground=surface,highlightcolor=p['accent'],font=('TkDefaultFont',11,'bold' if selected else 'normal'))
            count=0
            for category,items in groups:
                if not term and category!=current[0]:continue
                for symbol,title,desc,fn in items:
                    if term and term not in (category+' '+title+' '+desc).casefold():continue
                    count+=1
                    card=tk.Frame(content,bg=surface,highlightthickness=1,highlightbackground=edge,padx=12,pady=12,cursor='hand2')
                    card.pack(fill='x',pady=(0,10))
                    if symbol in ('calendar','book','keyboard','palette','folder','screen_layout','section_colors'):
                        icon=tk.Canvas(card,bg=surface,highlightthickness=0,width=44,height=32)
                        draw_toolbar_icon(icon,symbol,22,16,ink,size=30 if symbol in ('keyboard','screen_layout') else 24)
                    else:
                        icon=tk.Label(card,text=symbol,bg=surface,fg=ink,font=('TkDefaultFont',20,'bold'),width=3)
                    icon.pack(side='left',padx=(0,10))
                    arrow=tk.Label(card,text='›',bg=surface,fg=muted,font=('TkDefaultFont',22));arrow.pack(side='right')
                    words=tk.Frame(card,bg=surface);words.pack(side='left',fill='both',expand=True)
                    name=tk.Label(words,text=title,bg=surface,fg=ink,font=('TkDefaultFont',14,'bold'),anchor='w');name.pack(fill='x')
                    detail=tk.Label(words,text=desc,bg=surface,fg=muted,anchor='w',justify='left',wraplength=350);detail.pack(fill='x',pady=(4,0))
                    for widget in (card,icon,arrow,words,name,detail):
                        widget.bind('<Button-1>',lambda event,fn=fn:self.guarded(fn))
                        widget.bind('<MouseWheel>',wheel)
                    card.configure(takefocus=True)
                    card.bind('<Return>',lambda event,fn=fn:self.guarded(fn))
                    card.bind('<space>',lambda event,fn=fn:self.guarded(fn))
            if not count:tk.Label(content,text='Keine passenden Einstellungen gefunden.',bg=bg,fg=muted).pack(anchor='w',pady=12)
            canvas.yview_moveto(0)
        def select(name):
            current[0]=name
            if query.get():query.set('')
            else:render()
        nav_label=tk.Label(nav,text='KATEGORIEN',bg=surface,fg=muted,font=('TkDefaultFont',10,'bold'));nav_label.pack(anchor='w',padx=8,pady=(0,12))
        for category,_ in groups:
            b=tk.Label(nav,text=category,anchor='w',relief='flat',borderwidth=0,padx=12,pady=10,width=17,highlightthickness=1,highlightbackground=surface,highlightcolor=self.ui_palette['accent'],bg=surface,fg=ink,cursor='hand2',takefocus=True,font=('TkDefaultFont',11))
            def choose_category(event,name=category):
                event.widget.focus_set();select(name);return 'break'
            b.bind('<Button-1>',choose_category);b.bind('<Return>',choose_category);b.bind('<space>',choose_category)
            b.pack(fill='x',pady=3);buttons[category]=b
        canvas.bind('<MouseWheel>',wheel)
        query.trace_add('write',render)
        def refresh_settings_palette():
            position=canvas.yview()[0]
            render()
            canvas.update_idletasks()
            canvas.yview_moveto(position)
        w._refresh_settings_palette=refresh_settings_palette
        render()

    def output_layout_settings(self):
        from output_layouts import open_clock_layout_dialog
        open_clock_layout_dialog(self)

    def display_settings(self):
        import copy
        w=self.dialog_window('Bildschirme / Ausgaben','Bildschirme zuordnen und die Präsentationsausgabe einstellen.',(780,650))
        w.minsize(700,610)
        f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
        profiles=copy.deepcopy(self.output_profiles)
        assignments=dict(self.cfg.get('display_assignments',{}))
        # Preserve the legacy per-output fallback; edit song headings only under Lied-Einstellungen.
        headers={n:v.get() for n,v in self.headers.items()}
        coords={n:v.get() for n,v in self.geometry.items()}
        screens=[];screen_ids=[];current=[None];info=tk.StringVar(master=w)
        from output_ownership import output_control
        ownership={k:tk.BooleanVar(master=w,value=v) for k,v in output_control(self.cfg).items()}
        # Reserve the footer and global controls before the expanding output list.
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(22,0))
        ttk.Separator(footer).pack(fill='x',pady=(0,12))
        buttons=ttk.Frame(footer);buttons.pack(fill='x')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Speichern',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')
        controls=ttk.Frame(f);controls.pack(side='bottom',fill='x',pady=(12,0))
        title=ttk.Frame(controls);title.pack(fill='x',pady=(0,9))
        ttk.Label(title,text='AUSGABESTEUERUNG',style='DialogSection.TLabel').pack(side='left')
        ttk.Label(title,text='Gilt für alle Ausgaben',style='DialogMuted.TLabel').pack(side='right')
        groups=ttk.Frame(controls);groups.pack(fill='x')
        for column,(heading,options) in enumerate((
                ('Beim Programmstart',(
                    ('startup_open','Zugeordnete Ausgaben öffnen'),
                    ('startup_black','Ausgaben schwarz starten'))),
                ('Während der Präsentation',(
                    ('topmost','Ausgaben im Vordergrund halten'),
                    ('keep_minimized','Beim Minimieren sichtbar lassen'))))):
            groups.columnconfigure(column,weight=1,uniform='output_controls')
            group=ttk.LabelFrame(groups,text=heading,style='SettingsGroup.TLabelframe',padding=(10,7))
            group.grid(row=0,column=column,sticky='nsew',padx=(0,6) if column==0 else (6,0))
            for key,label in options:
                ttk.Checkbutton(group,text=label,variable=ownership[key]).pack(anchor='w')
            if column==0:
                ttk.Label(group,text='Eine aktivierte Uhr bleibt sichtbar.',style='DialogMuted.TLabel').pack(anchor='w',padx=(22,0),pady=(2,0))
        top=ttk.Frame(f);top.pack(fill='x',pady=(0,8))
        ttk.Label(top,textvariable=info,style='DialogMuted.TLabel',wraplength=360,justify='left').pack(side='left')
        ttk.Button(top,text='Bildschirme aktualisieren',command=lambda:refresh_screens()).pack(side='right')
        body=ttk.Frame(f);body.pack(fill='x')
        left=ttk.LabelFrame(body,text='Ausgaben',style='SettingsGroup.TLabelframe',padding=(10,8));left.pack(side='left',anchor='n',padx=(0,12))
        list_panel=ttk.Frame(left);list_panel.pack(fill='x')
        tree=ttk.Treeview(list_panel,show='tree',selectmode='browse',height=min(6,max(2,len(profiles))))
        tree.column('#0',width=192,minwidth=150,stretch=True)
        scrollbar=ttk.Scrollbar(list_panel,orient='vertical',command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side='left',fill='x',expand=True)
        def resize_output_list():
            # Only reserve space for actual entries. Keep larger setups scrollable.
            tree.configure(height=min(6,max(2,len(profiles))))
            if len(profiles)>6:scrollbar.pack(side='right',fill='y',before=tree)
            else:scrollbar.pack_forget()
        def open_saved():
            n=current[0]
            if n not in self.targets:raise ValueError('Bitte die neue Ausgabe zuerst speichern.')
            self.window(n)
        ttk.Button(left,text='Gespeicherte Ausgabe öffnen',command=lambda:self.guarded(open_saved)).pack(fill='x',pady=(8,3))
        ttk.Button(left,text='+ Ausgabe hinzufügen',command=lambda:self.guarded(add_output)).pack(fill='x',pady=(0,3))
        ttk.Button(left,text='Ausgabe entfernen',style='Danger.TButton',command=lambda:self.guarded(remove_output)).pack(fill='x')
        right=ttk.LabelFrame(body,text='Ausgewählte Ausgabe',style='SettingsGroup.TLabelframe',padding=(12,8));right.pack(side='left',fill='x',expand=True,anchor='n')
        name=tk.StringVar(master=w);default=tk.BooleanVar(master=w);geometry=tk.StringVar(master=w);background=tk.StringVar(master=w)
        field_width=36
        ttk.Label(right,text='Anzeigename',style='SettingsField.TLabel').pack(anchor='w')
        ttk.Entry(right,textvariable=name,width=field_width).pack(anchor='w',pady=(3,8))
        ttk.Label(right,text='Zugeordneter Bildschirm',style='SettingsField.TLabel').pack(anchor='w')
        combo=ttk.Combobox(right,state='readonly',width=field_width);combo.pack(anchor='w',pady=(3,2))
        screen_detail=ttk.Label(right,style='DialogMuted.TLabel',wraplength=330,justify='left')
        manual=ttk.Frame(right)
        ttk.Label(manual,text='Manuelle Fensterposition',style='SettingsField.TLabel').pack(anchor='w',pady=(4,3))
        ttk.Entry(manual,textvariable=geometry,width=22).pack(anchor='w')
        default_check=ttk.Checkbutton(right,text='Standardmäßig für neue Positionen verwenden',variable=default)
        default_check.pack(anchor='w',pady=(4,5))
        ttk.Label(right,text='Hintergrund für Textfolien',style='SettingsField.TLabel').pack(anchor='w')
        ttk.Combobox(right,textvariable=background,values=list(BACKGROUND_MODES.values()),state='readonly',width=field_width).pack(anchor='w',pady=(3,3))
        ttk.Label(right,text='Randlos füllt die Ausgabe. Nur Schrift blendet dekorative Hintergründe aus. Bilder, Videos und PowerPoint bleiben unverändert.',style='DialogMuted.TLabel',wraplength=330,justify='left').pack(anchor='w')
        def update_manual_position(event=None):
            # The first combobox entry is the explicit manual window mode.
            # Disconnected but assigned screens have their own nonzero entry.
            index=combo.current()
            if index==0:manual.pack(anchor='w',before=default_check)
            else:manual.pack_forget()
            # Preserve the complete identifier even if the bounded combobox
            # cannot display a long physical monitor name in its entirety.
            if 0<index<=len(screens):
                screen_detail.configure(text=display_label(screens[index-1]))
                screen_detail.pack(anchor='w',before=default_check,pady=(0,3))
            else:screen_detail.pack_forget()
        combo.bind('<<ComboboxSelected>>',update_manual_position)
        def profile(identifier):
            return next(p for p in profiles if p['id']==identifier)
        def flush():
            n=current[0]
            if n is None:return
            p=profile(n);p.update(name=name.get(),default=default.get(),background_mode=next((k for k,v in BACKGROUND_MODES.items() if v==background.get()),'standard'))
            coords[n]=geometry.get()
            i=combo.current()
            if 0<=i<len(screen_ids):assignments[n]=screen_ids[i]
            if tree.exists(n):tree.item(n,text=p['name'] or '(Unbenannt)')
        def set_combo(n):
            values=['Manuell / separates Fenster']+[display_label(s) for s in screens]
            screen_ids[:]=['']+[s['id'] for s in screens]
            selected=assignments.get(n,'')
            if selected not in screen_ids:
                screen_ids.append(selected);values.append('Nicht verbunden · gespeichert')
            combo.configure(values=values);combo.current(screen_ids.index(selected))
            update_manual_position()
        def load(n):
            current[0]=n;p=profile(n)
            name.set(p['name']);default.set(p['default']);geometry.set(coords.get(n,'960x540+0+0'));background.set(BACKGROUND_MODES.get(p.get('background_mode'),BACKGROUND_MODES['standard']));set_combo(n)
        def choose(e=None):
            sel=tree.selection()
            if sel and sel[0]!=current[0]:
                flush();load(sel[0])
        def refresh_screens():
            flush()
            try:
                screens[:]=list_displays();info.set(f'{len(screens)} Bildschirm(e) erkannt.')
            except Exception as e:screens.clear();info.set('Erkennung nicht verfügbar: '+str(e))
            if current[0]:set_combo(current[0])
        def add_output():
            flush()
            label=self.dialog_input('Ausgabe hinzufügen','Name der neuen Ausgabe',parent=w)
            if not label:return
            p=new_output(label);validate_outputs(profiles+[p]);profiles.append(p)
            n=p['id'];tree.insert('','end',iid=n,text=p['name']);resize_output_list();tree.selection_set(n);tree.see(n);load(n)
        def remove_output():
            if len(profiles)<=1:raise ValueError('Mindestens eine Ausgabe muss vorhanden sein.')
            n=current[0]
            if n is None:return
            if n in self.windows and self.windows[n][0].winfo_exists():raise ValueError('Bitte zuerst das Ausgabefenster schließen (Escape schließt das Ausgabefenster).')
            flush()
            if not mb.askyesno('Ausgabe entfernen',f'„{profile(n)["name"]}“ entfernen? Individuelle Ablaufzuordnungen zu dieser Ausgabe werden nicht auf andere Bildschirme umgeleitet.',parent=w):return
            profiles.remove(profile(n));assignments.pop(n,None);headers.pop(n,None);coords.pop(n,None)
            current[0]=None;tree.delete(n);resize_output_list();n=profiles[0]['id'];tree.selection_set(n);tree.see(n);load(n)
        def save():
            flush();clean=validate_outputs(profiles)
            active_ids={p['id'] for p in clean}
            for n,(window,_) in self.windows.items():
                if n not in active_ids and window.winfo_exists():raise ValueError('Bitte zuerst nicht mehr benötigte Ausgabefenster schließen.')
            mapped={n:assignments.get(n,'') for n in active_ids}
            used=[v for v in mapped.values() if v]
            if len(used)!=len(set(used)):raise ValueError('Bitte jeder Ausgabe einen eigenen Bildschirm zuordnen.')
            if any(s['primary'] and s['id'] in used for s in screens):
                if not mb.askyesno('Hauptbildschirm','Der Hauptbildschirm ist einer Ausgabe zugeordnet. Die Bedienoberfläche kann dadurch verdeckt werden. Fortfahren?',parent=w):return
            self.cfg['display_assignments']=mapped
            self.cfg['output_control']={key:var.get() for key,var in ownership.items()}
            self.configure_outputs(clean,headers,coords)
            self.prefs();self.apply_output_control()
            self.status.set('Ausgaben gespeichert · Live-Ausgabe unverändert');w.destroy()
        for p in profiles:tree.insert('','end',iid=p['id'],text=p['name'])
        resize_output_list();tree.bind('<<TreeviewSelect>>',choose);tree.selection_set(profiles[0]['id']);load(profiles[0]['id']);refresh_screens()

    def output_picker(self,row):
        if not any(r is row for r in self.rows):return
        w=self.dialog_window('Anzeige auf …',row.get('title',''),(560,520))
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        profiles=list(self.output_profiles)
        chosen=set(selected_outputs(row,profiles))
        variables={p['id']:tk.BooleanVar(master=w,value=p['id'] in chosen) for p in profiles}
        all_var=tk.BooleanVar(master=w,value=all(v.get() for v in variables.values()))
        def update_all():all_var.set(all(v.get() for v in variables.values()))
        def toggle_all():
            for v in variables.values():v.set(all_var.get())
        ttk.Checkbutton(f,text='Alle Ausgaben',variable=all_var,command=toggle_all).pack(anchor='w',pady=5)
        ttk.Separator(f).pack(fill='x',pady=5)
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        canvas=tk.Canvas(holder,bg=self.ui_palette['panel'],highlightthickness=0,height=200)
        bar=ttk.Scrollbar(holder,command=canvas.yview);bar.pack(side='right',fill='y')
        canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=bar.set)
        options=ttk.Frame(canvas);item=canvas.create_window(0,0,anchor='nw',window=options)
        options.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(item,width=e.width))
        for p in profiles:
            ttk.Checkbutton(options,text=p['name'],variable=variables[p['id']],command=update_all).pack(anchor='w',pady=4)
        ttk.Label(f,text='Die laufende Ausgabe bleibt unverändert. Die Auswahl gilt ab der nächsten Live-Ausgabe.',style='DialogMuted.TLabel',wraplength=490).pack(anchor='w',pady=8)
        buttons=ttk.Frame(f);buttons.pack(fill='x')
        def save():
            self.set_row_outputs(row,[n for n,v in variables.items() if v.get()]);w.destroy()
        def defaults():
            self.set_row_outputs(row,None);w.destroy()
        ttk.Button(buttons,text='Standard verwenden',command=lambda:self.guarded(defaults)).pack(side='left')
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=4)
        ttk.Button(buttons,text='Übernehmen',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')
