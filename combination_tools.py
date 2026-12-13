"""Saved, independent two-source presentation positions."""
import copy
from pathlib import Path

VISUAL={'camera','image'}
TEXT={'song','bible_reference','note','countdown'}
LAYOUTS={'split':'Split-Screen','pip':'Bild-in-Bild','overlay':'Textoverlay'}

def compatible(a,b):
    return ((a.get('kind') in VISUAL and b.get('kind') in TEXT) or
            (b.get('kind') in VISUAL and a.get('kind') in TEXT))

def make_combination(a,b,layout='split',ratio=50,reverse=False,title=None):
    if not compatible(a,b):raise ValueError('Bitte eine Kamera oder ein Bild mit Lied, Bibel, Text oder Countdown kombinieren.')
    if layout not in LAYOUTS:raise ValueError('Unbekanntes Layout.')
    ratio=int(ratio)
    if not 25<=ratio<=75:raise ValueError('Größenverhältnis muss zwischen 25 und 75 liegen.')
    visual,text=(a,b) if a['kind'] in VISUAL else (b,a)
    result={'kind':'combination','title':title or visual.get('title','Bild')+' + '+text.get('title','Text'),
            'visual':copy.deepcopy(visual),'content':copy.deepcopy(text),'layout':layout,'ratio':ratio,'reverse':bool(reverse)}
    # Route via the combined position, not via either original position.
    for key in ('outputs','theme','heading'):
        if key in text:result[key]=copy.deepcopy(text[key])
    return result

def combination_parts(row):
    visual=row.get('visual',{});content=row.get('content',{})
    if visual.get('kind') not in VISUAL or content.get('kind') not in TEXT:
        raise ValueError('Ungültige Kombination.')
    if row.get('layout') not in LAYOUTS or not 25<=int(row.get('ratio',50))<=75:
        raise ValueError('Ungültiges Kombinationslayout.')
    if visual['kind']=='image' and not Path(visual.get('path','')).is_file():raise ValueError('Bilddatei der Kombination fehlt.')
    return visual,content

def combination_slides(row,resolve_bible,section_key,format_timer):
    visual,content=combination_parts(row)
    kind=content['kind']
    if content.get('warning'):raise ValueError(content['warning'])
    if kind=='song':
        song=content.get('song')
        if not song:raise ValueError('Lieddatei der Kombination fehlt.')
        parts={section_key(p['label']):p for p in song['sections']}
        slides=[]
        for key in song['order']:
            part=parts.get(section_key(key))
            if not part or not part['text'].strip():raise ValueError('Liedabschnitt fehlt: '+key)
            lines=part['text'].splitlines()
            slides.extend((part['label'],'\n'.join(lines[i:i+6])) for i in range(0,len(lines),6))
    elif kind=='bible_reference':slides=resolve_bible(content['reference'])
    elif kind=='countdown':
        seconds=int(content.get('seconds',0))
        if not 1<=seconds<=86400:raise ValueError('Ungültige Timerdauer.')
        slides=[('',format_timer(seconds))]
    else:slides=[('',content.get('body',content.get('title','')))]
    if not slides:raise ValueError('Keine Folien in der Kombination.')
    return slides

def regions(layout,ratio,reverse,x,y,w,h):
    """Visual and text rectangles, plus whether video fills its region."""
    if layout=='split':
        a=w*ratio/100;gap=max(1,w*.004)
        if reverse:return (x+w-a+gap/2,y,a-gap/2,h),(x,y,w-a-gap/2,h),False
        return (x,y,a-gap/2,h),(x+a+gap/2,y,w-a-gap/2,h),False
    if layout=='pip':
        inset_w=w*ratio/100;inset_h=min(h*.65,inset_w*9/16);margin=w*.035
        inset=(x+margin if reverse else x+w-inset_w-margin,y+h-inset_h-h*.04,inset_w,inset_h)
        return (x,y,w,h),inset,True
    if layout=='overlay':
        band=h*ratio/100
        return (x,y,w,h),(x,y if reverse else y+h-band,w,band),True
    raise ValueError('Unbekanntes Layout.')

