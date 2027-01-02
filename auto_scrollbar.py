"""Keep packed vertical scrollbars visible only when the viewport overflows."""

def needs_scroll(first, last):
    return float(first) > 0 or float(last) < 1

def can_scroll(viewport):
    return needs_scroll(*viewport.yview())

def auto_hide_scrollbar(viewport, scrollbar):
    """Attach an initially unpacked scrollbar to an already packed viewport.

    Tk reports the visible fraction again on content and viewport changes.
    Pack before the viewport to keep the bar on the right, and return the
    reserved width when the whole content is visible.
    """
    visible = False

    def update(first, last):
        nonlocal visible
        scrollbar.set(first, last)
        needed = needs_scroll(first, last)
        if needed == visible:
            return
        if needed:
            scrollbar.pack(side='right', fill='y', before=viewport)
        else:
            scrollbar.pack_forget()
        visible = needed

    viewport.configure(yscrollcommand=update)
    return update
