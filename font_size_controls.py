"""Read-only font sizes and wheel-safe controls shared by settings dialogs."""
from tkinter import ttk

WHEEL_EVENTS = ('<MouseWheel>', '<Button-4>', '<Button-5>')


def wheel_step(event):
    """Normalize Windows, macOS and X11 mouse-wheel directions."""
    if getattr(event, 'num', None) == 4:
        return -1
    if getattr(event, 'num', None) == 5:
        return 1
    delta = getattr(event, 'delta', 0)
    return (-1 if delta > 0 else 1) * max(1, abs(delta) // 120) if delta else 0


def protect_wheel(widget, scroll=None):
    """Stop the widget's class binding before it changes the selected value."""
    def on_wheel(event):
        if scroll is not None:
            scroll(event)
        return 'break'
    for sequence in WHEEL_EVENTS:
        widget.bind(sequence, on_wheel)
    return widget


def protect_scroll_tree(widget, scroll):
    """Route wheel gestures over a scrolling form to its canvas."""
    protect_wheel(widget, scroll)
    for child in widget.winfo_children():
        protect_scroll_tree(child, scroll)


def font_size_dropdown(parent, variable, minimum, maximum, **kwargs):
    """Retain every valid integer size, with selection only via dropdown or keyboard."""
    return protect_wheel(ttk.Combobox(parent, textvariable=variable,
        values=tuple(range(minimum, maximum + 1)), state='readonly', **kwargs))
