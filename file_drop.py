"""Native file-drop preparation, independent of Tk and the current plan."""
from pathlib import Path
from bisect import bisect_right
import time

from media_library import IMAGE_TYPES,PRESENTATION_TYPES,VIDEO_TYPES,AUDIO_TYPES,import_medium,media_row
MAX_FILES=30
MAX_TOTAL=500*1024*1024

def drop_boundary(offsets,y):
    if len(offsets)<2 or y>=offsets[-1]:return max(0,len(offsets)-1)
    if y<=offsets[0]:return 0
    i=bisect_right(offsets,y)-1
    return i+int(y>=(offsets[i]+offsets[i+1])/2)

def prepare_dropped_files(paths,import_image,import_presentation,parse_song,home):
    rows=[];warnings=[];remaining=MAX_TOTAL
    if len(paths)>MAX_FILES:warnings.append('Nur die ersten 30 Dateien werden verarbeitet.')
    for raw in paths[:MAX_FILES]:
        path=Path(raw);suffix=path.suffix.lower()
        try:
            if not path.is_file():raise ValueError('Keine lesbare Datei.')
            if suffix not in IMAGE_TYPES|PRESENTATION_TYPES|VIDEO_TYPES|AUDIO_TYPES|{'.sng'}:raise ValueError('Dateiformat nicht unterstützt.')
            size=path.stat().st_size
            if size>200*1024**2 or size>remaining:raise ValueError('Dateigrößenlimit überschritten.')
            if suffix=='.sng' and size>4*1024**2:raise ValueError('Lieddatei zu groß.')
            remaining-=size
            if suffix in IMAGE_TYPES:
                row={'kind':'image','title':path.stem,'path':str(import_image(path))}
            elif suffix in PRESENTATION_TYPES:
                row=import_presentation(path,home)
            elif suffix in VIDEO_TYPES|AUDIO_TYPES:
                row=media_row(import_medium(path,home,import_image,import_presentation))
            else:
                parsed=parse_song(path.read_bytes())
                if not any(section.get('text','').strip() for section in parsed.get('sections',[])):raise ValueError('Kein Liedtext erkannt.')
                title=parsed['metadata'].get('Title') or path.stem
                parsed['metadata']['Title']=title
                row={'kind':'song','title':title,'song':parsed}
            rows.append(row)
        except Exception as exc:
            warnings.append(path.name+': '+str(exc)[:180])
    return rows,warnings

def install_file_drop(app,browser):
    """Register only the plan canvas; ordinary internal dragging stays separate."""
    import tkinter as tk
    try:
        from tkinterdnd2 import TkinterDnD,DND_FILES,COPY,REFUSE_DROP
        if not getattr(app.r,'_ws_dnd_loaded',False):
            TkinterDnD.require(app.r)
            app.r._ws_dnd_loaded=True
        canvas=browser.canvas
        canvas.drop_target_register(DND_FILES)
    except (ImportError,RuntimeError,tk.TclError,AttributeError):
        return False

    # Native file drags do not emit the canvas's B1-Motion events. Keep
    # their own edge-scroll timer and recompute the boundary after every step.
    pointer=None
    scroll_job=None
    scroll_due=0.
    interval=65

    def position(root_y):
        y=max(0,min(canvas.winfo_height(),root_y-canvas.winfo_rooty()))
        return drop_boundary(browser.row_offsets(),canvas.canvasy(y))
    def allowed():
        return not getattr(app,'file_drop_busy',False) and app.r.grab_current() is None
    def mark(slot,render=True):
        if getattr(browser,'external_drop_slot',None)!=slot:
            browser.external_drop_slot=slot
            if render:browser.schedule()
    def cancel_scroll():
        nonlocal scroll_job
        if scroll_job is not None:
            canvas.after_cancel(scroll_job);scroll_job=None
    def clear(render=True):
        nonlocal pointer
        pointer=None
        cancel_scroll()
        mark(None,render)
    def scroll_units():
        if pointer is None:return 0
        x=pointer[0]-canvas.winfo_rootx()
        y=pointer[1]-canvas.winfo_rooty()
        w,h=canvas.winfo_width(),canvas.winfo_height()
        if not (0<=x<w and 0<=y<h):return 0
        zone=min(48,max(1,h//4))
        first,last=canvas.yview()
        if y<zone and first>0:return -2 if y<zone/3 else -1
        if y>=h-zone and last<1:return 2 if y>=h-zone/3 else 1
        return 0
    def arm_scroll():
        nonlocal scroll_job,scroll_due
        if not scroll_units():
            cancel_scroll()
        elif scroll_job is None:
            scroll_due=time.monotonic()+interval/1000
            scroll_job=canvas.after(interval,scroll_tick)
    def scroll_tick():
        nonlocal scroll_job
        scroll_job=None
        if pointer is None:return
        if not allowed():
            clear();return
        units=scroll_units()
        if units:
            canvas.yview_scroll(units,'units')
            mark(position(pointer[1]))
        arm_scroll()
    def hover(event):
        nonlocal pointer
        if not allowed():
            clear();return REFUSE_DROP
        pointer=(event.x_root,event.y_root)
        mark(position(pointer[1]))
        # Some native Windows drag loops dispatch position events before
        # Tk's timers. Let an overdue position event perform the same step,
        # without running two independent scroll loops.
        if scroll_job is not None and time.monotonic()>=scroll_due:
            cancel_scroll();scroll_tick()
        else:arm_scroll()
        return COPY
    def leave(event=None):
        clear()
    def drop(event):
        slot=position(event.y_root);clear()
        if not allowed():return REFUSE_DROP
        try:paths=list(canvas.tk.splitlist(event.data))
        except tk.TclError:return REFUSE_DROP
        if not paths:return REFUSE_DROP
        app.import_dropped_files(paths,slot)
        return COPY
    canvas.dnd_bind('<<DropEnter>>',hover)
    canvas.dnd_bind('<<DropPosition>>',hover)
    canvas.dnd_bind('<<DropLeave>>',leave)
    canvas.dnd_bind('<<Drop>>',drop)
    canvas.bind('<Destroy>',lambda event:clear(False),add='+')
    return True
