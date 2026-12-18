"""Native file-drop preparation, independent of Tk and the current plan."""
from pathlib import Path
from bisect import bisect_right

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

    def position(event):
        y=canvas.canvasy(event.y_root-canvas.winfo_rooty())
        return drop_boundary(browser.row_offsets(),y)
    def allowed():
        return not getattr(app,'file_drop_busy',False) and app.r.grab_current() is None
    def hover(event):
        if not allowed():return REFUSE_DROP
        browser.external_drop_slot=position(event)
        browser.schedule()
        return COPY
    def leave(event=None):
        browser.external_drop_slot=None
        browser.schedule()
    def drop(event):
        slot=position(event);leave()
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
    return True
