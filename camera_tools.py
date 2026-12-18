"""Enumerate OS video devices without opening a capture stream."""
import copy
import sys
import queue
import threading
import tkinter as tk
from tkinter import ttk

CAMERA_FRAME_INTERVAL_MS=1000/30

def camera_poll_delay(elapsed_ms,has_frame):
    """Keep up to 30 FPS including rendering time; poll promptly when idle."""
    return max(1,round(CAMERA_FRAME_INTERVAL_MS-elapsed_ms)) if has_frame else 8

def configure_camera_capture(cap,cv2,source):
    """Prefer a short capture queue and 30 FPS where the driver allows it.

    Keep the camera's native resolution and leave network stream FPS alone.
    Unsupported properties must never prevent an otherwise working capture.
    """
    def request(prop,value):
        try:cap.set(getattr(cv2,prop),value)
        except Exception:pass
    request('CAP_PROP_BUFFERSIZE',1)
    if isinstance(source,int):
        request('CAP_PROP_FPS',30)

def fit_camera_frame(image,size):
    """Fast aspect-preserving downscaling, without copying full-size frames."""
    from PIL import Image,ImageOps
    if image.width<=size[0] and image.height<=size[1]:return image
    return ImageOps.contain(image,size,Image.Resampling.BILINEAR)

def list_cameras():
    import cv2
    from cv2_enumerate_cameras import enumerate_cameras
    backend=cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_AVFOUNDATION if sys.platform=='darwin' else cv2.CAP_V4L2
    return [{'index':int(c.index),'backend':int(c.backend),'name':str(c.name),'path':str(getattr(c,'path',None) or '')} for c in enumerate_cameras(backend)]

def camera_source(device, devices=None):
    if not isinstance(device,dict):return device,None
    devices=list_cameras() if devices is None else devices
    path=device.get('path')
    matches=[c for c in devices if c['backend']==device['backend'] and
             (c['path']==path if path else c['name']==device['name'])]
    if len(matches)!=1:raise ValueError('Kamera nicht eindeutig verfügbar: '+device['name']+'. Bitte erneut auswählen.')
    return matches[0]['index'],matches[0]['backend']

class CameraTools:
    def camera_dialog(self,row=None):
        w=self.dialog_window('Live-Kamera auswählen','Angeschlossene Kameras aus der System-Geräteliste auswählen.',(720,460))
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        ttk.Label(f,text='VERFÜGBARE KAMERAS',style='DialogSection.TLabel').pack(anchor='w')
        choice=tk.StringVar(master=w);info=tk.StringVar(master=w)
        combo=ttk.Combobox(f,textvariable=choice,state='readonly');combo.pack(fill='x',pady=(6,10))
        ttk.Label(f,textvariable=info,style='DialogMuted.TLabel',wraplength=620).pack(anchor='w')
        devices=[];results=queue.Queue();generation=[0]
        def refresh():
            generation[0]+=1;g=generation[0];choice.set('');devices.clear();combo.configure(values=[]);add.state(['disabled'])
            info.set('Systemgeräte werden gesucht …')
            def worker():
                try:results.put((g,list_cameras(),None))
                except Exception as e:results.put((g,[],str(e)))
            threading.Thread(target=worker,daemon=True).start()
            def poll():
                if g!=generation[0] or not w.winfo_exists():return
                try:
                    while True:
                        n,found,error=results.get_nowait()
                        if n!=generation[0]:continue
                        devices[:]=found
                        combo.configure(values=[f"{c['name']}  ·  Gerät {c['index']}" for c in devices])
                        if devices:
                            previous=row.get('device') if row else None
                            i=next((i for i,c in enumerate(devices) if isinstance(previous,dict) and c['path'] and c['path']==previous.get('path')),0)
                            combo.current(i);add.state(['!disabled'])
                        info.set(('Geräte erkannt: '+str(len(devices))+'. Die Kamera wird erst bei Live-Ausgabe geöffnet.') if devices else ('Gerätesuche fehlgeschlagen: '+error if error else 'Keine Kamera gefunden. Verbindung und Systemberechtigungen prüfen.'))
                        return
                except queue.Empty:
                    if g==generation[0] and w.winfo_exists():w.after(100,poll)
            w.after(100,poll)
        ttk.Button(f,text='Geräteliste aktualisieren',command=refresh).pack(anchor='w',pady=8)
        ttk.Separator(f).pack(fill='x',pady=12)
        ttk.Label(f,text='ALTERNATIVE: NETZWERKKAMERA',style='DialogSection.TLabel').pack(anchor='w')
        rtsp=tk.StringVar(master=w,value=row['device'] if row and isinstance(row.get('device'),str) else '')
        ttk.Entry(f,textvariable=rtsp).pack(fill='x',pady=6)
        ttk.Label(f,text='Optional RTSP-Adresse eintragen. Nur verwenden, wenn du eine Netzwerkkamera nutzt.',style='DialogMuted.TLabel',wraplength=620).pack(anchor='w')
        def commit(device,name):
            value=dict(row or {},kind='camera',title='Live-Kamera · '+name,device=device)
            if row is None:self.append(value)
            else:
                i=next(i for i,r in enumerate(self.rows) if r is row)
                self.record_undo('Kamera geändert: '+row.get('title',''));self.rows[i]=value;self.refresh(i)
            w.destroy()
        def local():
            i=combo.current()
            if 0<=i<len(devices):commit(devices[i],devices[i]['name'])
        def network():
            url=rtsp.get().strip()
            if not url.lower().startswith(('rtsp://','rtsps://')):raise ValueError('Bitte eine RTSP-Adresse eingeben.')
            commit(url,'Netzwerk')
        ttk.Button(f,text='Netzwerkkamera übernehmen',command=lambda:self.guarded(network)).pack(anchor='w',pady=4)
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        add=ttk.Button(buttons,text='Kamera übernehmen',style='Accent.TButton',command=lambda:self.guarded(local),state='disabled');add.pack(side='right')
        refresh()
