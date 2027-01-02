"""Independent presentation UI for Worship Studio 0.15."""
from temporary_storage import working_home
import copy
import math
import shutil
import sys
import time
import uuid
from pathlib import Path
from slide_browser import SlideBrowser, single_click_live_enabled
from bible_editor_dock import BibleEditorDock
from workspace_style import palette, Action, PlanBrowser, SourceSwitch
from editing_tools import EditingTools, bind_context
from dialog_tools import DialogTools
from display_tools import DisplayTools
from output_profiles import selected_outputs, output_background_fill, payload_background_mode
from audio_playback_tools import meter_segments
from rich_notes import RichNoteTools, render_rich
from camera_tools import CameraTools,fit_camera_frame
from combination_tools import CombinationTools, regions, combination_slides, blend_text_background, transparency_value
from slide_layout import slide_rect, draw_text_region, output_preview_rects, valid_output_size, fit_static_image
from song_settings import overlay_text_color
from presentation_import import import_presentation, presentation_pages
from template_tools import TEMPLATE_NAMES, template_pages, draw_template
from template_dialogs import TemplateDialogs
from speech_bible_dialog import SpeechBibleTools
from developer_features import developer_features
from countdown_layout import countdown_layout, countdown_image, draw_countdown_background, draw_countdown_text
import tkinter as tk
from tkinter import ttk, font as tkfont, filedialog as fd, messagebox as mb, simpledialog as sd

BG='#101019'; PANEL='#191925'; WELL='#12121d'; RAISED='#26263a'
EDGE='#34344a'; INK='#f4f3fc'; MUTED='#a5a5bf'; ACCENT='#795be8'; ACTIVE='#6548ca'
GREEN='#65d6a5'; RED='#f18f9c'; VIOLET='#c4b5fd'
KINDS={'song':'LIED','bible_reference':'BIBEL','camera':'KAMERA','note':'TEXT','image':'BILD','countdown':'TIMER','media':'MEDIUM','heading':'ÜBERSCHRIFT','combination':'KOMBINATION','presentation':'POWERPOINT','native_presentation':'POWERPOINT LIVE','template':'VORLAGE'}
IMAGE_SUFFIXES={'.png','.jpg','.jpeg','.bmp','.webp','.gif'}

def header_brand_image(image,dark=False):
    """Reuse the original emblem; remove only its connected outer matte in dark mode."""
    from PIL import Image,ImageDraw
    im=image.convert('RGBA')
    if dark:
        rgb=im.convert('RGB')
        # A flood fill from the outside leaves the bright musical note and
        # highlights inside the copper emblem intact.
        marker=(255,0,255)
        ImageDraw.floodfill(rgb,(0,0),marker,thresh=65)
        pixels=rgb.tobytes();original=im.getchannel('A').tobytes()
        alpha=bytes(0 if pixels[i*3:i*3+3]==bytes(marker) else a for i,a in enumerate(original))
        im.putalpha(Image.frombytes('L',im.size,alpha))
    im.thumbnail((88,56),Image.Resampling.LANCZOS)
    return im

def add_menu_groups(app):
    """One grouped model for the operator menu, including current developer opt-ins."""
    groups=[('INHALTE',[
        ('Text',app.note),('Überschrift',app.heading_dialog),('Bibelstelle',app.add_bible),
        ('Lieder',[
            ('Lied aus Bibliothek',app.library),('Neues Lied',app.new),('Lied aus Datei …',app.import_song_file),
        ]),
    ]),('MEDIEN',[
        ('Bild',app.add_image),('PowerPoint-Import …',app.add_presentation),('Audio / Video …',app.media_library),
    ]),('WEITERE FUNKTIONEN',[
        ('Vorlagen',[(name,lambda k=kind:app.add_template(k))
            for kind,name in TEMPLATE_NAMES.items()]),
        ('Countdown',app.add_countdown),('Live-Kamera',app.add_camera),
    ])]
    enabled=developer_features(app.cfg)
    assistants=[]
    if enabled['bible_live']:assistants.append(('Bibel-Live-Erkennung',app.speech_bible_dialog))
    if enabled['song_ai']:assistants.append(('KI-Liedassistent …',app.speech_song_dialog))
    if assistants:groups.append(('KI-ASSISTENTEN',assistants))
    return groups


def slide_heading(kind, override, default):
    return kind=='bible_reference' or (kind=='song' and (override=='Ein' or (override=='Standard' and default)))

def check_plan(rows, resolve_bible, key, profiles=None):
    """Report known blockers without modifying the plan or opening a device."""
    issues=[]
    for i,row in enumerate(rows):
        kind=row.get('kind')
        try:
            if kind=='heading' and not row.get('project',False):continue
            if row.get('warning'): raise ValueError(row['warning'])
            if kind=='song':
                s=row.get('song')
                if not s: raise ValueError('Lieddatei fehlt')
                parts={key(p['label']):p['text'] for p in s['sections']}
                if not s.get('order') or any(not parts.get(key(k),'').strip() for k in s['order']):
                    raise ValueError('Liedabschnitt oder Text fehlt')
                from audio_playback_tools import playback_track
                if row.get('playback') is not None:
                    track=playback_track(row)
                    if track is None:raise ValueError('Ungültiges Playback')
                    from media_library import validate_av
                    from audio_output import audio_dependencies
                    validate_av(track);audio_dependencies()
            elif kind=='native_presentation':
                from native_powerpoint import native_slides,powerpoint_available
                native_slides(row)
                if not powerpoint_available():raise ValueError('Microsoft PowerPoint (Desktopversion) fehlt')
            elif kind=='presentation': presentation_pages(row)
            elif kind=='template':
                if not any(page['entries'] for page in template_pages(row)):raise ValueError('Vorlage enthält keine Einträge')
            elif kind=='combination': combination_slides(row,resolve_bible,key,format_timer)
            elif kind=='bible_reference': resolve_bible(row['reference'])
            elif kind=='image' and not Path(row.get('path','')).is_file(): raise ValueError('Bilddatei fehlt')
            elif kind=='countdown':
                if not 1<=int(row.get('seconds',0))<=86400:raise ValueError('Ungültige Timerdauer')
                countdown_image(countdown_layout(row.get('countdown_layout')))
            elif kind=='media':
                from media_library import validate_av
                from media_playback import player_factory
                validate_av(row)
                if row.get('media_type')=='audio':
                    from audio_output import audio_dependencies
                    audio_dependencies()
                else:player_factory()
            elif kind not in KINDS: raise ValueError('Unbekannter Programmpunkt')
            from image_direction_tools import direction_active_outputs
            from audio_playback_tools import is_audio
            if not is_audio(row) and not direction_active_outputs(row,selected_outputs(row,profiles) if profiles is not None else row.get('outputs',('Beamer','Stage','Zusatz'))): raise ValueError('Kein Ausgabebildschirm gewählt')
        except Exception as e:
            issues.append((i,str(e)))
    return issues

def format_timer(seconds):
    n=max(0,math.ceil(seconds))
    return f'{n//3600:02d}:{(n//60)%60:02d}:{n%60:02d}' if n>=3600 else f'{n//60:02d}:{n%60:02d}'

def countdown_settings(row,mode,duration,target,now=None):
    """Build a validated countdown, retaining routing and custom plan labels."""
    import datetime,re
    original=row or {}
    value=dict(original,kind='countdown')
    old_seconds=int(original.get('seconds',0))
    old_duration=f'{old_seconds//3600:02d}:{old_seconds//60%60:02d}:{old_seconds%60:02d}'
    old_default=('Countdown bis '+original['end_time']) if original.get('end_time') else 'Countdown · '+old_duration
    if mode=='duration':
        raw=duration.strip()
        if not re.fullmatch(r'[0-9]{2}:[0-9]{2}:[0-9]{2}',raw):raise ValueError('Bitte hh:mm:ss eingeben.')
        h,m,s=map(int,raw.split(':'))
        seconds=h*3600+m*60+s
        if m>=60 or s>=60 or not 1<=seconds<=86400:raise ValueError('Bitte eine Dauer zwischen 00:00:01 und 24:00:00 eingeben.')
        value.update(seconds=seconds)
        value.pop('end_time',None);value.pop('end_date',None)
        title='Countdown · '+raw
    elif mode=='target':
        raw=target.strip()
        if not re.fullmatch(r'[0-9]{2}:[0-9]{2}',raw):raise ValueError('Bitte hh:mm eingeben.')
        try:clock=datetime.datetime.strptime(raw,'%H:%M').time()
        except ValueError:raise ValueError('Bitte eine gültige Zieluhrzeit eingeben.') from None
        now=now if now is not None else datetime.datetime.now()
        finish=datetime.datetime.combine(now.date(),clock)
        if finish<=now:raise ValueError('Die Zieluhrzeit muss heute noch in der Zukunft liegen.')
        label=clock.strftime('%H:%M')
        value.update(seconds=max(1,math.ceil((finish-now).total_seconds())),end_time=label,end_date=now.date().isoformat())
        title='Countdown bis '+label
    else:raise ValueError('Bitte Timerdauer oder Zieluhrzeit auswählen.')
    value['title']=original.get('title') if original.get('title') and original['title']!=old_default else title
    return value