class CombinationTools:
    def combination_dialog(self,row):
        import tkinter as tk
        from tkinter import ttk, messagebox as mb
        editing=row.get('kind')=='combination'
        if editing:
            visual,content=combination_parts(row)
            choices=[(visual,content)]
        else:
            choices=[(row,other) for other in self.rows if other is not row and compatible(row,other)]
        if not choices:
            mb.showinfo('Kombination','Füge zuerst eine passende zweite Ablaufposition hinzu: Kamera oder Bild und Lied, Bibel, Text oder Countdown.',parent=self.r);return
        w=self.dialog_window('Kombination bearbeiten' if editing else 'Ablaufpositionen kombinieren','Zwei Inhalte gleichzeitig auf einer Ausgabe anzeigen.',(650,520))
        f=ttk.Frame(w,padding=18);f.pack(fill='both',expand=True)
        ttk.Label(f,text='ZWEITE POSITION',style='DialogSection.TLabel').pack(anchor='w')
        choice=ttk.Combobox(f,state='readonly',values=[f'{i+1:02d} · {b.get("title","")}' for i,(a,b) in enumerate(choices)])
        choice.pack(fill='x',pady=(4,10));choice.current(0)
        if editing:choice.configure(state='disabled')
        layout=tk.StringVar(master=w,value=row.get('layout','split') if editing else 'split')
        ratio=tk.IntVar(master=w,value=row.get('ratio',50) if editing else 50)
        reverse=tk.BooleanVar(master=w,value=row.get('reverse',False) if editing else False)
        title=tk.StringVar(master=w,value=row.get('title','') if editing else '')
        ttk.Label(f,text='LAYOUT',style='DialogSection.TLabel').pack(anchor='w')
        for key,label in LAYOUTS.items():
            ttk.Radiobutton(f,text=label,variable=layout,value=key).pack(anchor='w',pady=2)
        ttk.Label(f,text='Größe (Split: Kamera/Bild, sonst Textbereich)',style='DialogMuted.TLabel').pack(anchor='w',pady=(8,0))
        line=ttk.Frame(f);line.pack(fill='x')
        ttk.Spinbox(line,from_=25,to=75,increment=5,textvariable=ratio,width=8).pack(side='left')
        ttk.Label(line,text='%').pack(side='left',padx=4)
        ttk.Checkbutton(f,text='Anordnung spiegeln / Text oben',variable=reverse).pack(anchor='w',pady=6)
        ttk.Label(f,text='Titel (optional)').pack(anchor='w')
        ttk.Entry(f,textvariable=title).pack(fill='x',pady=(3,8))
        ttk.Label(f,text='Die Originalpositionen bleiben erhalten. Die Kombination enthält eigene Kopien; Ausgabeziele lassen sich wie gewohnt ändern.',wraplength=550,style='DialogMuted.TLabel').pack(anchor='w')
        def save():
            i=choice.current()
            if i<0:return
            a,b=choices[i]
            if not any(r is row for r in self.rows) or (not editing and not any(r is b for r in self.rows)):
                raise ValueError('Der Ablauf wurde inzwischen geändert.')
            value=make_combination(a,b,layout.get(),ratio.get(),reverse.get(),title.get().strip() or None)
            combination_slides(value,self.resolve_bible,self.section_key,self.format_combo_timer)
            if editing:
                for key in ('outputs','theme','heading'):
                    if key in row:value[key]=copy.deepcopy(row[key])
                    else:value.pop(key,None)
                index=next(i for i,r in enumerate(self.rows) if r is row)
                self.undo_rows=copy.deepcopy(self.rows);self.rows[index]=value;self.refresh(index)
            else:self.append(value)
            w.destroy()
        buttons=ttk.Frame(f);buttons.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(buttons,text='Abbrechen',command=w.destroy).pack(side='right',padx=6)
        ttk.Button(buttons,text='Speichern' if editing else 'Kombination hinzufügen',style='Accent.TButton',command=lambda:self.guarded(save)).pack(side='right')

    def dissolve_combination(self,row):
        visual,content=combination_parts(row)
        from tkinter import messagebox as mb
        if not mb.askyesno('Kombination auflösen','Nur die Kombination entfernen? Die ursprünglichen Positionen bleiben bestehen.',parent=self.r):return
        index=next((i for i,r in enumerate(self.rows) if r is row),None)
        if index is None:return
        self.undo_rows=copy.deepcopy(self.rows);self.rows.pop(index);self.refresh(min(index,len(self.rows)-1))
