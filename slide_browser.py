"""Responsive slide tiles, independent implementation for Worship Studio."""
import math
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from workspace_style import rounded, ellipsis
from tkinter import font as tkfont

from auto_scrollbar import needs_scroll, can_scroll
from font_size_controls import WHEEL_EVENTS, wheel_step
from editing_tools import section_color, contrast
from rich_notes import render_rich
from combination_tools import transparency_value, regions, blend_text_background
from slide_layout import slide_rect, draw_text_region, fit_static_image
from song_settings import overlay_text_color
from output_profiles import background_mode, background_direction
from template_tools import template_pages, draw_template
from countdown_layout import countdown_layout, countdown_image, draw_countdown_background, draw_countdown_text
from image_direction_tools import effective_direction, direction_enabled, direction_content, direction_background, song_background_path, output_mode, NO_IMAGE, DIRECTION_LABELS

def single_click_live_enabled(cfg):
    # Old settings must never silently change the live-trigger behavior.
    return cfg.get('single_click_live') is True

def grid_metrics(width, target, directed=False):
    cols=max(1,int((max(1,width)-12)/(target+12)))
    tile=max(1,(width-12*(cols+1))//cols)
    preview_height=max(62,round(max(1,tile-12)*9/16)+6)
    count=2 if directed is True else int(directed or 0)
    return cols,tile,(preview_height+44)*count+42 if count else preview_height+42

def grid_view_layout(width, height, scrollbar_width, target, count, directed=False):
    """Choose tile geometry against the full pane, not a changing canvas width."""
    def measure(w):
        cols,tile,rh=grid_metrics(w,target,directed)
        content_height=math.ceil(count/cols)*(rh+12)+12 if count else 0
        return cols,tile,rh,content_height

    cols,tile,rh,content_height=measure(width)
    if content_height<=height:
        return width,cols,tile,rh,content_height,False

    # Use the narrower geometry if the scrollbar is necessary. It may also
    # make the content fit on its own; in that case leave the bar hidden and
    # retain the slightly narrower tiles to avoid a resize/show/hide loop.
    narrow=max(1,width-scrollbar_width)
    cols,tile,rh,content_height=measure(narrow)
    return narrow,cols,tile,rh,content_height,content_height>height

def direction_tile_info(row,index,output='Beamer',setting='standard'):
    """Same inheritance and modes as the real output."""
    mapping=row.get('image_direction',{})
    value=effective_direction(mapping,index)
    mode,path=background_direction(*direction_content(dict(row,kind='song'),index,output),setting)
    image_capable=output_mode(row,output) in ('images','both')
    inherited=bool(image_capable and value and not mapping.get(str(index)))
    return mode,path or (value if image_capable and value in DIRECTION_LABELS else ''),inherited

def song_tile_content_key(row,index,output):
    mode,path=direction_content(row,index,output)
    return ('image+lyrics' if mode in ('both','background') else mode,path)

def song_tile_groups(row,index,profiles,selected,preferred,fixed_pair=False):
    """Group configured outputs by main slide content, not by formatting.

    Header, next-slide footer, font, positioning and output geometry are
    intentionally not compared: the grid is a slide browser, not a monitor.
    Only selected outputs participate in the grouping. Suppress black or
    inactive outputs beside real content; their state remains visible in
    the plan and the output monitors. If no content exists, keep one
    placeholder rather than rendering an empty tile.
    """
    if fixed_pair:
        # A mixed song needs stable physical slots even on slides with no
        # assigned image. Keep the two outputs distinct for the whole song.
        by_id={profile['id']:profile for profile in profiles if profile['id'] in selected}
        if 'Beamer' in by_id and 'Stage' in by_id:
            pair=[[by_id.pop(n)] for n in ('Beamer','Stage')]
            keys=[song_tile_content_key(row,index,g[0]['id']) for g in pair]
            for profile in by_id.values():
                key=song_tile_content_key(row,index,profile['id'])
                if key[0] in ('black','none'):continue
                if key in keys:pair[keys.index(key)].append(profile)
                else:keys.append(key);pair.append([profile])
            return pair
    groups={}
    for profile in profiles:
        if profile['id'] not in selected:continue
        key=song_tile_content_key(row,index,profile['id'])
        groups.setdefault(key,[]).append(profile)
    # Do not duplicate lyrics/images with an empty display panel.
    visible=[group for (mode,_),group in groups.items() if mode not in ('black','none')]
    if not visible:
        # Keep a meaningful placeholder if all selected outputs are blank.
        blank=groups.get(('black','')) or groups.get(('none',''))
        visible=[blank] if blank else []
    # Choose the usual preview output within each group, when available.
    return [sorted(group,key=lambda p:p['id']!=preferred) for group in visible]

def song_tile_layout(row,slide_count,profiles,selected,preferred):
    """Use a fixed Beamer/Stage pair only for genuinely mixed songs.

    Unassigned screens and songs with identical content on all slides keep
    the compact single-panel layout. No physical output routing is changed.
    """
    ids={p['id'] for p in profiles if p['id'] in selected}
    fixed=False
    if {'Beamer','Stage'}<=ids and direction_enabled(row):
        for i in range(slide_count):
            a,b=(song_tile_content_key(row,i,n) for n in ('Beamer','Stage'))
            if a!=b and a[0] not in ('black','none') and b[0] not in ('black','none'):
                fixed=True;break
    return [song_tile_groups(row,i,profiles,selected,preferred,fixed_pair=fixed) for i in range(slide_count)]

def song_tile_panel_count(row,slide_count,profiles,selected,preferred):
    if not direction_enabled(row):return 0
    return max(1,max(map(len,song_tile_layout(row,slide_count,profiles,selected,preferred)),default=0))

def song_tile_output(row,selected,preferred):
    return selected[0] if row and row.get('kind')=='song' and selected and preferred not in selected else preferred

def direction_tile_rects(x,y,tile,rh,count=2):
    bottom=y+rh-42
    height=(bottom-y-22*count)/count
    return tuple((x+6,y+25+i*(height+22),max(1,tile-12),max(1,height-3)) for i in range(count))

def draw_slide_footer(c,x,y,tile,bottom,row_bottom,label,bar,live,p,font,tag):
    """Keep the section color and reserve a separate red LIVE label."""
    rounded(c,x+6,bottom+5,x+tile-6,row_bottom-6,7,fill=bar,outline='',tags=(tag,'section-bar'))
    label_width=max(1,tile-26)
    if live:
        badge_width=font.measure('LIVE')+12
        right=x+tile-10
        left=right-badge_width
        rounded(c,left,bottom+10,right,row_bottom-11,4,fill='#B4233C',outline='',tags=(tag,'live-badge'))
        c.create_text((left+right)/2,bottom+20,text='LIVE',fill='#FFFFFF',font=font,tags=(tag,'live-badge-text'))
        label_width=max(0,left-(x+13)-5)
    if label_width:
        c.create_text(x+13,bottom+20,anchor='w',text=ellipsis(label,font,label_width),fill=contrast(bar),font=font,tags=(tag,'section-label'))

class SlideBrowser(tk.Frame):
    """Listbox-compatible selection with an optional visual grid.

    By default selection only prepares a slide. An explicit operator
    preference allows a single pointer click to request live presentation.
    """
    def __init__(self,parent,app):
        self.p=app.ui_palette;p=self.p
        super().__init__(parent,bg=p['panel'])
        self.app=app
        self.label_font=tkfont.Font(root=self,family='TkDefaultFont',size=10,weight='bold')
        self.meta_font=tkfont.Font(root=self,family='TkDefaultFont',size=9)
        self.mode='grid'
        self.target=175
        self.pending=None
        self.full_dirty=True;self.tile_markers={}
        self.song_tracking=None;self.song_line_items={};self.song_marked=[]
        self.live_row=None
        self.live_index=None
        self.photo=None
        self.scroll=ttk.Scrollbar(self,orient='vertical')
        self.canvas=tk.Canvas(self,bg=p['panel'],highlightthickness=0,takefocus=True,width=250,height=200)
        self.canvas.pack(side='left',fill='both',expand=True)
        self.native=tk.Listbox(self,bg=p['well'],fg=p['ink'],selectbackground=p['active'],selectforeground='white',
                               highlightthickness=0,borderwidth=0,exportselection=False,font=('TkDefaultFont',11))
        self.native.bind('<<ListboxSelect>>',self._notify)
        self.native.bind('<Button-1>',self._native_click)
        self.native.bind('<Double-Button-1>',self._native_double)
        self.canvas.bind('<Configure>',lambda e:self.schedule())
        self.canvas.bind('<Destroy>',self.cancel_render,add='+')
        self.canvas.bind('<Button-1>',self._click)
        self.canvas.bind('<Double-Button-1>',self._double)
        for k,d in [('Left',-1),('Right',1),('Up',-1),('Down',1)]:
            self.canvas.bind('<'+k+'>',lambda e,d=d,k=k:self._step(d,k in ('Up','Down')))
        self.canvas.bind('<Return>',lambda e:self.app.go())
        for sequence in WHEEL_EVENTS:self.canvas.bind(sequence,self._wheel)
        self.canvas.configure(yscrollcommand=self._grid_scroll,yscrollincrement=24)
        self.native.configure(yscrollcommand=self._native_scroll)
        self.scroll.configure(command=self.canvas.yview)

    def _show_scrollbar(self,visible,viewport):
        if visible:
            if self.scroll.winfo_manager()!='pack':
                self.scroll.pack(side='right',fill='y',before=viewport)
        elif self.scroll.winfo_manager()=='pack':
            self.scroll.pack_forget()

    def _grid_scroll(self,first,last):
        if self.mode=='grid':self.scroll.set(first,last)

    def _native_scroll(self,first,last):
        if self.mode!='grid':
            self.scroll.set(first,last)
            self._show_scrollbar(needs_scroll(first,last),self.native)

    def _grid_layout(self,directed):
        return grid_view_layout(self.winfo_width(),self.winfo_height(),
                                self.scroll.winfo_reqwidth(),self.target,
                                self.native.size(),directed)

    def set_mode(self,mode):
        if mode==self.mode:return
        self.scroll.pack_forget()
        self.mode=mode
        if mode=='grid':
            self.native.pack_forget();self.canvas.pack(side='left',fill='both',expand=True)
            self.scroll.configure(command=self.canvas.yview)
            self.schedule()
        else:
            self.canvas.pack_forget();self.native.pack(side='left',fill='both',expand=True)
            self.scroll.configure(command=self.native.yview)
            self._native_scroll(*self.native.yview())
            sel=self.curselection()
            if sel:self.native.see(sel[0])

    def set_size(self,value):
        self.target=int(float(value));self.schedule()

    def delete(self,*a):
        loader=vars(self.app).get('_preview_images')
        if loader is not None:loader.cancel('tiles')
        self.native.delete(*a);self.canvas.yview_moveto(0);self.schedule()
    def insert(self,*a):
        self.native.insert(*a);self.schedule()
    def selection_set(self,*a):
        self.native.selection_set(*a);self.schedule(markers_only=True)
        if self.curselection():self.see(self.curselection()[0])
    def selection_clear(self,*a):
        self.native.selection_clear(*a);self.schedule(markers_only=True)
    def curselection(self):
        return self.native.curselection()
    def directed_row(self):
        idx=self.app.idx()
        row=self.app.rows[idx] if idx is not None and 0<=idx<len(self.app.rows) else None
        return row if row and direction_enabled(row) else None
    def directed_count(self):
        row=self.directed_row()
        if row is None:return 0
        return song_tile_panel_count(row,len(self.app.slides),self.app.output_profiles,
                                     self.app.row_outputs(row),self.app.monitor_output)
    def see(self,index):
        self.native.see(index)
        if self.mode!='grid':return
        _,cols,_,rh,total,overflow=self._grid_layout(self.directed_count())
        if not overflow:return
        top=12+(int(index)//cols)*(rh+12)
        cur=self.canvas.canvasy(0);height=self.canvas.winfo_height()
        if top<cur:self.canvas.yview_moveto(top/total)
        elif top+rh>cur+height:self.canvas.yview_moveto(max(0,(top+rh-height)/total))
    def mark_live(self,row,index):
        self.live_row=row;self.live_index=index
        active=row is not None and index is not None
        self.app.live_frame.configure(bg=self.p['red'] if active else self.p['edge'])
        self.app.live_status_label.configure(fg=self.p['red'] if active else self.p['muted'])
        self.schedule(markers_only=True)
    def schedule(self,markers_only=False):
        if not markers_only:self.full_dirty=True
        if self.pending is None:self.pending=self.after_idle(self.run_scheduled_render)
    def run_scheduled_render(self):
        self.pending=None
        if self.full_dirty:self.render()
        else:self.refresh_markers()
    def cancel_render(self,event=None):
        loader=vars(self.app).get('_preview_images')
        if loader is not None:loader.cancel('tiles')
        if self.pending is not None:
            self.after_cancel(self.pending);self.pending=None
    def _notify(self,e=None):
        self.event_generate('<<ListboxSelect>>')
        self.schedule(markers_only=True)
    def _select(self,i):
        if not 0<=i<self.native.size():return False
        if self.curselection()!=(i,):
            self.native.selection_clear(0,'end');self.native.selection_set(i)
            self.see(i);self._notify()
        return True
    def _at(self,e):
        tags=self.canvas.gettags('current')
        for tag in tags:
            if tag.startswith('slide-'):return int(tag[6:])
        return None
    def _pointer_select(self,i,double=False,prepare_only=False):
        # Tk calls the single binding on the first press and the double
        # binding on the second. Never send live twice for a double click.
        single=single_click_live_enabled(self.app.cfg)
        if double and single:return False
        if i is None or not self._select(i):return False
        if not prepare_only and (double or single):self.app.go()
        return True
    def _click(self,e):
        self.canvas.focus_set()
        self._pointer_select(self._at(e),prepare_only=bool(getattr(e,'state',0)&1))
        return 'break'
    def _double(self,e):
        self._pointer_select(self._at(e),double=True,prepare_only=bool(getattr(e,'state',0)&1))
        return 'break'
    def _native_at(self,e):
        if not self.native.size():return None
        i=self.native.nearest(e.y)
        bounds=self.native.bbox(i)
        # nearest() also returns the last row for clicks in empty space.
        return i if bounds and bounds[1]<=e.y<bounds[1]+bounds[3] else None
    def _native_click(self,e):
        if not single_click_live_enabled(self.app.cfg):return None  # native selection
        self.native.focus_set()
        i=self._native_at(e)
        if i is not None:
            self.native.activate(i);self.native.selection_anchor(i)
            self._pointer_select(i,prepare_only=bool(getattr(e,'state',0)&1))
        return 'break'
    def _native_double(self,e):
        self._pointer_select(self._native_at(e),double=True,prepare_only=bool(getattr(e,'state',0)&1))
        return 'break'
    def _step(self,d,vertical):
        _,cols,_,_,_,_=self._grid_layout(self.directed_count())
        sel=self.curselection()
        if self.native.size():self._select(max(0,min(self.native.size()-1,(sel[0] if sel else 0)+d*(cols if vertical else 1))))
        return 'break'
    def _wheel(self,e):
        step=wheel_step(e)
        if step and can_scroll(self.canvas):self.canvas.yview_scroll(step,'units')
        return 'break'

    def draw_tile_image(self,image,rect,cover,tag,overlay=None):
        from PIL import Image,ImageTk,ImageOps
        x,y,w,h=rect
        size=(max(1,int(w)),max(1,int(h)))
        if cover:im=ImageOps.fit(image,size,Image.Resampling.BILINEAR)
        else:
            im=fit_static_image(image,size)
        if overlay:im=blend_text_background(im,*overlay)
        photo=ImageTk.PhotoImage(im,master=self.canvas);self.tile_photos.append(photo)
        self.canvas.create_image(x+w/2,y+h/2,image=photo,tags=tag)
    def draw_tile_file(self,path,rect,cover,tag,overlay=None,darken=False):
        """Create the image item now; replace its pixels asynchronously below text."""
        from PIL import ImageTk
        loader=vars(self.app).get('_preview_images')
        x,y,w,h=rect
        size=(max(1,int(w)),max(1,int(h)))
        if loader is None:
            from preview_images import PreviewCache
            image=PreviewCache().load(path,size,cover)
            if not cover:image=fit_static_image(image,size)
            if darken:image=direction_background(image)
            if overlay:image=blend_text_background(image,*overlay)
            photo=ImageTk.PhotoImage(image,master=self.canvas);self.tile_photos.append(photo)
            self.canvas.create_image(x+w/2,y+h/2,image=photo,tags=tag)
            return
        c=self.canvas
        item=c.create_image(x+w/2,y+h/2,tags=tag)
        def ready(image,error):
            if not c.winfo_exists() or not c.type(item):return
            if error:
                c.create_text(x+w/2,y+h/2,text='Bild fehlt',fill=self.p['red'],tags=tag)
                return
            if not cover:image=fit_static_image(image,size)
            if darken:image=direction_background(image)
            if overlay:image=blend_text_background(image,*overlay)
            photo=ImageTk.PhotoImage(image,master=c);self.tile_photos.append(photo)
            c.itemconfigure(item,image=photo)
        loader.request('tiles',item,path,size,ready,cover=cover)

    def draw_direction_tile(self,row,i,h,t,bg,fg,x,y,tile,rh,tag,count,groups):
        from PIL import Image,ImageOps
        c=self.canvas;p=self.p
        profiles=self.app.output_profiles
        selected=self.app.row_outputs(row)
        if not groups and profiles:
            # Preserve a single planning placeholder when no output is assigned.
            groups=[[next((p for p in profiles if p['id']==self.app.monitor_output),profiles[0])]]
        rects=direction_tile_rects(x,y,tile,rh,count)
        for group,rect in zip(groups,rects):
            profile=group[0];n=profile['id']
            mode,value,inherited=direction_tile_info(row,i,n,background_mode(profiles,n)) if n in selected else ('none','',False)
            name={'black':'Schwarz','lyrics':'Liedtext','none':'Keine Ausgabe'}.get(mode,'')
            if value==NO_IMAGE:
                name='Kein Bild' if mode=='black' else 'Kein Bild + Liedtext'
            if mode in ('image','both','background'):
                try:name=self.app.media_title(Path(value))
                except Exception:name=Path(value).name
                if mode in ('both','background'):name+=' + Liedtext'
            caption=' / '.join(p['name'] for p in group)+' · '+('wie zuvor · ' if inherited else '')+name
            rx,ry,rw,rh=rect
            c.create_text(rx+3,ry-10,anchor='w',text=ellipsis(caption,self.meta_font,rw-6),fill=p['ink'],font=self.meta_font,tags=tag)
            rounded(c,rx,ry,rx+rw,ry+rh,6,fill='#07070b',outline='',tags=tag)
            sx,sy,sw,sh=slide_rect(*rect)
            if mode=='none':
                c.create_text(sx+sw/2,sy+sh/2,text='Keine Ausgabe',fill=p['muted'],font=self.meta_font,tags=tag)
                continue
            if mode in ('image','both','background'):
                try:
                    self.draw_tile_file(value,(sx,sy,sw,sh),mode=='background',tag,darken=mode in ('both','background'))
                except Exception:
                    c.create_text(sx+sw/2,sy+sh/2,text='Bild fehlt',fill='#FFB6C1',font=self.meta_font,tags=tag)
                    continue
            if mode in ('lyrics','both','background'):
                payload=self.app.slide_payload(row,h,t,bg,fg,n,i)
                if mode in ('both','background'):payload=(*payload[:3],overlay_text_color(payload),*payload[4:])
                self.rich_fonts.extend(draw_text_region(c,payload,sx,sy,sw,sh,sw/960,row.get('rich_runs'),mode not in ('both','background'),tags=(tag,),body_lines=self.song_line_items.setdefault(i,[])))
    def tracking_result(self,current):
        tracking=self.song_tracking
        if tracking is None:return None
        row,index,result=tracking
        return result if row is current and row is self.live_row and index==self.live_index and self.curselection()==(index,) else None

    def set_song_tracking(self,row,index,result):
        self.song_tracking=(row,index,result)
        self.refresh_song_tracking()
        if self.mode!='grid':self.refresh_native_markers(row)

    def clear_song_tracking(self):
        self.song_tracking=None
        self.refresh_song_tracking()
        if self.mode!='grid' and self.native.winfo_exists():
            i=self.app.idx();self.refresh_native_markers(self.app.rows[i] if i is not None else None)

    @staticmethod
    def dim_lyric(fg,bg):
        try:return '#'+''.join(f'{round(int(fg[i:i+2],16)*.45+int(bg[i:i+2],16)*.55):02x}' for i in (1,3,5))
        except (ValueError,TypeError):return '#89959C'

    def refresh_song_tracking(self):
        # Only the operator's canvas text items are modified. Updating an
        # alignment must not redraw/decode every slide or change live output.
        c=self.canvas
        if not c.winfo_exists():return
        c.delete('song-follow-overlay')
        for item,fg in self.song_marked:
            if c.type(item):c.itemconfigure(item,fill=fg)
        self.song_marked=[]
        if self.mode!='grid' or self.song_tracking is None:return
        i=self.app.idx();row=self.app.rows[i] if i is not None else None
        result=self.tracking_result(row)
        if result is None:return
        index=self.live_index
        marker=self.tile_markers.get(index)
        if marker is not None:
            _,x,y,tile,bottom,row_bottom,_,_,tag,_,_=marker
            if result.total and result.position:
                for item,start,end,fg,bg in self.song_line_items.get(index,[]):
                    if start==end or not c.type(item):continue
                    if end<result.position:
                        c.itemconfigure(item,fill=self.dim_lyric(fg,bg));self.song_marked.append((item,fg))
                    elif start<result.position<=end:
                        bounds=c.bbox(item)
                        if bounds:
                            a,b,d,e=bounds
                            box=c.create_rectangle(a-2,b-1,d+2,e+1,fill='#08755E',outline='',tags=(tag,'song-follow-overlay'))
                            c.tag_lower(box,item)
                        c.itemconfigure(item,fill='#FFFFFF');self.song_marked.append((item,fg))
                left=x+7;right=x+tile-7;yy=bottom-5
                c.create_rectangle(left,yy,right,yy+4,fill='#263C43',outline='',tags=(tag,'song-follow-overlay'))
                c.create_rectangle(left,yy,left+(right-left)*min(1,result.position/result.total),yy+4,fill='#38C795',outline='',tags=(tag,'song-follow-overlay'))
        upcoming=result.suggested if result.suggested is not None else result.next_index
        if upcoming is not None and upcoming!=index and upcoming in self.tile_markers:
            _,x,y,tile,bottom,row_bottom,_,_,tag,_,_=self.tile_markers[upcoming]
            c.create_rectangle(x+2,y+2,x+tile-2,row_bottom-2,outline='#D99A36',width=2,tags=(tag,'song-follow-overlay'))
            label='VORSCHLAG' if result.suggested is not None else 'ALS NÄCHSTES'
            width=min(tile-12,self.meta_font.measure(label)+12)
            if width>24:
                label=ellipsis(label,self.meta_font,width-8)
                right=x+tile-8;left=right-width
                badge_y=y+28 if direction_enabled(row) else y+5
                rounded(c,left,badge_y,right,badge_y+19,4,fill='#946213',outline='',tags=(tag,'song-follow-overlay'))
                c.create_text((left+right)/2,badge_y+9,text=label,fill='#FFFFFF',font=self.meta_font,tags=(tag,'song-follow-overlay'))

    def refresh_native_markers(self,current):
        p=self.p;result=self.tracking_result(current)
        upcoming=(result.suggested if result.suggested is not None else result.next_index) if result else None
        for i in range(self.native.size()):
            live=current is not None and current is self.live_row and i==self.live_index
            self.native.itemconfigure(i,background=p['danger'] if live else '#F4D59A' if i==upcoming else p['well'],foreground=p['red'] if live else '#563A0A' if i==upcoming else p['ink'],selectbackground=p['red'] if live else p['active'],selectforeground=p['white'])
    def refresh_markers(self):
        rowidx=self.app.idx()
        row=self.app.rows[rowidx] if rowidx is not None else None
        self.refresh_native_markers(row)
        if self.mode!='grid':return
        selected=self.curselection()
        p=self.p;c=self.canvas
        for i,(background,x,y,tile,bottom,row_bottom,label,bar,tag,was_selected,was_live) in self.tile_markers.items():
            sel=bool(selected and selected[0]==i)
            live=row is not None and row is self.live_row and i==self.live_index
            if (sel,live)==(was_selected,was_live):continue
            c.itemconfigure(background,fill=p['danger'] if live else p['selected'] if sel else p['well'],
                outline=p['red'] if live else p['accent'] if sel else p['edge'],width=3 if live else 2 if sel else 1)
            if live!=was_live:
                for item in c.find_withtag(tag):
                    if any(t in c.gettags(item) for t in ('section-bar','section-label','live-badge','live-badge-text')):
                        c.delete(item)
                draw_slide_footer(c,x,y,tile,bottom,row_bottom,label,bar,live,p,self.label_font,tag)
            self.tile_markers[i]=(background,x,y,tile,bottom,row_bottom,label,bar,tag,sel,live)
        self.refresh_song_tracking()
    def render(self):
        # A direct render also consumes any previously queued redraw.
        self.cancel_render()
        self.full_dirty=False;self.tile_markers={};self.song_line_items={};self.song_marked=[]
        p=self.p
        rowidx=self.app.idx()
        current=self.app.rows[rowidx] if rowidx is not None else None
        self.refresh_native_markers(current)
        if self.mode!='grid':return
        c=self.canvas;c.delete('all');self.tile_photos=[];self.rich_fonts=[]
        if self.winfo_width()<45 or self.winfo_height()<2:return
        directed_row=self.directed_row()
        layout=song_tile_layout(directed_row,len(self.app.slides),self.app.output_profiles,
                                self.app.row_outputs(directed_row),self.app.monitor_output) if directed_row is not None else []
        directed=max(1,max(map(len,layout),default=0)) if directed_row is not None else 0
        width,cols,tile,rh,content_height,overflow=self._grid_layout(directed)
        n=self.native.size()
        self._show_scrollbar(overflow,c)
        height=max(self.winfo_height(),content_height)
        c.configure(scrollregion=(0,0,width,height))
        if not overflow:c.yview_moveto(0)
        if not n:
            c.create_text(width/2,80,text='Wähle einen Programmpunkt,\num seine Folien zu sehen.',fill=p['muted'],justify='center',font=self.label_font)
            return
        selected=self.curselection()
        rowidx=self.app.idx()
        row=self.app.rows[rowidx] if rowidx is not None else None
        bg,fg=self.app.colors()
        output=song_tile_output(row,self.app.row_outputs(row) if row and row.get('kind')=='song' else [],self.app.monitor_output)
        self.photo=None
        self.rich_fonts=[];self.tile_photos=[]
        image=None;image_path=None
        templates=[]
        if row and row.get('kind')=='template':
            try:templates=template_pages(row)
            except Exception:pass
        deck=row.get('pages',[]) if row and row.get('kind')=='presentation' else []
        if row and row.get('kind')=='native_presentation':
            from native_powerpoint import native_preview_pages
            deck=native_preview_pages(row)
        if row:
            visual=row.get('visual',{}) if row.get('kind')=='combination' else row
            if song_background_path(row) and not directed and background_mode(self.app.output_profiles,output)!='text':
                image_path=song_background_path(row)
            elif visual.get('kind')=='image':
                image_path=visual.get('path')
            elif visual.get('kind')=='countdown':
                try:image=countdown_image(countdown_layout(visual.get('countdown_layout')))
                except ValueError:pass
            elif visual.get('kind')=='media':
                from media_library import poster
                try:
                    path=poster(visual['path'])
                    if path:image_path=path
                except Exception:pass
            elif visual.get('kind')=='camera' and row.get('kind')=='combination':
                session=self.app.combo_session
                if session and session['row'] is row:image=session['image']
        for i,(h,t) in enumerate(self.app.slides[:n]):
            x=12+(i%cols)*(tile+12);y=12+(i//cols)*(rh+12);bottom=y+rh-42
            tag='slide-'+str(i);live=row is not None and row is self.live_row and i==self.live_index
            sel=bool(selected and selected[0]==i)
            outline=p['red'] if live else p['accent'] if sel else p['edge']
            background=rounded(c,x,y,x+tile,y+rh,12,fill=p['danger'] if live else p['selected'] if sel else p['well'],outline=outline,width=3 if live else 2 if sel else 1,tags=tag)
            if directed:
                self.draw_direction_tile(row,i,h,t,bg,fg,x,y,tile,rh,tag,directed,layout[i])
            else:
                rounded(c,x+6,y+6,x+tile-6,bottom,8,fill='#07070b',outline='',tags=tag)
            sx,sy,sw,sh=slide_rect(x+6,y+6,max(1,tile-12),max(1,bottom-y-6))
            scale=sw/960
            if row and not directed:
                if row.get('kind')=='template':
                    if i<len(templates):self.rich_fonts.extend(draw_template(c,templates[i],(sx,sy,sw,sh),tags=(tag,)))
                elif row.get('kind')=='presentation' or row.get('kind')=='native_presentation' and deck:
                    try:
                        self.draw_tile_file(deck[i],(sx,sy,sw,sh),False,tag)
                    except Exception:
                        c.create_text(sx+sw/2,sy+sh/2,text='Folie fehlt',fill=p['red'],tags=tag)
                elif row.get('kind')=='native_presentation':
                    c.create_text(sx+sw/2,sy+sh/2,text=f'Folie {i+1}\nVorschau nicht verfügbar' if row.get('preview_error') else f'Folie {i+1}\nVorschau wird vorbereitet',fill='#FFFFFF',justify='center',tags=tag)
                elif row.get('kind')=='countdown':
                    style=countdown_layout(row.get('countdown_layout'))
                    photo=draw_countdown_background(c,(sx,sy,sw,sh),style,bg,image,tags=(tag,))
                    if photo is not None:self.tile_photos.append(photo)
                    font=draw_countdown_text(c,t,(sx,sy,sw,sh),style,fg,self.app.font.get(),tags=(tag,))
                    if font is not None:self.rich_fonts.append(font)
                elif row.get('kind') in ('image','media') and image_path:
                    self.draw_tile_file(image_path,(sx,sy,sw,sh),False,tag)
                elif song_background_path(row) and background_mode(self.app.output_profiles,output)!='text':
                    if not image_path:c.create_text(sx+sw/2,sy+sh/2,text='Hintergrundbild fehlt',fill=p['red'],tags=tag)
                    else:
                        self.draw_tile_file(image_path,(sx,sy,sw,sh),True,tag,darken=True)
                        payload=self.app.slide_payload(row,h,t,bg,fg,output,i)
                        payload=(*payload[:3],overlay_text_color(payload),*payload[4:])
                        self.rich_fonts.extend(draw_text_region(c,payload,sx,sy,sw,sh,scale,row.get('rich_runs'),False,tags=(tag,),body_lines=self.song_line_items.setdefault(i,[])))
                elif row.get('kind')=='combination':
                    content=row.get('content',{})
                    visual,text_rect,cover=regions(row['layout'],int(row.get('ratio',50)),row.get('reverse',False),sx,sy,sw,sh)
                    vx,vy,vw,vh=visual
                    c.create_rectangle(vx,vy,vx+vw,vy+vh,fill='#101820',outline='',tags=tag)
                    payload=self.app.slide_payload(content,h,t,bg,fg,self.app.monitor_output,i,**({'apply_background':False} if background_mode(self.app.output_profiles,self.app.monitor_output)!='standard' else {}))
                    # Combination output never uses a stage next-slide footer.
                    from song_settings import without_next_slide
                    payload=without_next_slide(payload)
                    if row['layout']=='overlay':payload=(payload[0],payload[1],'#101820',overlay_text_color(payload,'#ffffff'),*payload[4:])
                    transparency=transparency_value(row.get('transparency',0)) if cover else 0
                    if image is not None or image_path:
                        overlay=None
                        if cover and 0<transparency<100:
                            tx,ty,tw,th=text_rect;overlay=((tx-vx,ty-vy,tw,th),payload[2],transparency)
                        if image_path:self.draw_tile_file(image_path,visual,cover,tag,overlay)
                        else:self.draw_tile_image(image,visual,cover,tag,overlay)
                    else:
                        c.create_text(vx+vw/2,vy+vh/2,text='Kamera / Bild',fill='#a5a5bf',font=('TkDefaultFont',max(1,int(min(vw,vh)*.045))),width=max(1,vw-8),tags=tag)
                    self.rich_fonts.extend(draw_text_region(c,payload,*text_rect,scale,content.get('rich_runs'),transparency==0,tags=(tag,)))
                else:
                    payload=self.app.slide_payload(row,h,t,bg,fg,output,i)
                    self.rich_fonts.extend(draw_text_region(c,payload,sx,sy,sw,sh,scale,row.get('rich_runs'),tags=(tag,),body_lines=self.song_line_items.setdefault(i,[])))
            bar=section_color(h,self.app.cfg.get('section_colors',{}))
            label=f'{i+1:02d}  {h or "Folie"}'
            draw_slide_footer(c,x,y,tile,bottom,y+rh,label,bar,live,p,self.label_font,tag)
            self.tile_markers[i]=(background,x,y,tile,bottom,y+rh,label,bar,tag,sel,live)
        self.refresh_song_tracking()