class AudioSeekBar(tk.Canvas):
    """Theme-aware progress track with the existing absolute seek handlers."""
    audio_seek_control=True
    def __init__(self,parent,variable,p):
        super().__init__(parent,bg=p['well'],width=100,height=24,highlightthickness=0,takefocus=False)
        self.variable=variable;self.p=p;self.duration=0.;self.focused=False
        self.trace=variable.trace_add('write',lambda *args:self.draw())
        self.bind('<Configure>',lambda e:self.draw())
        self.bind('<Map>',lambda e:self.draw(),add='+')
        self.bind('<FocusIn>',lambda e:self._focus(True))
        self.bind('<FocusOut>',lambda e:self._focus(False))
        self.bind('<Destroy>',self.cleanup,add='+')
    def cleanup(self,event):
        if event.widget is self:
            try:self.variable.trace_remove('write',self.trace)
            except tk.TclError:pass
    def _focus(self,value):
        self.focused=value;self.draw()
    def set_range(self,duration):
        self.duration=max(0.,float(duration or 0))
        self.configure(takefocus=bool(self.duration),cursor='hand2' if self.duration else 'arrow')
        self.draw()
    def draw(self):
        self.delete('all')
        w=self.winfo_width();h=self.winfo_height()
        if w<18 or h<16:return
        p=self.p;y=h/2
        self.create_line(8,y,w-8,y,fill=p['edge'],width=6,capstyle='round')
        if not self.duration:return
        fraction=max(0.,min(1.,self.variable.get()/self.duration))
        x=8+(w-16)*fraction
        if fraction:self.create_line(8,y,x,y,fill=p['accent'],width=6,capstyle='round',tags=('progress',))
        if self.focused:self.create_oval(x-9,y-9,x+9,y+9,outline=p['accent'],width=1)
        self.create_oval(x-6,y-6,x+6,y+6,fill=p['accent'],outline=p['white'],width=1,tags=('thumb',))


class AudioMeter(tk.Canvas):
    """Compact segmented level display; redraw only when peak band changes."""
    def __init__(self,parent,palette,**kwargs):
        super().__init__(parent,width=105,height=14,bg=palette['well'],highlightthickness=0,**kwargs)
        self.cells=[];self.last=None;self.inactive=palette['edge'];self.p=palette
        for i in range(14):
            x=2+i*7.4
            self.cells.append(self.create_rectangle(x,2,x+5.4,12,outline='',fill=self.inactive))
    def redraw_palette(self):
        self.inactive=self.p['edge']
        for cell,color in zip(self.cells,self.last or (None,)*len(self.cells)):
            self.itemconfigure(cell,fill=color or self.inactive)
    def set_level(self,peak):
        colors=meter_segments(peak)
        if colors==self.last:return
        self.last=colors
        for cell,color in zip(self.cells,colors):self.itemconfigure(cell,fill=color or self.inactive)


class SlideSurface(tk.Canvas):
    """Resizable, letterboxed preview or full-area presentation canvas."""
    def __init__(self,parent,preview=False,**kw):
        super().__init__(parent,bg='#07070b',highlightthickness=0,**kw)
        self.preview_mode=preview
        self.output_size=(960,540) if preview else None
        self.mode='text'
        self.payload=('', '', '#000000','#ffffff','Arial',48,'song','')
        self.original=None
        self.rich_runs=None
        self.photo=None
        self.camera_image=False;self.image_item=None
        self.output_clock=None;self.clock_job=None
        self.bind('<Configure>',lambda e:self.draw())
        # Windows can map a newly created/previously minimized window after
        # its initial geometry event. Repaint the stored payload on mapping,
        # even when the final dimensions did not generate another Configure.
        self.bind('<Map>',lambda e:self.draw(),add='+')
        self.bind('<Destroy>',self.cancel_clock,add='+')
    def text_slide(self,head,body,bg,fg,family='Arial',size=48,kind='song',footer='',rich_runs=None):
        self.mode='text';self.payload=(head,body,bg,fg,family,size,kind,footer);self.original=None;self.rich_runs=copy.deepcopy(rich_runs);self.draw()
    def countdown_slide(self,body,bg,fg,family,layout,image=None):
        layout=countdown_layout(layout)
        # Keep the decoded image and canvas background between timer ticks.
        same_background=(self.mode=='countdown' and self.original is image and self.payload[2]==bg
                         and all(self.countdown_style[k]==layout[k] for k in ('image','fit','dim','background')))
        same_text=(same_background and self.countdown_style==layout and self.payload[1:5]==(body,bg,fg,family))
        self.mode='countdown';self.countdown_style=layout;self.original=image;self.rich_runs=None
        self.payload=('',body,bg,fg,family,layout['size'],'countdown','')
        if not same_background:self.draw()
        elif not same_text and self.winfo_width()>=10 and self.winfo_height()>=10:
            self.paint_countdown_text(self.viewport_rects()[1])
            self.tag_raise('output-clock')
    def paint_countdown_text(self,rect):
        self.delete('countdown-text')
        self.countdown_font=draw_countdown_text(self,self.payload[1],rect,self.countdown_style,
                                               self.payload[3],self.payload[4],tags=('countdown-text',))
    def clear(self,placeholder=''):
        self.text_slide('',placeholder,'#000000','#a5a5bf','Arial',24,'note')
    def image_slide(self,image):
        # An inherited static projector image is already on screen. Resize
        # and Map events still repaint it, and clocks update independently.
        if self.mode=='image' and self.original is image and not self.camera_image:return
        self.mode='image';self.original=image;self.camera_image=False;self.draw()
    def camera_frame(self,image):
        # A live frame is not a new slide: keep the canvas items (including
        # letterboxing and the clock) and replace only their image pixels.
        first=self.mode!='image' or not self.camera_image
        self.mode='image';self.original=image;self.camera_image=True
        if first:self.draw()
        elif self.image_item is not None and self.winfo_ismapped():
            self.update_camera_image()
    def update_camera_image(self):
        _,(_,_,vw,vh)=self.viewport_rects()
        im=fit_camera_frame(self.original,(max(1,int(vw)),max(1,int(vh))))
        self.update_frame_photo(self.image_item,im)
    def update_frame_photo(self,item,image):
        from PIL import ImageTk
        # Reuse the Tk image allocation and canvas item at stable dimensions.
        if self.photo is not None and (self.photo.width(),self.photo.height())==image.size:
            self.photo.paste(image)
        else:
            self.photo=ImageTk.PhotoImage(image,master=self)
            self.itemconfigure(item,image=self.photo)
    def template_slide(self,page):
        self.mode='template';self.template_page=copy.deepcopy(page);self.original=None;self.rich_runs=None;self.draw()
    def directed_slide(self,image,payload,rich_runs=None,cover=False):
        self.mode='directed';self.original=image;self.payload=payload;self.directed_cover=bool(cover)
        self.rich_runs=copy.deepcopy(rich_runs);self.draw()
    def combination_slide(self,image,layout,ratio,reverse,head,body,bg,fg,family,size,kind,rich_runs=None,transparency=0,footer=''):
        self.mode='combination';self.original=image;self.combo_layout=(layout,ratio,reverse);self.combo_transparency=transparency_value(transparency) if layout!='split' else 0
        self.payload=(head,body,bg,fg,family,size,kind,footer);self.rich_runs=copy.deepcopy(rich_runs);self.draw()
    def combination_frame(self,image):
        if self.mode!='combination':return
        self.original=image
        if getattr(self,'combo_image_item',None) is None:return
        from PIL import Image,ImageOps
        x,y,w,h=self.combo_visual_rect
        size=(max(1,int(w)),max(1,int(h)))
        if self.combo_cover:im=ImageOps.fit(image,size,Image.Resampling.BILINEAR)
        else:im=ImageOps.contain(image,size,Image.Resampling.BILINEAR)
        if self.combo_cover and 0<self.combo_transparency<100:
            tx,ty,tw,th=self.combo_text_rect
            im=blend_text_background(im,(tx-x,ty-y,tw,th),self.combo_text_bg,self.combo_transparency)
        self.update_frame_photo(self.combo_image_item,im)
        if self.combo_placeholder is not None:self.delete(self.combo_placeholder);self.combo_placeholder=None
    def cancel_clock(self,event=None):
        if self.clock_job is not None:
            self.after_cancel(self.clock_job);self.clock_job=None
    def set_output_clock(self,layout):
        from output_layouts import clock_layout
        next_layout=clock_layout(layout)
        if self.output_clock==next_layout:return
        self.cancel_clock();self.output_clock=next_layout;self.refresh_clock()
    def refresh_clock(self):
        from output_layouts import draw_clock
        self.clock_job=None
        self.paint_clock()
        if self.output_clock and self.output_clock['enabled']:
            self.clock_job=self.after(1000,self.refresh_clock)
    def set_output_size(self,size):
        if not self.preview_mode:return
        size=valid_output_size(size) or (960,540)
        if self.output_size!=size:
            self.output_size=size;self.draw()
    def display_size(self):
        return self.output_size if self.preview_mode else (self.winfo_width(),self.winfo_height())
    def viewport_rects(self):
        return output_preview_rects(self.winfo_width(),self.winfo_height(),self.output_size if self.preview_mode else None)
    def paint_clock(self):
        if self.output_clock:
            from output_layouts import draw_clock
            draw_clock(self,self.output_clock,self.viewport_rects()[1])
    def draw(self):
        try:self.draw_content()
        finally:self.paint_clock()
    def draw_content(self):
        self.delete('all');self.combo_image_item=None;self.image_item=None;self.photo=None;self.template_refs=[]
        w,h=self.winfo_width(),self.winfo_height()
        if w<10 or h<10:return
        screen,content=self.viewport_rects()
        if self.preview_mode:
            sx,sy,sw,sh=screen
            # The neutral workspace outside the screen is not part of the output.
            self.create_rectangle(0,0,w,h,fill=self.master.cget('bg'),outline='')
            self.create_rectangle(sx,sy,sx+sw,sy+sh,fill='#07070b',outline='')
        fill=output_background_fill(self.payload,self.mode)
        if fill:
            sx,sy,sw,sh=screen
            self.create_rectangle(sx,sy,sx+sw,sy+sh,fill=fill,outline='',tags=('output-background',))
        x,y,vw,vh=content
        self.slide_scale=vw/960
        if self.mode=='countdown':
            self.photo=draw_countdown_background(self,content,self.countdown_style,self.payload[2],self.original,tags=('countdown-background',))
            self.paint_countdown_text(content)
            return
        if self.mode=='template':
            self.photo=None;self.template_refs=draw_template(self,self.template_page,content);return
        if self.mode=='combination':
            layout,ratio,reverse=self.combo_layout
            visual,content,cover=regions(layout,ratio,reverse,x,y,vw,vh)
            vx,vy,ww,hh=visual
            self.create_rectangle(vx,vy,vx+ww,vy+hh,fill='#101820',outline='')
            self.combo_visual_rect=visual;self.combo_cover=cover;self.combo_text_rect=content
            payload=self.payload
            if layout=='overlay':payload=(payload[0],payload[1],'#101820',overlay_text_color(payload,'#ffffff'),*payload[4:])
            self.combo_text_bg=payload[2]
            self.combo_placeholder=self.create_text(vx+ww/2,vy+hh/2,text='Kamera / Bild',fill='#a5a5bf',font=('TkDefaultFont',max(8,int(min(ww,hh)*.045))),width=max(10,ww-8))
            self.combo_image_item=self.create_image(vx+ww/2,vy+hh/2)
            if self.original is not None:self.combination_frame(self.original)
            self.draw_text_region(payload,*content,draw_background=self.combo_transparency==0)
            return
        if self.mode in ('image','directed') and self.original is not None:
            from PIL import Image,ImageTk
            if self.mode=='image' and self.camera_image:
                self.image_item=self.create_image(x+vw/2,y+vh/2)
                self.update_camera_image()
                return
            if self.mode=='directed' and getattr(self,'directed_cover',False):
                from PIL import ImageOps
                # Decorative backgrounds may fill the physical output without
                # distorting the 16:9 lyric layout.
                ix,iy,iw,ih=screen if payload_background_mode(self.payload)=='fill' else content
                im=ImageOps.fit(self.original,(max(1,round(iw)),max(1,round(ih))),Image.Resampling.LANCZOS)
            else:
                # A standalone image uses the actual output aspect ratio.
                # A lyric overlay retains the shared 16:9 presentation area.
                ix,iy,iw,ih=screen if self.mode=='image' else content
                im=fit_static_image(self.original,(round(iw),round(ih)))
            if self.mode=='directed':
                from image_direction_tools import direction_background
                im=direction_background(im)
            self.photo=ImageTk.PhotoImage(im,master=self)
            self.create_image(ix+iw/2,iy+ih/2,image=self.photo)
            if self.mode=='directed':
                self.draw_text_region(self.payload,x,y,vw,vh,draw_background=False)
            return
        self.photo=None
        self.draw_text_region(self.payload,x,y,vw,vh)
    def draw_text_region(self,payload,x,y,vw,vh,draw_background=True):
        self.render_fonts=draw_text_region(self,payload,x,y,vw,vh,self.slide_scale,self.rich_runs,draw_background)


