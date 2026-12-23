"""Capture only the owned Windows slideshow client; never the desktop."""
import threading
from queue import Queue, Empty, Full


def capture_window(hwnd):
    import ctypes as c
    from ctypes import wintypes as t
    from PIL import Image
    u=c.WinDLL('user32',use_last_error=True)
    g=c.WinDLL('gdi32',use_last_error=True)
    H=t.HANDLE
    def api(dll,name,args,result):
        fn=getattr(dll,name);fn.argtypes=args;fn.restype=result
        return fn
    rect=t.RECT()
    if not api(u,'IsWindowVisible',[H],t.BOOL)(hwnd):return None
    if not api(u,'GetClientRect',[H,c.POINTER(t.RECT)],t.BOOL)(hwnd,c.byref(rect)):return None
    w,h=rect.right,rect.bottom
    if not (0<w<=8192 and 0<h<=8192):return None
    dc=api(u,'GetDC',[H],H)(hwnd)
    if not dc:return None
    mem=bitmap=old=None
    class Header(c.Structure):
        _fields_=[('size',t.DWORD),('width',t.LONG),('height',t.LONG),
                  ('planes',t.WORD),('bits',t.WORD),('compression',t.DWORD),
                  ('image_size',t.DWORD),('xppm',t.LONG),('yppm',t.LONG),
                  ('used',t.DWORD),('important',t.DWORD)]
    try:
        mem=api(g,'CreateCompatibleDC',[H],H)(dc)
        if not mem:return None
        bitmap=api(g,'CreateCompatibleBitmap',[H,c.c_int,c.c_int],H)(dc,w,h)
        if not bitmap:return None
        select=api(g,'SelectObject',[H,H],H)
        old=select(mem,bitmap)
        if not old or old==c.c_void_p(-1).value:return None
        if not api(u,'PrintWindow',[H,H,t.UINT],t.BOOL)(hwnd,mem,3):return None
        select(mem,old);old=None
        header=Header(c.sizeof(Header),w,-h,1,32,0,0,0,0,0,0)
        data=c.create_string_buffer(w*h*4)
        lines=api(g,'GetDIBits',[H,H,t.UINT,t.UINT,c.c_void_p,c.c_void_p,t.UINT],c.c_int)(mem,bitmap,0,h,data,c.byref(header),0)
        if lines!=h:return None
        image=Image.frombytes('RGB',(w,h),data.raw,'raw','BGRX')
        image.thumbnail((1920,1080))
        return image
    finally:
        if old and old!=c.c_void_p(-1).value:select(mem,old)
        if bitmap:api(g,'DeleteObject',[H],t.BOOL)(bitmap)
        if mem:api(g,'DeleteDC',[H],t.BOOL)(mem)
        api(u,'ReleaseDC',[H,H],c.c_int)(hwnd,dc)


class NativeMirror:
    def __init__(self,hwnd,capture=capture_window):
        self.hwnd=hwnd
        self.frames=Queue(maxsize=1)
        self.closed=threading.Event()
        def run():
            while not self.closed.is_set():
                try:frame=capture(hwnd)
                except Exception:frame=None
                if self.closed.is_set():break
                try:self.frames.get_nowait()
                except Empty:pass
                try:self.frames.put_nowait(frame)
                except Full:pass
                self.closed.wait(.1)
        threading.Thread(target=run,daemon=True,name='worship-pp-mirror').start()
    def stop(self):self.closed.set()
