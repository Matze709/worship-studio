"""Explicit save destinations for a song edited from ChurchTools."""
import tkinter as tk
from tkinter import ttk, messagebox as mb

def ask_churchtools_song_save(app, parent, *, in_plan):
    """Return (update_churchtools, save_local_library), or None to cancel."""
    previous_grab=parent.grab_current()
    w=app.dialog_window('Liedänderungen speichern','Speicherort für die bearbeitete Lieddatei wählen.',(620,380),parent=parent)
    body=ttk.Frame(w,padding=18);body.pack(fill='both',expand=True)
    temporary_target='im aktuellen Ablauf' if in_plan else 'in der geöffneten ChurchTools-Liedvorschau'
    ttk.Label(body,text='Nur temporär speichern: Änderungen bleiben lokal '+temporary_target+
              '. ChurchTools und die lokale Liedbibliothek bleiben unverändert.',
              wraplength=550,justify='left').pack(anchor='w',pady=(0,12))
    ttk.Label(body,text='Speichern: Die SNG-Datei im ursprünglichen ChurchTools-Arrangement wird ersetzt. Das betrifft auch andere Nutzer.',
              wraplength=550,justify='left').pack(anchor='w',pady=(0,12))
    local=tk.BooleanVar(master=w,value=False)
    ttk.Checkbutton(body,text='Auch in der lokalen Liedbibliothek auf diesem PC speichern',
                    variable=local).pack(anchor='w')
    result=[None]
    def choose(remote):
        # Temporary saving never writes to the permanent library, even when
        # the checkbox was selected before choosing the temporary action.
        result[0]=(remote,bool(local.get()) if remote else False)
        w.destroy()
    footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(18,0))
    temporary=ttk.Button(footer,text='Nur temporär speichern',command=lambda:choose(False))
    temporary.pack(side='left')
    ttk.Button(footer,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text='Speichern',style='Accent.TButton',command=lambda:choose(True)).pack(side='right')
    w.update_idletasks()
    if not w.winfo_viewable():w.wait_visibility()
    try:
        w.grab_set();temporary.focus_set();w.wait_window()
    finally:
        if previous_grab is not None and previous_grab.winfo_exists():previous_grab.grab_set()
    return result[0]

def confirm_library_save(app, result, parent):
    """Ask about replacement before initiating any remote write."""
    title=result['metadata']['Title']
    existing=app.db.execute('SELECT 1 FROM songs WHERE title=?',(title,)).fetchone()
    return not existing or mb.askyesno('Liedbibliothek','Bibliothekseintrag „'+title+'“ ersetzen?',default='no',parent=parent)
