"""Read-only font sizes and wheel-safe controls shared by settings dialogs."""
from tkinter import ttk

WHEEL_EVENTS = ('<MouseWheel>', '<Button-4>', '<Button-5>')

# Familiar typography sizes, extended for presentation-scale text and timers.
# Each dialog keeps its own allowed minimum and maximum.
FONT_SIZE_PRESETS = (8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30,
                     32, 36, 40, 42, 44, 48, 54, 60, 66, 72, 80, 90, 96, 108,
                     120, 144, 160, 180, 200, 220, 240, 260, 280, 300)


def font_size_options(minimum, maximum, current=None):
    """Standard sizes in range, plus a valid existing nonstandard value."""
    values = {n for n in FONT_SIZE_PRESETS if minimum <= n <= maximum}
    values.update((minimum, maximum))
    raw = str(current).strip()
    if len(raw) <= len(str(maximum)) and raw.isascii() and raw.isdecimal():
        value = int(raw)
        if minimum <= value <= maximum:
            values.add(value)
    return tuple(sorted(values))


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
    """Keep the selection compact without rounding any loaded custom size."""
    def options():
        return font_size_options(minimum, maximum, variable.get())
    combo = ttk.Combobox(parent, textvariable=variable, values=options(),
                         state='readonly', **kwargs)
    # Scope switches and resets can load a different custom size after the
    # widget was created. Build the choices again just before opening it.
    combo.configure(postcommand=lambda: combo.configure(values=options()))
    return protect_wheel(combo)
