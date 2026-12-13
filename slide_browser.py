"""Responsive slide tiles, independent implementation for Worship Studio."""
import math
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from workspace_style import rounded, ellipsis
from tkinter import font as tkfont

from editing_tools import section_color, contrast
from rich_notes import render_rich
from combination_tools import transparency_value

def grid_metrics(width, target):
    cols=max(1,int((max(1,width)-12)/(target+12)))
    tile=max(1,(width-12*(cols+1))//cols)
    return cols,tile,max(62,round(tile*9/16))+42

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

    Selection changes only prepare a slide. A double click requests live
    presentation through the existing application handler.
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
        self.live_row=None
        self.live_index=None
        self.photo=None
        self.scroll=ttk.Scrollbar(self,orient='vertical')
        self.scroll.pack(side='right',fill='y')
        self.canvas=tk.Canvas(self,bg=p['panel'],highlightthickness=0,takefocus=True,width=250,height=200)
        self.canvas.pack(side='left',fill='both',expand=True)
        self.native=tk.Listbox(self,bg=p['well'],fg=p['ink'],selectbackground=p['active'],selectforeground='white',
                               highlightthickness=0,borderwidth=0,exportselection=False,font=('TkDefaultFont',11))
        self.native.bind('<<ListboxSelect>>',self._notify)
        self.native.bind('<Double-Button-1>',lambda e:self.app.go())
        self.canvas.bind('<Configure>',lambda e:self.schedule())
        self.canvas.bind('<Button-1>',self._click)
        self.canvas.bind('<Double-Button-1>',self._double)
        for k,d in [('Left',-1),('Right',1),('Up',-1),('Down',1)]:
            self.canvas.bind('<'+k+'>',lambda e,d=d,k=k:self._step(d,k in ('Up','Down')))
        self.canvas.bind('<Return>',lambda e:self.app.go())
        self.canvas.bind('<MouseWheel>',self._wheel)
        self.canvas.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-2,'units'))
        self.canvas.bind('<Button-5>',lambda e:self.canvas.yview_scroll(2,'units'))
        self.canvas.configure(yscrollcommand=self.scroll.set,yscrollincrement=24)
        self.native.configure(yscrollcommand=self.scroll.set)
        self.scroll.configure(command=self.canvas.yview)

    def set_mode(self,mode):
        if mode==self.mode:return
        self.mode=mode
        if mode=='grid':
            self.native.pack_forget();self.canvas.pack(side='left',fill='both',expand=True)
            self.scroll.configure(command=self.canvas.yview)
            self.schedule()
        else:
            self.canvas.pack_forget();self.native.pack(side='left',fill='both',expand=True)
            self.scroll.configure(command=self.native.yview)
            sel=self.curselection()
            if sel:self.native.see(sel[0])

    def set_size(self,value):
        self.target=int(float(value));self.schedule()

    def delete(self,*a):
        self.native.delete(*a);self.canvas.yview_moveto(0);self.schedule()
    def insert(self,*a):
        self.native.insert(*a);self.schedule()
    def selection_set(self,*a):
        self.native.selection_set(*a);self.schedule()
        if self.curselection():self.see(self.curselection()[0])
    def selection_clear(self,*a):
        self.native.selection_clear(*a);self.schedule()
    def curselection(self):
        return self.native.curselection()
    def see(self,index):
        self.native.see(index)
        if self.mode!='grid':return
        cols,_,rh=grid_metrics(self.canvas.winfo_width(),self.target)
        total=max(1,math.ceil(self.native.size()/cols)*(rh+12)+12)
        top=12+(int(index)//cols)*(rh+12)
        cur=self.canvas.canvasy(0);height=self.canvas.winfo_height()
        if top<cur:self.canvas.yview_moveto(top/total)
        elif top+rh>cur+height:self.canvas.yview_moveto(max(0,(top+rh-height)/total))
    def mark_live(self,row,index):
        self.live_row=row;self.live_index=index
        active=row is not None and index is not None
        self.app.live_frame.configure(bg=self.p['red'] if active else self.p['edge'])
        self.app.live_status_label.configure(fg=self.p['red'] if active else self.p['muted'])
        self.schedule()
    def schedule(self):
        if self.pending is None:self.pending=self.after_idle(self.render)
    def _notify(self,e=None):
        self.event_generate('<<ListboxSelect>>')
        self.schedule()
    def _select(self,i):
        if not 0<=i<self.native.size():return False
        self.native.selection_clear(0,'end');self.native.selection_set(i)
        self.see(i);self._notify();return True
    def _at(self,e):
        tags=self.canvas.gettags('current')
        for tag in tags:
            if tag.startswith('slide-'):return int(tag[6:])
        return None
    def _click(self,e):
        self.canvas.focus_set()
        i=self._at(e)
        if i is not None:self._select(i)
    def _double(self,e):
        i=self._at(e)
        if i is not None and self._select(i):self.app.go()
    def _step(self,d,vertical):
        cols,_,_=grid_metrics(self.canvas.winfo_width(),self.target)
        sel=self.curselection()
        if self.native.size():self._select(max(0,min(self.native.size()-1,(sel[0] if sel else 0)+d*(cols if vertical else 1))))
        return 'break'
    def _wheel(self,e):
        if e.delta:self.canvas.yview_scroll(-max(1,abs(e.delta)//120)*(1 if e.delta>0 else -1),'units')
        return 'break'

    def render(self):
        self.pending=None
        p=self.p
        rowidx=self.app.idx()
        current=self.app.rows[rowidx] if rowidx is not None else None
        for i in range(self.native.size()):
            live=current is not None and current is self.live_row and i==self.live_index
            self.native.itemconfigure(i,background=p['danger'] if live else p['well'],foreground=p['red'] if live else p['ink'],selectbackground=p['red'] if live else p['active'],selectforeground=p['white'])
        if self.mode!='grid':return
        c=self.canvas;c.delete('all')
        width=c.winfo_width()
        if width<45:return
        cols,tile,rh=grid_metrics(width,self.target)
        n=self.native.size()
        height=max(c.winfo_height(),math.ceil(n/cols)*(rh+12)+12)
        c.configure(scrollregion=(0,0,width,height))
        if not n:
            c.create_text(width/2,80,text='Wähle einen Programmpunkt,\num seine Folien zu sehen.',fill=p['muted'],justify='center',font=self.label_font)
            return
        selected=self.curselection()
        rowidx=self.app.idx()
        row=self.app.rows[rowidx] if rowidx is not None else None
        bg,fg=self.app.colors()
        self.photo=None
        self.rich_fonts=[]
        if row and row.get('kind')=='image':
            try:
                from PIL import Image,ImageTk,ImageOps
                with Image.open(row['path']) as im:
                    im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((max(1,tile-14),max(1,rh-56)))
                    self.photo=ImageTk.PhotoImage(im,master=c)
            except Exception:pass
        for i,(h,t) in enumerate(self.app.slides[:n]):
            x=12+(i%cols)*(tile+12);y=12+(i//cols)*(rh+12);bottom=y+rh-42
            tag='slide-'+str(i);live=row is not None and row is self.live_row and i==self.live_index
            sel=bool(selected and selected[0]==i)
            outline=p['red'] if live else p['accent'] if sel else p['edge']
            rounded(c,x,y,x+tile,y+rh,12,fill=p['danger'] if live else p['selected'] if sel else p['well'],outline=outline,width=3 if live else 2 if sel else 1,tags=tag)
            rounded(c,x+6,y+6,x+tile-6,bottom,8,fill=bg,outline='',tags=tag)
            if self.photo is not None:
                c.create_image(x+tile/2,(y+6+bottom)/2,image=self.photo,tags=tag)
            elif row and row.get('kind')=='combination':
                from combination_tools import regions
                visual,content,_=regions(row['layout'],int(row.get('ratio',50)),row.get('reverse',False),x+6,y+6,max(1,tile-12),max(1,bottom-y-6))
                vx,vy,vw,vh=visual;tx,ty,tw,th=content
                c.create_rectangle(vx,vy,vx+vw,vy+vh,fill='#30454f',outline='',tags=tag)
                c.create_text(vx+vw/2,vy+vh/2,text='Kamera' if row.get('visual',{}).get('kind')=='camera' else 'Bild',font=('TkDefaultFont',-max(7,min(12,int(vw/9)))),fill='#ffffff',width=max(1,vw-4),tags=tag)
                transparency=transparency_value(row.get('transparency',0)) if row.get('layout')!='split' else 0
                if transparency<100:
                    color=bg if row.get('layout')!='overlay' else '#101820'
                    if transparency:
                        a=c.winfo_rgb(color);b=c.winfo_rgb('#30454f');color='#'+''.join(f'{round((u*(100-transparency)+v*transparency)/100/257):02x}' for u,v in zip(a,b))
                    c.create_rectangle(tx,ty,tx+tw,ty+th,fill=color,outline='',tags=tag)
                c.create_text(tx+tw/2,ty+th/2,text=t[:max(12,int(tw*th/95))]+('…' if len(t)>max(12,int(tw*th/95)) else ''),width=max(1,tw-6),font=('TkDefaultFont',-max(7,min(12,int(tw/12)))),fill=fg,justify='center',tags=tag)
            elif row and row.get('kind')=='note' and row.get('rich_runs'):
                self.rich_fonts.extend(render_rich(c,row['rich_runs'],x+10,y+9,max(1,tile-20),max(1,rh-54),fg,self.app.font.get(),max(.05,(tile-20)/960),tags=(tag,)))
            else:
                sample=t[:260]+('…' if len(t)>260 else '')
                item=None
                for size in range(max(9,min(18,tile//15)),7,-1):
                    if item:c.delete(item)
                    item=c.create_text(x+tile/2,(y+6+bottom)/2,text=sample,fill=fg,width=max(8,tile-30),
                                       font=('TkDefaultFont',-size),justify='center',tags=tag)
                    bounds=c.bbox(item)
                    if bounds and bounds[3]-bounds[1]<=rh-66:break
                if bounds and bounds[3]-bounds[1]>rh-66:
                    c.itemconfigure(item,text=t[:80]+'…')
            bar=section_color(h,self.app.cfg.get('section_colors',{}))
            label=f'{i+1:02d}  {h or "Folie"}'
            draw_slide_footer(c,x,y,tile,bottom,y+rh,label,bar,live,p,self.label_font,tag)
