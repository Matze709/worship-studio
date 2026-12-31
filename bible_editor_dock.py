"""Collapsible, vertically resizable Bible editor in the presentation workspace."""
import tkinter as tk
from tkinter import ttk
from developer_features import developer_features

MIN_HEIGHT=220
DEFAULT_HEIGHT=300
MAX_HEIGHT=650
SLIDE_RESERVE=240


def bible_editor_layout(cfg):
    raw=cfg.get('bible_editor_layout',{})
    raw=raw if isinstance(raw,dict) else {}
    height=raw.get('height',DEFAULT_HEIGHT)
    if type(height) is not int:height=DEFAULT_HEIGHT
    return {'collapsed':raw.get('collapsed',True) is not False,
            'height':max(MIN_HEIGHT,min(MAX_HEIGHT,height))}


def editor_height(preferred,workspace_height,minimum=MIN_HEIGHT):
    minimum=max(MIN_HEIGHT,min(MAX_HEIGHT,minimum))
    # Preserve space for the title, slide browser and permanent footer.
    maximum=MAX_HEIGHT if workspace_height<=1 else max(minimum,min(MAX_HEIGHT,workspace_height-SLIDE_RESERVE))
    return max(minimum,min(maximum,preferred))


class BibleEditorDock(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent)
        self.app=app;self.workspace=parent
        self.layout=bible_editor_layout(app.cfg)
        self.drag_origin=None
        # A visible, full-width grip sits above the fixed header.
        self.grip=tk.Label(self,text='━━━━',font=('TkDefaultFont',8),
                           bg=app.ui_palette['raised'],fg=app.ui_palette['muted'],
                           cursor='sb_v_double_arrow',pady=0)
        self.grip.pack(fill='x')
        self.grip.bind('<ButtonPress-1>',self.drag_start)
        self.grip.bind('<B1-Motion>',self.drag_move)
        self.grip.bind('<ButtonRelease-1>',self.drag_end)
        self.header=ttk.Frame(self);self.header.pack(fill='x',pady=(4,4))
        self.toggle_button=ttk.Button(self.header,style='BibleDock.TButton',command=self.toggle)
        self.toggle_button.pack(side='left')
        self.live_button=ttk.Button(self.header,text='Bibel-Live-Erkennung',style='BibleLive.TButton',command=app.speech_bible_dialog)
        self.sync_developer_visibility()
        self.panel=ttk.Frame(self,height=self.layout['height'])
        self.panel.pack_propagate(False)
        self.workspace.bind('<Configure>',self.workspace_resized,add='+')
        self.sync_visibility()

    def sync_developer_visibility(self):
        if developer_features(self.app.cfg)['bible_live']:
            if not self.live_button.winfo_manager():self.live_button.pack(side='left',padx=(8,0))
        else:self.live_button.pack_forget()

    def show(self,before):
        self.pack(fill='x',before=before,pady=(8,0))
        self.sync_visibility()
        self.after_idle(self.resize_to_fit)

    def hide(self):
        self.drag_origin=None;self.pack_forget()

    def sync_visibility(self):
        collapsed=self.layout['collapsed']
        self.toggle_button.configure(text='▼ Bibelstelle aufklappen' if collapsed else '▲ Bibelstelle zuklappen')
        if collapsed:
            self.drag_origin=None;self.panel.pack_forget();self.grip.pack_forget()
        else:
            self.grip.pack(fill='x',before=self.header)
            self.panel.pack(fill='x',pady=(2,0))
            self.resize_to_fit()

    def save_layout(self):
        self.app.cfg['bible_editor_layout']=dict(self.layout)
        self.app.guarded(self.app.prefs)

    def toggle(self):
        self.layout['collapsed']=not self.layout['collapsed']
        self.sync_visibility()
        if not self.layout['collapsed']:self.after_idle(self.resize_to_fit)
        self.save_layout()

    def minimum_height(self):
        # The compact embedded browser's fixed controls and scrollable lists
        # still need enough room for the selection and Apply button.
        return max(MIN_HEIGHT,min(MAX_HEIGHT,sum(w.winfo_reqheight() for w in self.panel.winfo_children())+6))

    def resize_to_fit(self):
        if self.layout['collapsed']:return
        height=editor_height(self.layout['height'],self.workspace.winfo_height(),self.minimum_height())
        if int(self.panel.cget('height'))!=height:self.panel.configure(height=height)

    def workspace_resized(self,event=None):
        if self.winfo_manager():self.resize_to_fit()

    def drag_start(self,event):
        if not self.layout['collapsed']:
            self.drag_origin=(event.y_root,self.panel.winfo_height(),self.layout['height'])
        return 'break'

    def drag_move(self,event):
        if self.drag_origin is not None:
            start,initial,_=self.drag_origin
            # Pulling the top edge up enlarges the editor; down shrinks it.
            self.layout['height']=editor_height(initial+start-event.y_root,self.workspace.winfo_height(),self.minimum_height())
            self.resize_to_fit()
        return 'break'

    def drag_end(self,event):
        if self.drag_origin is not None:
            original=self.drag_origin[2];self.drag_origin=None
            if original!=self.layout['height']:self.save_layout()
        return 'break'
