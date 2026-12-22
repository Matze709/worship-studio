"""Position floating menus inside the clicked monitor's usable desktop area."""
import sys
import tkinter as tk


def context_anchor(event,widget):
    x=getattr(event,'x_root',None);y=getattr(event,'y_root',None)
    # Negative desktop coordinates are real coordinates on secondary screens.
    if getattr(event,'type',None)==tk.EventType.KeyPress or x is None or y is None:
        return widget.winfo_rootx()+20,widget.winfo_rooty()+20
    return int(x),int(y)


def windows_work_area(x,y):
    import ctypes as c
    from ctypes import wintypes as t
    user=c.WinDLL('user32',use_last_error=True)
    class INFO(c.Structure):
        _fields_=[('cbSize',t.DWORD),('rcMonitor',t.RECT),('rcWork',t.RECT),('dwFlags',t.DWORD)]
    user.MonitorFromPoint.argtypes=[t.POINT,t.DWORD]
    user.MonitorFromPoint.restype=t.HANDLE
    user.GetMonitorInfoW.argtypes=[t.HANDLE,c.POINTER(INFO)]
    user.GetMonitorInfoW.restype=t.BOOL
    handle=user.MonitorFromPoint(t.POINT(x,y),2) # nearest monitor
    info=INFO();info.cbSize=c.sizeof(info)
    if not handle or not user.GetMonitorInfoW(handle,c.byref(info)):
        raise OSError('Monitor-Arbeitsbereich nicht verfügbar.')
    r=info.rcWork
    return r.left,r.top,r.right,r.bottom


def mac_work_area(x,y):
    from AppKit import NSScreen
    screens=list(NSScreen.screens())
    if not screens:raise ValueError('Kein Bildschirm verfügbar.')
    primary=screens[0].frame();top=primary.origin.y+primary.size.height
    def bounds(rect):
        left=round(rect.origin.x);upper=round(top-rect.origin.y-rect.size.height)
        return left,upper,left+round(rect.size.width),upper+round(rect.size.height)
    def distance(screen):
        l,t,r,b=bounds(screen.frame())
        return max(l-x,0,x-r+1)**2+max(t-y,0,y-b+1)**2
    return bounds(min(screens,key=distance).visibleFrame())


def menu_work_area(widget,x,y):
    try:
        if sys.platform=='win32':area=windows_work_area(x,y)
        elif sys.platform=='darwin':area=mac_work_area(x,y)
        else:raise ValueError('Kein nativer Arbeitsbereich.')
        if area[2]>area[0] and area[3]>area[1]:return area
    except Exception:
        pass
    # If native discovery fails, prefer the application's visible bounds
    # instead of accidentally placing a menu across a multi-monitor desktop.
    parent=widget.winfo_toplevel()
    l,t=parent.winfo_rootx(),parent.winfo_rooty()
    r,b=l+parent.winfo_width(),t+parent.winfo_height()
    if r-l>=100 and b-t>=100 and l<=x<r and t<=y<b:return l,t,r,b
    l,t=widget.winfo_vrootx(),widget.winfo_vrooty()
    return l,t,l+widget.winfo_screenwidth(),t+widget.winfo_screenheight()


def menu_available_size(area,margin=6):
    l,t,r,b=area
    return max(1,r-l-2*margin),max(1,b-t-2*margin)


def fit_menu(anchor,size,area,margin=6):
    """Clamp both dimensions and prefer opening upwards/left when needed."""
    l,t,r,b=area
    l+=margin;t+=margin;r=max(l+1,r-margin);b=max(t+1,b-margin)
    x,y=anchor
    width=min(max(1,int(size[0])),r-l);height=min(max(1,int(size[1])),b-t)
    if x+width>r and x-width+1>=l:x-=width-1
    if y+height>b and y-height+1>=t:y-=height-1
    return max(l,min(x,r-width)),max(t,min(y,b-height)),width,height


def place_menu(window,rect):
    x,y,width,height=rect
    window.geometry(f'{width}x{height}+{x}+{y}')


def correct_windows_position(window,rect):
    """Tk can reposition windows on an adjacent monitor with negative origins."""
    if sys.platform!='win32':return
    x,y,width,height=rect
    if (window.winfo_rootx(),window.winfo_rooty())==(x,y):return
    try:
        import ctypes as c
        from ctypes import wintypes as t
        user=c.WinDLL('user32',use_last_error=True)
        user.GetAncestor.argtypes=[t.HWND,t.UINT];user.GetAncestor.restype=t.HWND
        user.SetWindowPos.argtypes=[t.HWND,t.HWND,c.c_int,c.c_int,c.c_int,c.c_int,t.UINT]
        user.SetWindowPos.restype=t.BOOL
        handle=user.GetAncestor(window.winfo_id(),2)
        # Keep the menu's existing size, focus and stacking order.
        if handle:user.SetWindowPos(handle,None,x,y,0,0,0x0015)
    except (AttributeError,OSError):
        pass


def mapped_menu_size(origin,size,area,margin=6):
    """Bound the viewport if the OS shifts a mapped popup (e.g. Aqua menu bar)."""
    x,y=origin
    _,_,right,bottom=area
    return (max(1,min(size[0],right-margin-x)),
            max(1,min(size[1],bottom-margin-y)))
