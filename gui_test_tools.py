"""Helpers for GUI regression tests on Tk/Aqua, Tk/Win32 and X11."""
import time

def mapped_surface(root, timeout=3):
    """Create a real canvas and drive native map/resize events before assertions.

    On Windows update_idletasks() alone can leave a newly packed canvas at 1x1.
    Do not skip a failed realization: report its actual geometry instead.
    """
    from studio_ui import SlideSurface
    root.geometry('640x480')
    surface=SlideSurface(root,width=640,height=480)
    surface.pack(fill='both',expand=True)
    root.deiconify()
    wait_for_surface(root,surface,timeout)
    return surface

def wait_for_surface(root,surface,timeout=3):
    deadline=time.monotonic()+timeout
    while True:
        root.update_idletasks()
        root.update()
        if surface.winfo_width()>=100 and surface.winfo_height()>=100:
            return
        if time.monotonic()>=deadline:
            raise AssertionError(
                f'Tk presentation surface never acquired usable geometry: '
                f'{surface.winfo_width()}x{surface.winfo_height()}, '
                f'root={root.geometry()}, state={root.state()}, '
                f'mapped={surface.winfo_ismapped()}')
        time.sleep(.01)