class StudioUI(EditingTools, DialogTools, RichNoteTools, CameraTools, DisplayTools, CombinationTools, TemplateDialogs, SpeechBibleTools):
    def build_ui(self):
        global BG,PANEL,WELL,RAISED,EDGE,INK,MUTED,ACCENT,ACTIVE,GREEN,RED,VIOLET
        self.appearance=self.cfg.get('appearance','light')
        if self.appearance not in ('light','dark'):self.appearance='light'
        self.apply_appearance_style()
        p=self.ui_palette
        self.r.title('Worship Studio 0.17.52')
        sw,sh=self.r.winfo_screenwidth(),self.r.winfo_screenheight()
        layout=self.cfg.get('workspace_layout',{})
        layout=layout if isinstance(layout,dict) else {}
        width,height=min(1480,max(1040,sw-72)),min(920,max(660,sh-90))
        saved=layout.get('size')
        if isinstance(saved,(list,tuple)) and len(saved)==2 and all(type(v) is int and v>0 for v in saved):
            # Keep the restored workspace usable if a smaller display is
            # connected after the update.
            width=max(1000,min(saved[0],max(1000,sw-32)))
            height=max(620,min(saved[1],max(620,sh-60)))
        self.r.geometry(f'{width}x{height}')
        self.r.minsize(1000,620)
        # Native system font, with a consistent type scale across controls.
        try:
            default=tkfont.nametofont('TkDefaultFont',root=self.r)
            default.configure(size=10)
        except tk.TclError:pass
        self.undo_rows=None;self.undo_action='';self.undo_index=None;self.timer_job=None
        self.live_name=tk.StringVar(value='Keine Ausgabe')
        self.plan_count=tk.StringVar(value='0 Positionen')
        self.selection_title=tk.StringVar(value='Wähle einen Programmpunkt')
        self.slide_count=tk.StringVar(value='0 Folien')
        self.override=tk.StringVar(value='Standard')
        root=tk.Frame(self.r,bg=BG);root.pack(fill='both',expand=True,padx=18,pady=14)
        root.grid_columnconfigure(0,weight=1);root.grid_rowconfigure(2,weight=1)

        # Header: product identity, quiet file controls, no technical clutter.
        header=tk.Frame(root,bg=BG);header.grid(row=0,column=0,sticky='ew',pady=(0,12))
        self.logo_slot=tk.Label(header,bg=BG,fg=ACCENT,font=('TkDefaultFont',20,'bold'),text='WS',padx=6)
        self.logo_slot.pack(side='left',padx=(0,9))
        brand=tk.Frame(header,bg=BG);brand.pack(side='left')
        tk.Label(brand,text='Worship Studio',bg=BG,fg=INK,font=('TkDefaultFont',23,'bold')).pack(anchor='w')
        tk.Label(brand,text='Dein Gottesdienst. Ein Arbeitsbereich.',bg=BG,fg=MUTED,font=('TkDefaultFont',10)).pack(anchor='w')
        self.update_logo()
        tk.Label(header,text='0.17.52  ·  Vorschauversion',bg=BG,fg=MUTED,font=('TkDefaultFont',9)).pack(side='right',padx=(12,0))
        self.appearance_selection=tk.StringVar(master=self.r,value='Dunkel' if self.appearance=='dark' else 'Hell')
        self.appearance_button=SourceSwitch(header,self.appearance_selection,('Hell','Dunkel'),self.switch_appearance,p)
        self.appearance_button.configure(bg=header.cget('bg'))
        self.appearance_button.pack(side='right',padx=4)
        Action(header,'Speichern',self.save,p).pack(side='right',padx=4)
        self.open_button=ttk.Menubutton(header,text='Ablauf öffnen',style='Accent.TMenubutton')
        self.open_menu=tk.Menu(self.open_button,tearoff=False)
        self.open_menu.add_command(label='Ablauf öffnen (automatisch)',command=self.open)
        self.open_menu.add_separator()
        self.open_menu.add_command(label='Aus ChurchTools ZIP / COL',command=lambda:self.open(True))
        self.open_button.configure(menu=self.open_menu)
        self.open_button.pack(side='right',padx=4)
        Action(header,'Neuer Ablauf',self.new_plan,p).pack(side='right',padx=4)

        # A short, task-focused navigation strip.
        toolbar=tk.Frame(root,bg=PANEL,padx=10,pady=7);toolbar.grid(row=1,column=0,sticky='ew',pady=(0,14))
        tk.Label(toolbar,text='Arbeitsbereich',bg=PANEL,fg=ACCENT,font=('TkDefaultFont',11,'bold')).pack(side='left',padx=(5,16))
        for label,fn,icon in [('Lieder',self.library,'music'),('Bibel',self.add_bible,'book'),('Medien',self.media_library,'media')]:
            Action(toolbar,label,fn,p,icon=icon).pack(side='left',padx=3)
        self.add_button=ttk.Button(toolbar,text='+ Hinzufügen   ▾',command=self.show_add_menu)
        self.add_button.pack(side='left',padx=4)
        Action(toolbar,'ChurchTools Import',self.churchtools_dialog,p,icon='download').pack(side='left',padx=4)
        Action(toolbar,'Einstellungen',self.software_settings,p,icon='settings').pack(side='left',padx=4)
        Action(toolbar,'Ablauf prüfen',self.preflight,p,icon='check').pack(side='right')
        self.undo_button=ttk.Button(toolbar,text='↶ Rückgängig',command=self.undo,state='disabled')
        self.undo_button.pack(side='right',padx=(4,8))

        # Resizable workspace, with the content as the main visual focus.
        body=ttk.Panedwindow(root,orient='horizontal');body.grid(row=2,column=0,sticky='nsew')
        self.workspace_panes=body
        plan=tk.Frame(body,bg=PANEL,padx=14,pady=14)
        workspace=tk.Frame(body,bg=PANEL,padx=12,pady=10)
        monitor=tk.Frame(body,bg=PANEL,padx=14,pady=14)
        body.add(plan,weight=1);body.add(workspace,weight=4);body.add(monitor,weight=2)
        plan.configure(width=235);workspace.configure(width=440);monitor.configure(width=300)
        restored=[False]
        def restore_sashes(event=None):
            if restored[0] or body.winfo_width()<300:return
            restored[0]=True
            positions=layout.get('sashes')
            if isinstance(positions,(list,tuple)) and len(positions)==2 and all(type(v) in (float,int) for v in positions) and .05<positions[0]<positions[1]<.95:
                span=body.winfo_width()
                first=max(100,min(round(span*positions[0]),span-200))
                second=max(first+100,min(round(span*positions[1]),span-100))
                body.sashpos(0,first);body.sashpos(1,second)
        body.bind('<Configure>',restore_sashes,add='+')
        if layout.get('maximized') is True and sys.platform=='win32':
            try:self.r.state('zoomed')
            except tk.TclError:pass
        tk.Label(plan,text='Ablauf',bg=PANEL,fg=INK,font=('TkDefaultFont',18,'bold')).pack(anchor='w')
        tk.Label(plan,textvariable=self.plan_count,bg=PANEL,fg=MUTED).pack(anchor='w',pady=(3,14))
        drop_hint=tk.Label(plan,text='Zum Sortieren ziehen und ablegen',bg=PANEL,fg=MUTED,font=('TkDefaultFont',9),wraplength=205,justify='left')
        drop_hint.pack(anchor='w',pady=(0,5))
        self.list=PlanBrowser(plan,self);self.list.pack(fill='both',expand=True)
        from file_drop import install_file_drop
        if install_file_drop(self,self.list):
            drop_hint.configure(text='Positionen sortieren oder Dateien hier ablegen')
        self.list.bind('<<ListboxSelect>>',self.select)
        bind_context(self.list.canvas,self.context_plan)

        # Both views share the centre pane; the plan and output monitors remain visible.
        self.workspace_tabs=ttk.Notebook(workspace,style='Workspace.TNotebook')
        self.workspace_tabs.pack(fill='both',expand=True)
        work=tk.Frame(self.workspace_tabs,bg=PANEL,padx=4,pady=8)
        self.presentation_workspace=work
        self.bible_speech_workspace=ttk.Frame(self.workspace_tabs)
        self.workspace_tabs.add(work,text='Präsentation')
        self.workspace_tabs.add(self.bible_speech_workspace,text='Bibel-Live-Erkennung')
        self.workspace_tabs.bind('<<NotebookTabChanged>>',self.bible_workspace_changed)

        title=tk.Label(work,textvariable=self.selection_title,bg=PANEL,fg=INK,font=('TkDefaultFont',19,'bold'),anchor='w',justify='left',wraplength=390)
        title.pack(fill='x',pady=(4,0));work.bind('<Configure>',lambda e:title.configure(wraplength=max(180,e.width-36)))
        h=tk.Frame(work,bg=PANEL);h.pack(fill='x',pady=(9,10))
        tk.Label(h,textvariable=self.slide_count,bg=PANEL,fg=MUTED).pack(side='left')
        Action(h,'Bearbeiten',self.edit_selected,p,height=30).pack(side='left',padx=6)
        self.audio_controls=tk.Frame(work,bg=WELL,padx=12,pady=8,highlightthickness=1,highlightbackground=p['edge'])
        self.audio_title=tk.StringVar(master=self.r,value='')
        self.audio_status=tk.StringVar(master=self.r,value='')
        self.audio_elapsed=tk.StringVar(master=self.r,value='00:00 / –:––')
        self.audio_remaining=tk.StringVar(master=self.r,value='Rest –:––')
        self.audio_seek_value=tk.DoubleVar(master=self.r,value=0.)
        self.audio_device=tk.StringVar(master=self.r,value='System-Tonausgabe')
        audio_head=tk.Frame(self.audio_controls,bg=WELL);audio_head.pack(fill='x')
        remaining=tk.Label(audio_head,textvariable=self.audio_remaining,bg=WELL,fg=INK,font=('TkDefaultFont',12,'bold'))
        remaining.pack(side='right',padx=(8,0))
        title=tk.Label(audio_head,textvariable=self.audio_title,bg=WELL,fg=INK,font=('TkDefaultFont',11,'bold'),anchor='w',wraplength=390,justify='left')
        title.pack(side='left',fill='x',expand=True)
        self.audio_seekbar=AudioSeekBar(self.audio_controls,self.audio_seek_value,p)
        self.audio_seekbar.pack(fill='x',pady=(2,0))
        for event,phase in (('<ButtonPress-1>','press'),('<B1-Motion>','move'),('<ButtonRelease-1>','release')):
            self.audio_seekbar.bind(event,lambda e,phase=phase:self.audio_seek_pointer(e,phase))
        for key,delta in (('Left',-5),('Right',5)):
            self.audio_seekbar.bind('<'+key+'>',lambda e,delta=delta:self.audio_seek_relative(delta))
        tk.Label(self.audio_controls,textvariable=self.audio_elapsed,bg=WELL,fg=MUTED,font=('TkDefaultFont',9)).pack(anchor='w')
        audio_buttons=tk.Frame(self.audio_controls,bg=WELL);audio_buttons.pack(fill='x',pady=(4,4))
        self.audio_toggle_button=Action(audio_buttons,'Start',self.toggle_audio,p,'primary',width=90,height=36,icon='play')
        self.audio_toggle_button.pack(side='left')
        self.audio_stop_button=Action(audio_buttons,'Stopp',self.stop_audio,p,'danger',width=80,height=36,icon='stop',outlined=True)
        self.audio_stop_button.pack(side='left',padx=(4,0))
        self.audio_loop=tk.BooleanVar(master=self.r,value=False)
        self.audio_loop_button=Action(audio_buttons,'Loop aus',self.toggle_audio_loop,p,'outline',width=92,height=36,outlined=True)
        self.audio_loop_button.pack(side='left',padx=(4,0))
        self.audio_close_button=Action(audio_buttons,'Schließen',self.close_audio_controls,p,'outline',width=86,height=36)
        self.audio_close_button.pack(side='right',padx=(4,0))
        def loop_appearance(*args):
            active=self.audio_loop.get()
            self.audio_loop_button.variant='primary' if active else 'outline'
            self.audio_loop_button.set_text('Loop an' if active else 'Loop aus')
        self.audio_loop.trace_add('write',loop_appearance)
        audio_footer=tk.Frame(self.audio_controls,bg=WELL);audio_footer.pack(fill='x',pady=(2,0))
        audio_level=tk.Frame(audio_footer,bg=WELL);audio_level.pack(side='right',padx=(8,0),anchor='n')
        tk.Label(audio_level,text='Pegel',bg=WELL,fg=MUTED,font=('TkDefaultFont',9)).pack(side='left')
        self.audio_meter=AudioMeter(audio_level,p)
        self.audio_meter.pack(side='left',padx=(5,0))
        audio_info=tk.Frame(audio_footer,bg=WELL);audio_info.pack(side='left',fill='x',expand=True)
        device=tk.Label(audio_info,textvariable=self.audio_device,bg=WELL,fg=MUTED,anchor='w',wraplength=260,justify='left',font=('TkDefaultFont',9))
        device.pack(fill='x')
        status=tk.Label(audio_info,textvariable=self.audio_status,bg=WELL,fg=INK,anchor='w',wraplength=260,justify='left',font=('TkDefaultFont',9,'bold'))
        status.pack(fill='x')
        audio_head.bind('<Configure>',lambda e:title.configure(wraplength=max(60,e.width-remaining.winfo_reqwidth()-12)),add='+')
        audio_info.bind('<Configure>',lambda e:[label.configure(wraplength=max(60,e.width-4)) for label in (device,status)],add='+')
        self.song_follow_controls=ttk.Frame(work,padding=(4,4))
        follow_actions=ttk.Frame(self.song_follow_controls);follow_actions.pack(fill='x')
        self.song_follow_mode=tk.StringVar(master=self.r,value='KI · Manuell')
        ttk.Label(follow_actions,textvariable=self.song_follow_mode,style='DialogSection.TLabel').pack(side='left')
        ttk.Button(follow_actions,text='Audio / KI …',command=self.speech_song_dialog).pack(side='right')
        ttk.Button(follow_actions,text='Pause / Manuell',command=self.pause_song_follow).pack(side='right',padx=4)
        self.song_follow_apply=ttk.Button(follow_actions,text='Übernehmen',command=self.apply_song_follow,state='disabled')
        self.song_follow_apply.pack(side='right')
        self.song_follow_message=tk.StringVar(master=self.r,value='')
        ttk.Label(self.song_follow_controls,textvariable=self.song_follow_message,style='DialogMuted.TLabel',wraplength=390).pack(anchor='w',fill='x',pady=(3,0))
        self.parts=SlideBrowser(work,self);self.parts.pack(fill='both',expand=True)
        self.parts.bind('<<ListboxSelect>>',self.preview_slide)
        for widget in (self.parts.canvas,self.parts.native):bind_context(widget,lambda e,w=widget:self.context_selected(e,w))
        zoom=tk.Frame(work,bg=PANEL);zoom.pack(fill='x',pady=(12,0))
        tk.Label(zoom,text='Kachelgröße',bg=PANEL,fg=MUTED).pack(side='left')
        sizes={'Kompakt':200,'Detailansicht':300}
        initial=self.cfg.get('tile_size','Kompakt')
        initial={'Klein':'Kompakt','Mittel':'Kompakt','Groß':'Detailansicht'}.get(initial,initial)
        initial=initial if initial in sizes else 'Kompakt'
        self.cfg['tile_size']=initial
        self.tile_size=tk.StringVar(value=initial)
        self.tile_sizes=sizes
        self.tile_size_switch=SourceSwitch(zoom,self.tile_size,tuple(sizes),
            lambda:self.guarded(lambda:self.choose_tile_size(self.tile_size.get())),p)
        self.tile_size_switch.pack(side='left',padx=(8,0))
        self.parts.set_size(sizes[self.tile_size.get()])
        self.bible_editor_dock=BibleEditorDock(work,self)
        self.bible_editor_panel=self.bible_editor_dock.panel
        self.bible_editor_footer=tk.Frame(work,bg=PANEL)
        # Stable insertion anchor for the optional inline Bible / note editors.
        self.bible_editor_footer.pack(fill='x')
        from rich_notes import InlineNoteEditor
        self.inline_note_editor=InlineNoteEditor(work,self)

        # Preview first, live output second; both surfaces retain equal grid weight.
        monitor.grid_columnconfigure(0,weight=1);monitor.grid_rowconfigure(1,weight=1,uniform='monitor');monitor.grid_rowconfigure(4,weight=1,uniform='monitor')
        self.live_monitor_title=tk.StringVar(value='Live · '+self.output_name(self.monitor_output))
        tk.Label(monitor,textvariable=self.live_monitor_title,bg=PANEL,fg=INK,font=('TkDefaultFont',18,'bold'),wraplength=240,justify='left').grid(row=3,column=0,sticky='w',pady=(6,10))
        self.live_frame=tk.Frame(monitor,bg=p['edge'],padx=3,pady=3);self.live_frame.grid(row=4,column=0,sticky='nsew')
        self.live=SlideSurface(self.live_frame,preview=True,width=245,height=115);self.live.pack(fill='both',expand=True);self.live.clear()
        # A separate operator widget: never part of SlideSurface, exported
        # presentation images, native PowerPoint or physical output windows.
        self.live_offline_banner=tk.Label(self.live_frame,bg='#B4233C',fg='#FFFFFF',
            font=('TkDefaultFont',10,'bold'),padx=8,pady=5,justify='center',wraplength=230)
        self.live_frame.bind('<Configure>',lambda e:self.live_offline_banner.configure(wraplength=max(100,e.width-22)),add='+')
        live_info=tk.Frame(monitor,bg=PANEL);live_info.grid(row=5,column=0,sticky='ew',pady=(7,0))
        self.live_status_label=tk.Label(live_info,textvariable=self.live_name,bg=PANEL,fg=MUTED,anchor='w',wraplength=240,justify='left');self.live_status_label.pack(anchor='w')
        self.live_format_text=tk.StringVar(master=self.r,value='')
        tk.Label(live_info,textvariable=self.live_format_text,bg=PANEL,fg=MUTED,font=('TkDefaultFont',9)).pack(anchor='w')
        output_actions=tk.Frame(live_info,bg=p['well'],highlightbackground=p['edge'],highlightthickness=1,padx=8,pady=6)
        output_actions.pack(fill='x',pady=(7,2))
        output_heading=tk.Frame(output_actions,bg=p['well']);output_heading.pack(fill='x')
        tk.Label(output_heading,text='Ausgabesteuerung',bg=p['well'],fg=INK,font=('TkDefaultFont',10,'bold')).pack(side='left')
        self.output_info_button=Action(output_heading,'',self.output_control_info,p,width=28,height=28,icon='info')
        self.output_info_button.pack(side='right')
        output_buttons=tk.Frame(output_actions,bg=p['well']);output_buttons.pack(fill='x',pady=(4,0))
        self.output_take_button=Action(output_buttons,'Übernehmen',lambda:self.guarded(self.take_outputs),p,'primary',width=110,height=34)
        self.output_take_button.pack(side='left',fill='x',expand=True,padx=(0,4))
        self.output_release_button=Action(output_buttons,'Freigeben',lambda:self.guarded(self.release_outputs),p,'outline',width=101,height=34)
        self.output_release_button.pack(side='left',fill='x',expand=True)
        self.media_controls=ttk.Frame(live_info)
        self.media_controls.columnconfigure(0,weight=1)
        media_buttons=ttk.Frame(self.media_controls);media_buttons.pack(fill='x')
        self.media_pause_button=ttk.Button(media_buttons,text='Pause',command=self.pause_media)
        self.media_pause_button.pack(side='left')
        ttk.Button(media_buttons,text='Stopp',command=self.stop_media_live).pack(side='left',padx=3)
        self.media_loop=tk.BooleanVar(master=self.r,value=False)
        ttk.Checkbutton(media_buttons,text='Loop',variable=self.media_loop,command=self.set_media_loop).pack(side='left')
        volume=ttk.Frame(self.media_controls);volume.pack(fill='x')
        ttk.Label(volume,text='Lautstärke').pack(side='left')
        self.media_volume=tk.DoubleVar(master=self.r,value=1.0)
        ttk.Scale(volume,from_=0,to=1,variable=self.media_volume,command=self.set_media_volume).pack(side='left',fill='x',expand=True,padx=4)
        self.preview_format_text=tk.StringVar(master=self.r,value='VORBEREITEN')
        tk.Label(monitor,textvariable=self.preview_format_text,bg=PANEL,fg=MUTED,font=('TkDefaultFont',13,'bold')).grid(row=0,column=0,sticky='w',pady=(0,8))
        self.preview_frame=tk.Frame(monitor,bg=PANEL,padx=3,pady=3);self.preview_frame.grid(row=1,column=0,sticky='nsew')
        self.preview=SlideSurface(self.preview_frame,preview=True,width=240,height=95);self.preview.pack(fill='both',expand=True);self.preview.clear('Vorschau')
        self.direction_panels={}
        self.direction_format_text={}
        self.direction_selectors={}
        self.direction_secondary={}
        self.direction_monitor_choices={}
        for key,parent in [('live',self.live_frame),('preview',self.preview_frame)]:
            panel=tk.Frame(parent,bg=PANEL)
            label=tk.StringVar(master=self.r,value='')
            self.direction_format_text[key]=label
            tk.Label(panel,textvariable=label,bg=PANEL,fg=INK,font=('TkDefaultFont',10,'bold'),wraplength=155,justify='left').pack(anchor='w')
            combo=ttk.Combobox(panel,state='readonly',width=14)
            combo.bind('<<ComboboxSelected>>',lambda e,key=key:self.change_secondary_monitor(key,e.widget.current()))
            self.direction_selectors[key]=combo
            surface=SlideSurface(panel,preview=True,width=120,height=75);surface.pack(fill='both',expand=True);surface.clear()
            self.direction_panels[key]=(panel,surface)
        self.direction_live=False
        # Routing is edited in the plan context menu; keep only a quiet status.
        self.output_summary=tk.StringVar(value='Position auswählen')
        tk.Label(monitor,textvariable=self.output_summary,bg=PANEL,fg=MUTED,font=('TkDefaultFont',9),anchor='w',justify='left',wraplength=240).grid(row=2,column=0,sticky='ew',pady=(7,12))

        # Persistent transport bar: only the three important live actions.
        transport=tk.Frame(root,bg=PANEL,padx=12,pady=9);transport.grid(row=3,column=0,sticky='ew',pady=(12,0))
        tk.Label(transport,textvariable=self.status,bg=PANEL,fg=MUTED,anchor='w',wraplength=380,justify='left').pack(side='left',fill='x',expand=True)
        self.shortcut_buttons={}
        for action,label,fn,variant in [('black','Ausblenden',self.black,'danger'),('next','Nächste Folie',self.next,'normal'),('go','Live anzeigen',self.go,'primary')]:
            button=Action(transport,label,fn,p,variant,height=42)
            button.pack(side='right',padx=(8,0) if action=='black' else 4)
            self.shortcut_buttons[action]=button
        self.r.bind('<Control-o>',lambda e:self.open())
        self.r.bind('<Control-s>',lambda e:self.save())
        self.r.bind('<Control-z>',self.undo_shortcut)
        if sys.platform=='darwin':
            self.r.bind('<Command-o>',lambda e:self.open());self.r.bind('<Command-s>',lambda e:self.save());self.r.bind('<Command-z>',self.undo_shortcut)

        self.sync_developer_features()

    def show_add_menu(self,submenu=None):
        # Aqua dims disabled native menu entries regardless of the app theme.
        # Our floating menu uses real, non-interactive labels for group headings.
        button=self.add_button
        anchor=(button.winfo_rootx(),button.winfo_rooty()+button.winfo_height())
        groups=add_menu_groups(self)
        back=None;submenu_labels=set();items=[]
        if submenu is not None:
            entries=next((action for _,group in groups for label,action in group
                          if label==submenu and isinstance(action,list)),None)
            if entries is not None:
                back=lambda:self.show_add_menu()
                items=[(submenu,'‹ Zurück',back)]+[(submenu,label,action) for label,action in entries]
            else:submenu=None
        if submenu is None:
            for group,entries in groups:
                for label,action in entries:
                    if isinstance(action,list):
                        submenu_labels.add(label)
                        action=lambda name=label:self.show_add_menu(name)
                    items.append((group,label,action))
        return self.modern_menu(None,button,items,title='',anchor=anchor,compact=True,
                                submenu_labels=submenu_labels,back=back)

    def sync_developer_features(self):
        enabled=developer_features(self.cfg)
        # Close only a disabled module, never the other assistant or live output.
        controller=getattr(self,'speech_bible_controller',None)
        if controller is not None and not controller.closed:
            key='song_ai' if controller.lyrics else 'bible_live'
            if not enabled[key]:controller.close()
        tabs=self.workspace_tabs;workspace=self.bible_speech_workspace
        if enabled['bible_live']:
            if tabs.tab(workspace,'state')=='hidden':tabs.add(workspace)
        else:
            if tabs.select()==str(workspace):self.show_presentation_workspace()
            if tabs.tab(workspace,'state')!='hidden':tabs.hide(workspace)
        self.bible_editor_dock.sync_developer_visibility()
        if not enabled['song_ai']:self.clear_song_follow_status()

    def output_control_info(self):
        from output_ownership import OUTPUT_CONTROL_HELP
        mb.showinfo('Ausgabesteuerung',OUTPUT_CONTROL_HELP,parent=self.r)

    def apply_appearance_style(self):
        global BG,PANEL,WELL,RAISED,EDGE,INK,MUTED,ACCENT,ACTIVE,GREEN,RED,VIOLET
        cfg=getattr(self,'cfg',{})
        p=palette(self.appearance,cfg.get('plan_color_overrides') if isinstance(cfg,dict) else None)
        if hasattr(self,'ui_palette'):self.ui_palette.update(p)
        else:self.ui_palette=p
        BG,PANEL,WELL,RAISED,EDGE,INK,MUTED,ACCENT,ACTIVE,GREEN,RED,VIOLET=(p[k] for k in ('bg','panel','well','raised','edge','ink','muted','accent','active','green','red','accent'))
        self.r.configure(bg=BG)
        for opt,val in [('Listbox.background',WELL),('Listbox.foreground',INK),('Listbox.selectBackground',ACTIVE),
                        ('Text.background',WELL),('Text.foreground',INK),('Text.insertBackground',INK),('Text.selectBackground',ACTIVE),('Text.selectForeground','white'),('Text.relief','flat'),('Text.highlightThickness',1),('Text.highlightBackground',EDGE),('Text.highlightColor',ACCENT),('Listbox.selectForeground','white'),('Listbox.relief','flat'),('Listbox.highlightThickness',1),('Listbox.highlightBackground',EDGE),('Listbox.highlightColor',ACCENT),('Toplevel.background',PANEL)]:
            self.r.option_add('*'+opt,val)
        style=ttk.Style(self.r);style.theme_use('clam')
        style.configure('.',background=PANEL,foreground=INK,font=('TkDefaultFont',10))
        style.configure('TFrame',background=PANEL)
        style.configure('Workspace.TNotebook',background=PANEL,borderwidth=0,tabmargins=(0,0,0,3))
        # Clam's inherited selected-state padding overrides a plain configure()
        # and used to shrink the selected tab below the inactive tab. Define both
        # states locally, with the selected tab slightly taller in both themes.
        style.configure('Workspace.TNotebook.Tab',background=WELL,foreground=INK,
                        padding=(12,7,12,7),borderwidth=0,
                        bordercolor=EDGE,lightcolor=EDGE,darkcolor=EDGE)
        style.map('Workspace.TNotebook.Tab',
                  padding=[('selected',(12,9,12,8)),('!selected',(12,7,12,7))],
                  background=[('selected',ACCENT),('active',RAISED),('!selected',WELL)],
                  foreground=[('selected','white'),('!selected',INK)],
                  bordercolor=[('selected',ACCENT),('!selected',EDGE)],
                  lightcolor=[('selected',ACCENT),('!selected',EDGE)],
                  darkcolor=[('selected',ACCENT),('!selected',EDGE)])
        style.configure('TLabel',background=PANEL,foreground=INK)
        style.configure('DialogSection.TLabel',background=PANEL,foreground=ACCENT,font=('TkDefaultFont',11,'bold'))
        style.configure('SettingsGroup.TLabelframe',background=PANEL,bordercolor=EDGE,lightcolor=EDGE,darkcolor=EDGE,borderwidth=1,relief='solid')
        style.configure('SettingsGroup.TLabelframe.Label',background=PANEL,foreground=INK,font=('TkDefaultFont',12,'bold'))
        style.configure('SettingsField.TLabel',background=PANEL,foreground=INK,font=('TkDefaultFont',11,'bold'))
        style.configure('DialogMuted.TLabel',background=PANEL,foreground=MUTED,font=('TkDefaultFont',10))
        style.configure('TButton',background=WELL,foreground=INK,bordercolor=EDGE,lightcolor=WELL,darkcolor=WELL,borderwidth=0,padding=(11,8),relief='flat')
        style.map('TButton',background=[('active',RAISED),('pressed',p['selected'])])
        style.configure('Accent.TButton',background=ACCENT,foreground='white',font=('TkDefaultFont',11,'bold'),padding=(14,9))
        style.map('Accent.TButton',background=[('active',ACTIVE),('pressed',ACTIVE)])
        # Prominent, compact Bible module actions in the presentation footer.
        style.configure('BibleDock.TButton',background=ACCENT,foreground='white',
                        font=('TkDefaultFont',10,'bold'),padding=(12,8))
        style.map('BibleDock.TButton',background=[('pressed',ACTIVE),('active',ACTIVE)])
        style.configure('BibleLive.TButton',background=p['selected'],foreground=INK,
                        font=('TkDefaultFont',10,'bold'),padding=(12,8),
                        bordercolor=ACCENT,lightcolor=ACCENT,darkcolor=ACCENT,borderwidth=1)
        style.map('BibleLive.TButton',background=[('pressed',ACTIVE),('active',RAISED)],
                  foreground=[('pressed','white'),('!pressed',INK)])
        style.configure('Danger.TButton',background=p['danger'],foreground=RED,padding=(11,8))
        style.map('Danger.TButton',background=[('active',p['danger_hover'])])
        style.configure('TMenubutton',background=WELL,foreground=INK,arrowcolor=MUTED,padding=(10,8),relief='flat')
        style.map('TMenubutton',background=[('active',RAISED)])
        style.configure('Accent.TMenubutton',background=ACCENT,foreground='white',arrowcolor='white',font=('TkDefaultFont',10,'bold'),padding=(12,8),relief='flat')
        style.map('Accent.TMenubutton',background=[('active',ACTIVE),('pressed',ACTIVE)])
        style.configure('TCheckbutton',background=PANEL,foreground=INK,padding=(2,4),indicatorcolor=WELL)
        style.map('TCheckbutton',background=[('active',PANEL)],indicatorcolor=[('selected',ACCENT)])
        style.configure('TRadiobutton',background=PANEL,foreground=INK,padding=(2,4))
        style.configure('TCombobox',fieldbackground=WELL,background=WELL,foreground=INK,arrowcolor=INK,bordercolor=EDGE)
        style.map('TCombobox',fieldbackground=[('readonly',WELL)],foreground=[('readonly',INK)],selectbackground=[('readonly',WELL)],selectforeground=[('readonly',INK)])
        style.configure('TEntry',fieldbackground=WELL,foreground=INK,insertcolor=INK,bordercolor=EDGE)
        style.configure('Treeview',background=WELL,fieldbackground=WELL,foreground=INK,bordercolor=EDGE,lightcolor=EDGE,darkcolor=EDGE,rowheight=28)
        style.map('Treeview',background=[('selected',ACCENT)],foreground=[('selected','white')])
        style.configure('Treeview.Heading',background=RAISED,foreground=INK,bordercolor=EDGE,lightcolor=RAISED,darkcolor=RAISED,relief='flat',padding=(8,6))
        style.map('Treeview.Heading',background=[('active',WELL)],foreground=[('active',INK)])
        style.configure('TSpinbox',fieldbackground=WELL,foreground=INK,arrowcolor=INK)
        style.configure('Vertical.TScrollbar',background=RAISED,troughcolor=PANEL,bordercolor=PANEL,arrowcolor=MUTED,width=10)
        style.configure('Horizontal.TScale',background=PANEL,troughcolor=RAISED)
        self.r.option_add('*TCombobox*Listbox.background',WELL);self.r.option_add('*TCombobox*Listbox.foreground',INK)

    def edit_selected(self):
        i=self.idx()
        if i is None:return
        row=self.rows[i]
        if row.get('song'):self.edit_existing(row)
        elif row.get('kind')=='song':self.assign_song(row)
        elif row.get('kind')=='bible_reference':
            if ';' in row['reference']:self.edit_bible_reference_text(row)
            else:self.edit_bible_passage(row)
        elif row.get('kind')=='template':self.template_dialog(row=row)
        elif row.get('kind')=='note':self.note_editor(row)
        elif row.get('kind')=='countdown':self.add_countdown(row)
        elif row.get('kind')=='camera':self.camera_dialog(row)
        elif row.get('kind')=='media':self.media_settings(row)
        elif row.get('kind')=='combination':self.combination_dialog(row)
        elif row.get('kind')=='heading':self.heading_dialog(row)
        else:self.status.set('Wähle ein Lied oder eine Überschrift zum Bearbeiten')

    def choose_tile_size(self,name):
        if name not in self.tile_sizes:return
        previous=self.cfg['tile_size']
        self.tile_size.set(name)
        self.parts.set_size(self.tile_sizes[name]);self.cfg['tile_size']=name
        try:self.prefs()
        except Exception:
            self.cfg['tile_size']=previous
            self.tile_size.set(previous);self.parts.set_size(self.tile_sizes[previous])
            raise

    def show_song_follow_status(self,message,mode,can_apply):
        self.song_follow_mode.set('KI · '+mode);self.song_follow_message.set(message)
        self.song_follow_apply.configure(state='normal' if can_apply else 'disabled')
        if not self.song_follow_controls.winfo_manager():self.song_follow_controls.pack(fill='x',before=self.parts,pady=(0,5))

    def clear_song_follow_status(self):
        self.song_follow_controls.pack_forget();self.song_follow_apply.configure(state='disabled')

    def pause_song_follow(self):
        controller=getattr(self,'speech_bible_controller',None)
        if controller and controller.lyrics and not controller.closed:controller.mode.set('Manuell')

    def apply_song_follow(self):
        controller=getattr(self,'speech_bible_controller',None)
        if controller and controller.lyrics and not controller.closed:self.guarded(controller.apply_song)

    def slide_switch_settings(self,parent=None):
        w=self.dialog_window('Folienschaltung','Festlegen, wie Folien mit der Maus live geschaltet werden.',(600,380),parent=parent)
        body=ttk.Frame(w,padding=20);body.pack(fill='both',expand=True)
        enabled=tk.BooleanVar(master=w,value=single_click_live_enabled(self.cfg))
        ttk.Checkbutton(body,text='Ein Klick schaltet Folien live',variable=enabled).pack(anchor='w')
        ttk.Label(body,text='Aktiviert: Ein Klick sendet live. Umschalt + Klick bereitet vor.',
            style='DialogMuted.TLabel',wraplength=510,justify='left').pack(fill='x',padx=(24,0),pady=(8,4))
        ttk.Label(body,text='Deaktiviert: Ein Klick bereitet vor. Doppelklick sendet live.',
            style='DialogMuted.TLabel',wraplength=510,justify='left').pack(fill='x',padx=(24,0))
        buttons=ttk.Frame(body);buttons.pack(side='bottom',fill='x')
        def save():
            self.choose_single_click_live(enabled.get())
            w.destroy()
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=(8,0))
        ttk.Button(buttons,text='Speichern',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')

    def choose_single_click_live(self,enabled):
        previous=self.cfg.get('single_click_live')
        had_key='single_click_live' in self.cfg
        self.cfg['single_click_live']=bool(enabled)
        try:self.prefs()
        except Exception:
            if had_key:self.cfg['single_click_live']=previous
            else:self.cfg.pop('single_click_live',None)
            raise

    def switch_appearance(self):
        old=dict(self.ui_palette)
        self.appearance='dark' if self.appearance=='light' else 'light'
        self.cfg['appearance']=self.appearance
        self.apply_appearance_style()
        p=self.ui_palette
        # Recolor operator widgets in place; never rebuild or touch output surfaces.
        def recolor(widget):
            if isinstance(widget,tk.Toplevel):
                # Only standard operator dialogs opt in; live output windows
                # must never be recolored or rebuilt when changing the UI.
                refresh=getattr(widget,'_refresh_dialog_palette',None)
                if refresh:refresh()
                refresh_settings=getattr(widget,'_refresh_settings_palette',None)
                if refresh_settings:refresh_settings()
                return
            if isinstance(widget,SlideSurface):
                if widget.preview_mode:widget.draw()
                return
            if not isinstance(widget,ttk.Widget):
                changes={}
                for option in ('background','foreground','activebackground','activeforeground',
                               'selectbackground','selectforeground','insertbackground',
                               'highlightbackground','highlightcolor','disabledforeground'):
                    if option not in widget.keys():continue
                    value=str(widget.cget(option)).lower()
                    roles=('ink','muted','accent','red','green','active') if 'foreground' in option else ('bg','panel','well','raised','edge','accent','active','selected','danger','danger_hover','red','ink')
                    for role in roles:
                        if value==old[role].lower():
                            changes[option]=p[role];break
                if changes:widget.configure(**changes)
            if isinstance(widget,(Action,SourceSwitch,AudioSeekBar)):
                widget.configure(bg=widget.master.cget('bg'))
                widget.draw()
            if isinstance(widget,AudioMeter):widget.redraw_palette()
            for child in widget.winfo_children():recolor(child)
        for child in self.r.winfo_children():recolor(child)
        self.appearance_selection.set('Dunkel' if self.appearance=='dark' else 'Hell')
        self.appearance_button.draw()
        try:self.update_header_logo()
        except (OSError,tk.TclError):pass # Branding must not prevent saving the appearance.
        self.list.schedule()
        self.parts.mark_live(self.parts.live_row,self.parts.live_index)
        self.prefs()

    def make_list(self,parent,size):
        f=tk.Frame(parent,bg=WELL);f.pack(fill='both',expand=True)
        l=tk.Listbox(f,bg=WELL,fg=INK,selectbackground=ACTIVE,selectforeground='white',borderwidth=0,
                     highlightthickness=0,exportselection=False,activestyle='none',font=('TkDefaultFont',size),height=4,width=15)
        l.pack(side='left',fill='both',expand=True)
        sb=ttk.Scrollbar(f,orient='vertical',command=l.yview);sb.pack(side='right',fill='y');l.configure(yscrollcommand=sb.set)
        return l

    def brand_paths(self):
        assets=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'
        return assets/'logo.png',assets/'app-icon.png'
    def update_logo(self):
        from PIL import Image,ImageTk
        p,bundled_icon=self.brand_paths()
        if not p.is_file() and not bundled_icon.is_file():return
        try:
            # Official emblem for the application/window; full wordmark on About.
            iconpath=bundled_icon if bundled_icon.is_file() else p
            if sys.platform=='darwin':
                # Runtime and bundle use the same rounded master. In a frozen
                # app the bundle already supplies the native icon.
                macpath=bundled_icon.with_name('mac-app-icon.png')
                if macpath.is_file():
                    try:
                        from AppKit import NSApplication, NSImage
                        native=NSImage.alloc().initWithContentsOfFile_(str(macpath))
                        if native is None:raise ValueError('App-Symbol fehlt')
                        NSApplication.sharedApplication().setApplicationIconImage_(native)
                        self.native_brand_icon=native
                    except Exception:
                        # Keep the bundle icon rather than override it with an
                        # incompatible square Tk icon.
                        if not getattr(sys,'frozen',False):
                            with Image.open(macpath) as image:icon=image.convert('RGBA')
                            icon.thumbnail((128,128))
                            self.brand_icon=ImageTk.PhotoImage(icon,master=self.r)
                            self.r.iconphoto(True,self.brand_icon)
            else:
                with Image.open(iconpath) as image:icon=image.convert('RGBA')
                icon.thumbnail((128,128))
                self.brand_icon=ImageTk.PhotoImage(icon,master=self.r)
                self.r.iconphoto(True,self.brand_icon)
            self.update_header_logo()
        except Exception as e:self.status.set('Logo konnte nicht geladen werden: '+str(e))
    def update_header_logo(self):
        from PIL import Image,ImageTk
        p,bundled_icon=self.brand_paths()
        path=bundled_icon if bundled_icon.is_file() else p
        if not path.is_file():return
        with Image.open(path) as image:im=header_brand_image(image,self.appearance=='dark')
        self.brand_image=ImageTk.PhotoImage(im,master=self.r)
        self.logo_slot.config(image=self.brand_image,text='')
    def about(self):
        from PIL import Image,ImageTk
        w=self.dialog_window('Über Worship Studio','Dein Gottesdienst. Ein Arbeitsbereich.')
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        p,_=self.brand_paths()
        if p.is_file():
            with Image.open(p) as image:im=image.convert('RGB')
            im.thumbnail((280,280))
            photo=ImageTk.PhotoImage(im,master=w)
            label=tk.Label(f,image=photo,bg=PANEL);label.image=photo;label.pack()
        ttk.Label(f,text='Worship Studio 0.17.52',font=('TkDefaultFont',16,'bold')).pack(pady=(8,4))
        ttk.Label(f,text='Interne Testversion · Windows und macOS').pack()
        ttk.Button(f,text='Schließen',command=w.destroy).pack(pady=(12,0))

    def new_plan(self):
        if self.rows and not mb.askyesno('Neuer Ablauf','Aktuellen Ablauf durch einen leeren Ablauf ersetzen? Vorher ggf. speichern.',parent=self.r):return
        self.record_undo('Neuen Ablauf erstellt');self.rows=[];self.refresh();self.status.set('Neuer Ablauf')

    def record_undo(self,action,previous=None):
        self.undo_rows=copy.deepcopy(self.rows) if previous is None else previous
        self.undo_action=action;self.undo_index=self.idx()
        self.undo_button.configure(state='normal')

    def clear_undo(self):
        self.undo_rows=None;self.undo_action='';self.undo_index=None
        self.undo_button.configure(state='disabled')

    def undo_shortcut(self,event):
        if event.widget.winfo_class() in ('Entry','TEntry','Text','TCombobox','Spinbox','TSpinbox'):return
        self.undo();return 'break'

    def undo(self):
        if self.undo_rows is None:return
        action=self.undo_action
        if not mb.askyesno('Aktion rückgängig machen',f'Folgende Aktion rückgängig machen?\n\n{action}\n\nDie laufende Live-Ausgabe bleibt unverändert.',parent=self.r,default=mb.NO):return
        self.rows=self.undo_rows;index=self.undo_index
        self.clear_undo();self.refresh(index if index is not None and index<len(self.rows) else (0 if self.rows else None))
        self.status.set('Rückgängig: '+action)

    def import_image(self,p):
        from PIL import Image
        src=Path(p)
        if src.suffix.lower() not in IMAGE_SUFFIXES:raise ValueError('Bildformat nicht unterstützt')
        with Image.open(src) as im:im.verify()
        media=working_home(self)/'media';media.mkdir(exist_ok=True)
        dst=media/(uuid.uuid4().hex+src.suffix.lower());shutil.copy2(src,dst)
        import json
        meta=media/(dst.name+'.json')
        meta.write_text(json.dumps({'title':src.stem},ensure_ascii=False),encoding='utf-8')
        return dst
    def media_title(self,p):
        import json
        meta=p.parent/(p.name+'.json')
        try:return json.loads(meta.read_text(encoding='utf-8'))['title']
        except (OSError,ValueError,KeyError,TypeError):
            for row in self.rows:
                if row.get('kind')=='image' and row.get('path')==str(p):return row.get('title',p.stem)
            return p.stem
    def add_presentation(self):
        import queue,threading
        if getattr(self,'presentation_import_busy',False):
            mb.showinfo('PowerPoint-Import','Ein Import läuft bereits.',parent=self.r);return
        path=fd.askopenfilename(parent=self.r,title='PowerPoint importieren',filetypes=[('PowerPoint / PDF','*.pptx *.ppt *.pdf'),('PowerPoint','*.pptx *.ppt'),('PDF','*.pdf')])
        if not path:return
        from presentation_import import choose_presentation_mode,import_with_mode
        mode=choose_presentation_mode(self.r,path)
        if mode is None:return
        native=mode=='native'
        plan=self.rows
        selected=self.idx()
        anchor=plan[selected] if selected is not None else None
        self.presentation_import_busy=True
        w=self.dialog_window('PowerPoint importieren','Die Originaldatei wird für die native Wiedergabe kopiert.' if native else 'Die Folien werden als Bilder gespeichert. PowerPoint oder LibreOffice wird bei Bedarf zur Konvertierung verwendet.',(620,380))
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        ttk.Label(f,text=Path(path).name,wraplength=550).pack(anchor='w',pady=(0,12))
        progress=ttk.Progressbar(f,mode='indeterminate');progress.pack(fill='x');progress.start(15)
        ttk.Label(f,text='Import läuft – die bisherige Live-Ausgabe bleibt unverändert.',wraplength=550,style='DialogMuted.TLabel').pack(anchor='w',pady=12)
        # Do not lock the control surface while Office is converting.
        w.protocol('WM_DELETE_WINDOW',w.withdraw)
        w.bind('<Escape>',lambda e:w.withdraw())
        ttk.Button(f,text='Fenster ausblenden',command=w.withdraw).pack(anchor='e',pady=8)
        result=queue.Queue(maxsize=1)
        def work():
            try:
                from media_library import import_medium,media_row
                result.put((True,media_row(import_medium(path,working_home(self),self.import_image,
                    lambda source,home:import_with_mode(source,home,mode)))))
            except Exception as exc:result.put((False,str(exc)))
        def poll():
            try:ok,value=result.get_nowait()
            except queue.Empty:
                w.after(100,poll);return
            self.presentation_import_busy=False
            progress.stop();w.destroy()
            if ok:
                def insert():
                    from plan_groups import insertion_index
                    import copy
                    if self.rows is not plan:
                        if not mb.askyesno('PowerPoint-Import','Der Ablauf wurde gewechselt. Präsentation in den aktuellen Ablauf einfügen?',parent=self.r):return
                    current=self.idx()
                    current_row=self.rows[current] if current is not None else None
                    index=next((i for i,r in enumerate(self.rows) if r is anchor),None)
                    pos=insertion_index(self.rows,index)
                    self.record_undo('PowerPoint-Präsentation hinzugefügt: '+value.get('title',''));self.rows.insert(pos,value)
                    # Preserve a different selection if the operator continued working.
                    chosen=next((i for i,r in enumerate(self.rows) if r is current_row),None)
                    self.refresh(pos if current_row is anchor or chosen is None else chosen)
                    from media_library import queue_recent_media
                    queue_recent_media(self,value)
                    self.status.set(f'PowerPoint-Import · {value.get("slide_count",len(value.get("pages",[])))} Folien')
                self.guarded(insert)
            else:mb.showerror('PowerPoint-Import',value,parent=self.r)
        threading.Thread(target=work,daemon=True,name='worship-presentation-import').start()
        w.after(100,poll)

    def add_image(self):
        p=fd.askopenfilename(parent=self.r,title='Bild hinzufügen',filetypes=[('Bilddatei','*.png *.jpg *.jpeg *.bmp *.webp *.gif')])
        if not p:return
        def add():
            dst=self.import_image(p);self.append({'title':Path(p).stem,'kind':'image','path':str(dst)})
        self.guarded(add)
    def media_library(self):
        from media_dialog import open_media_library
        open_media_library(self)

    def media_settings(self,row):
        from media_library import playback_options
        volume,loop=playback_options(row)
        w=self.dialog_window('Medien-Einstellungen','Die Werte gelten beim nächsten Live-Anzeigen. Die aktuelle Wiedergabe bleibt unverändert.',(560,350))
        box=ttk.Frame(w,padding=18);box.pack(fill='both',expand=True)
        amount=tk.DoubleVar(master=w,value=volume);repeat=tk.BooleanVar(master=w,value=loop)
        ttk.Label(box,text='Lautstärke').pack(anchor='w')
        ttk.Scale(box,from_=0,to=1,variable=amount).pack(fill='x',pady=(5,12))
        ttk.Checkbutton(box,text='Endlosschleife',variable=repeat).pack(anchor='w')
        def save():
            i=next((i for i,item in enumerate(self.rows) if item is row),None)
            if i is None:raise ValueError('Medium nicht mehr im Ablauf vorhanden.')
            self.record_undo('Medien-Einstellungen geändert: '+row['title'])
            row['volume']=amount.get();row['loop']=repeat.get();self.refresh(i);w.destroy()
        ttk.Button(box,text='Speichern',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='bottom',anchor='e')
    def add_countdown(self,row=None):
        from countdown_dialog import open_countdown_dialog
        open_countdown_dialog(self,row)

    def countdown_deadline(self,row):
        import datetime
        deadlines=getattr(self,'countdown_deadlines',None)
        if deadlines is None:self.countdown_deadlines=deadlines={}
        key=id(row)
        if key not in deadlines:
            seconds=int(row['seconds'])
            if row.get('end_time'):
                now=datetime.datetime.now()
                date=datetime.date.fromisoformat(row['end_date']) if row.get('end_date') else now.date()
                target=datetime.datetime.combine(date,datetime.time.fromisoformat(row['end_time']))
                seconds=max(0,(target-now).total_seconds())
            deadlines[key]=(row,time.monotonic()+seconds)
        return deadlines[key][1]

    def preflight(self):
        w=self.dialog_window('Ablaufprüfung','Prüfe fehlende Inhalte vor dem Gottesdienst.',(740,480))
        issues=check_plan(self.rows,self.resolve_bible,self.section_key,self.output_profiles)
        from song_settings import song_font_warnings
        issues.extend(song_font_warnings(w,self.rows,self.cfg,self.output_profiles,self.font.get(),self.size.get(),{k:v.get() for k,v in self.headers.items()}))
        h=tk.Label(w,text=f'{len(issues)} Hinweise bei {len(self.rows)} Positionen',font=('TkDefaultFont',15,'bold'),bg=PANEL,fg=INK)
        h.pack(anchor='w',padx=14,pady=12)
        l=self.make_list(w,11)
        for i,msg in issues:l.insert('end',f'{i+1:02d}  {self.rows[i].get("title","")}  —  {msg}')
        if not issues:l.insert('end','Keine bekannten Inhaltsprobleme gefunden.')
        def jump(e=None):
            if issues and l.curselection():
                i=issues[l.curselection()[0]][0];self.list.selection_clear(0,'end');self.list.selection_set(i);self.list.see(i);self.select();w.destroy()
        l.bind('<Double-Button-1>',jump)
        tk.Label(w,text='Kamera, Bildschirme und OBS müssen separat praktisch geprüft werden.',bg=PANEL,fg=MUTED,wraplength=580).pack(padx=10,pady=10)
        ttk.Button(w,text='Position öffnen',command=jump,style='Accent.TButton').pack(pady=(0,10))

    def stop_timer(self):
        self.live_countdown_row=None;self.countdown_outputs=[]
        if self.timer_job is not None:self.r.after_cancel(self.timer_job);self.timer_job=None

    def start_timer(self,seconds,active,bg,fg,deadline=None,layout=None,image=None):
        if deadline is None:deadline=time.monotonic()+seconds
        style=countdown_layout(layout);family=self.font.get();self.countdown_outputs=list(active)
        def tick():
            self.timer_job=None;n=max(0,deadline-time.monotonic());s=format_timer(n)
            for name in active:
                if name in self.windows and self.windows[name][0].winfo_exists():
                    self.windows[name][1].countdown_slide(s,bg,fg,family,style,image)
            monitor=getattr(self,'live_output_id',self.monitor_output)
            if monitor in active:
                self.live.countdown_slide(s,bg,fg,family,style,image)
            if n>0:self.timer_job=self.r.after(200,tick)
        tick()

    def draw_image(self,view,path):
        from PIL import Image,ImageOps
        with Image.open(path) as im:
            image=ImageOps.exif_transpose(im).convert('RGB');image.thumbnail((4096,4096))
        view.image_slide(image)
