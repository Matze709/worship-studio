"""Sparse, backwards-compatible presentation settings for songs.

Precedence: legacy design and output headers < global song defaults < output
profile < individual song < individual song/output. Output keys are stable IDs.
Only explicitly changed fields are persisted; existing plans retain their layout.
"""
import math
import re
from output_layouts import next_slide_layout, next_slide_payload

DEFAULT_SONG_STYLE = {
    'title': 'never', 'section': 'inherit', 'font': '', 'size': 0, 'min_size': 0, 'text_color': '',
    'header_size': 16, 'weight': 'normal', 'align': 'center',
    'margin': 8.5, 'line_spacing': 100, 'fit': True, 'uniform_size': True,
    'shadow': False, 'outline': False, 'credits': 'never', 'credit_size': 14,
    'line_warning': 0,
}
CHOICES = {'title': ('never','first','always'), 'section': ('inherit','on','off'),
           'weight': ('normal','bold'), 'align': ('left','center','right'),
           'credits': ('never','first','last','always')}
RANGES = {'size': (12,120), 'min_size': (12,120), 'header_size': (8,60), 'margin': (3,24),
          'line_spacing': (100,180), 'credit_size': (8,36), 'line_warning': (0,6)}
BOOLS = ('fit','shadow','outline','uniform_size')

def _number(value,low,high,integer=True):
    if isinstance(value,bool):return None
    try: number=float(value)
    except (ValueError,TypeError,OverflowError):return None
    if not math.isfinite(number):return None
    value=max(low,min(high,number))
    return round(value) if integer else round(value,1)

def song_patch(raw):
    """Normalize only fields present, never turn a missing field into an override."""
    if not isinstance(raw,dict):return {}
    result={}
    for key,options in CHOICES.items():
        if raw.get(key) in options:result[key]=raw[key]
    font=raw.get('font')
    if isinstance(font,str) and len(font)<=120 and '\n' not in font and '\r' not in font:result['font']=font
    color=raw.get('text_color')
    if isinstance(color,str) and (not color or re.fullmatch(r'#[0-9a-fA-F]{6}',color)):result['text_color']=color
    for key,(low,high) in RANGES.items():
        if key not in raw:continue
        value=raw[key]
        if key=='size' and value in (0,'0') and not isinstance(value,bool):result[key]=0;continue
        n=_number(value,low,high,key!='margin')
        if n is not None:result[key]=n
    for key in BOOLS:
        if type(raw.get(key)) is bool:result[key]=raw[key]
    nxt=raw.get('next')
    if isinstance(nxt,dict):
        clean={}
        for k in ('enabled','background'):
            if type(nxt.get(k)) is bool:clean[k]=nxt[k]
        for k,lo,hi in [('x',0,1),('y',0,1),('size',12,90)]:
            value=nxt.get(k)
            if not isinstance(value,bool):
                try:
                    v=float(value)
                    if math.isfinite(v):clean[k]=round(max(lo,min(hi,v))) if k=='size' else max(lo,min(hi,v))
                except (TypeError,ValueError,OverflowError):pass
        for k in ('color','background_color'):
            if isinstance(nxt.get(k),str) and re.fullmatch(r'#[0-9a-fA-F]{6}',nxt[k]):clean[k]=nxt[k]
        if clean:result['next']=clean
    return result

def song_settings(raw):
    raw=raw if isinstance(raw,dict) else {}
    result={}
    base=song_patch(raw.get('global'))
    if base:result['global']=base
    outputs=raw.get('outputs')
    if isinstance(outputs,dict):
        out={key:clean for key,value in outputs.items() if isinstance(key,str) and key and (clean:=song_patch(value))}
        if out:result['outputs']=out
    return result

def merge_patches(*patches):
    result={}
    for patch in patches:
        p=song_patch(patch)
        nxt=p.pop('next',None)
        result.update(p)
        if nxt:result['next']={**result.get('next',{}),**nxt}
    return result

def effective_patch(cfg,row,output=None):
    app=song_settings(cfg.get('song_settings'))
    item=song_settings(row.get('song_settings'))
    return merge_patches(app.get('global'),app.get('outputs',{}).get(output),
                         item.get('global'),item.get('outputs',{}).get(output))

def resolve_song_style(cfg,row,output=None):
    patch=effective_patch(cfg,row,output)
    style={**DEFAULT_SONG_STYLE,**{k:v for k,v in patch.items() if k!='next'}}
    style['next']=next_slide_layout({**next_slide_layout(cfg.get('next_slide_layout')),**patch.get('next',{})})
    return style

def style_diff(values,parent):
    """Store only differences between a draft and inherited settings."""
    diff={k:v for k,v in values.items() if k!='next' and v!=parent.get(k)}
    def different(key,value):
        old=parent.get('next',{}).get(key)
        if key in ('x','y') and isinstance(old,(int,float)):return not math.isclose(value,old,abs_tol=1e-8)
        return value!=old
    nxt={k:v for k,v in values.get('next',{}).items() if different(k,v)}
    if nxt:diff['next']=nxt
    return song_patch(diff)


# The renderer uses pixels on a 960 × 540 reference slide. In saved settings
# 0 is a historical sentinel, not a visible font size.
PIXEL_SIZE_FIELDS=('size','min_size','header_size','next.size','credit_size')

def dialog_field_value(style,key):
    return style.get('next',{}).get(key[5:]) if key.startswith('next.') else style.get(key)

def dialog_pixel_value(style,key,legacy_size):
    value=dialog_field_value(style,key)
    if key=='min_size':return min(value or 24,style.get('size') or legacy_size)
    return legacy_size if key=='size' and value==0 else value

def dialog_scope_patch(previous,values,parent,changed,reset_fields=()):
    """Update only touched controls; preserve pre-existing explicit overrides.

    Size fields display a real pixel number even when their persisted value is
    inherited or the historical design sentinel (0). Merely opening the
    editor must not turn these into fixed numeric overrides.
    """
    patch=song_patch(previous)
    diff=style_diff(values,parent)
    reset_fields=set(reset_fields)
    for key in changed:
        nested=key.startswith('next.')
        name=key[5:] if nested else key
        source=values if key in PIXEL_SIZE_FIELDS else diff
        source=source.get('next',{}) if nested else source
        target=patch.setdefault('next',{}) if nested else patch
        if key in reset_fields or name not in source:target.pop(name,None)
        else:target[name]=source[name]
    return song_patch(patch)

def set_scope(raw,output,patch):
    result=song_settings(raw);patch=song_patch(patch)
    if output is None:
        if patch:result['global']=patch
        else:result.pop('global',None)
    else:
        outputs=dict(result.get('outputs',{}))
        if patch:outputs[output]=patch
        else:outputs.pop(output,None)
        if outputs:result['outputs']=outputs
        else:result.pop('outputs',None)
    return result

def scope_patch(raw,output):
    settings=song_settings(raw)
    return dict(settings.get('global',{}) if output is None else settings.get('outputs',{}).get(output,{}))

def set_section_scope(raw,output,section):
    """Edit just one scope's heading, retaining all other display settings."""
    patch=scope_patch(raw,output)
    if section is None:patch.pop('section',None)
    elif section in CHOICES['section']:patch['section']=section
    else:raise ValueError('Ungültige Überschrift-Einstellung.')
    return set_scope(raw,output,patch)

def section_visible(section,legacy_header,legacy_override='Standard'):
    # Explicit settings are authoritative. Old per-position heading flags
    # are respected only while the new setting follows the screen standard.
    if section in ('on','off'):return section=='on'
    if legacy_override in ('Ein','Aus'):return legacy_override=='Ein'
    return bool(legacy_header)

def _visible(mode,index,count):
    return mode=='always' or (mode=='first' and index==0) or (mode=='last' and index==count-1)

def song_title(row):
    meta=(row.get('song') or {}).get('metadata') or {}
    return ' '.join(str(meta.get('Title') or row.get('title') or '').split())

def song_credits(row):
    meta=(row.get('song') or {}).get('metadata') or {}
    from importer import song_metadata_value
    fields=[]
    for key,label in (('Author','Text: '),('Composer','Musik: '),('Copyright',''),('Publisher','Verlag: '),('CCLI','CCLI: ')):
        value=' '.join(str(song_metadata_value(meta,key) or '').split())
        if value:fields.append(label+value)
    return ' · '.join(fields)

def song_payload(cfg,row,slides,index,head,body,bg,fg,output,legacy_header,legacy_override,legacy_font,legacy_size,_group=True):
    """Same tuple for tiles, preparation and live. Embed immutable render settings
    in the footer dictionary, so a saved draft cannot mutate an active slide.
    The old size field remains the maximum; a missing minimum follows the default.
    """
    patch=effective_patch(cfg,row,output)
    style=resolve_song_style(cfg,row,output)
    section=section_visible(style['section'],legacy_header,legacy_override)
    heading=[]
    if _visible(style['title'],index,len(slides)):
        title=song_title(row)
        if title:heading.append(title)
    if section and head:heading.append(head)
    footer=next_slide_payload(slides,index,style['next'])
    # Next-slide-only and line-warning-only edits must not change the rest of
    # the legacy type layout or add a meaningless footer to a final slide.
    if any(k not in ('next','line_warning','text_color') for k in patch):
        render={key:style[key] for key in ('header_size','weight','align','margin','line_spacing','fit','shadow','outline','credit_size')}
        if _visible(style['credits'],index,len(slides)):
            render['credit_text']=song_credits(row)
        footer={**(footer if isinstance(footer,dict) else {}),'song_style':render}
    footer={**(footer if isinstance(footer,dict) else {}),'song_min_size':dialog_pixel_value(style,'min_size',legacy_size)}
    if style['text_color']:
        footer={**(footer if isinstance(footer,dict) else {}),'song_text_color':style['text_color']}
    if _group and style['fit'] and style['uniform_size'] and len(slides)>1:
        group=tuple(song_payload(cfg,row,slides,i,h,t,bg,fg,output,legacy_header,
            legacy_override,legacy_font,legacy_size,False) for i,(h,t) in enumerate(slides))
        footer={**(footer if isinstance(footer,dict) else {}),'song_fit_group':group}
    return (' · '.join(heading),body,bg,style['text_color'] or fg,style['font'] or legacy_font,
            style['size'] or legacy_size,'song',footer)

def overlay_text_color(payload,fallback='#FFFFFF'):
    """Respect explicit lyric colors; retain the legacy white overlay otherwise."""
    footer=payload[-1]
    if payload[6]=='song' and isinstance(footer,dict):
        return footer.get('song_text_color') or fallback
    return fallback

def without_next_slide(payload):
    """Combination layouts deliberately omit the next-song-slide overlay."""
    footer=payload[-1]
    if isinstance(footer,dict):
        footer={k:footer[k] for k in ('song_style','song_text_color','song_min_size','bible_font_sizes') if k in footer}
    else:footer=''
    return (*payload[:-1],footer or '')

def song_line_warnings(rows,cfg,profiles):
    """Warn about long source slides, without repaginating the plan or changing
    verse indices (which may be bound to images in the image-direction editor).
    """
    from importer import section_pages, section_key, normalize_song_sections
    from output_profiles import selected_outputs
    from image_direction_tools import direction_active_outputs
    warnings=[]
    for i,container in enumerate(rows):
        row=container.get('content',{}) if container.get('kind')=='combination' else container
        if row.get('kind')!='song' or not row.get('song'):continue
        try:
            data=normalize_song_sections(row['song']);parts={section_key(p['label']):p['text'] for p in data['sections']}
            longest=max((len(page.splitlines()) for key in data['order'] for page in section_pages(parts[section_key(key)])),default=0)
        except (KeyError,TypeError,AttributeError,ValueError):
            # The general preflight already reports missing/invalid song data.
            continue
        ids=direction_active_outputs(container,selected_outputs(container,profiles))
        for p in profiles:
            if p['id'] not in ids:continue
            maximum=resolve_song_style(cfg,row,p['id'])['line_warning']
            if maximum and longest>maximum:
                warnings.append((i,f"{p['name']}: Liedfolie mit {longest} Textzeilen (gewünschtes Maximum: {maximum}). Bitte ggf. im Liededitor aufteilen."))
    return warnings


def song_font_warnings(canvas,rows,cfg,profiles,legacy_font,legacy_size,headers):
    """Check actual configured ranges without changing slide order or routing."""
    from importer import section_pages, section_key, normalize_song_sections
    from output_profiles import selected_outputs
    from image_direction_tools import direction_active_outputs,direction_content
    from combination_tools import regions
    from slide_layout import text_geometry
    warnings=[]
    for i,container in enumerate(rows):
        combo=container.get('kind')=='combination'
        row=container.get('content',{}) if combo else container
        if row.get('kind')!='song' or not row.get('song'):continue
        try:
            data=normalize_song_sections(row['song'])
            parts={section_key(p['label']):p for p in data['sections']}
            slides=[(parts[section_key(k)]['label'],page) for k in data['order']
                    for page in section_pages(parts[section_key(k)]['text'],row.get('song_max_lines',0))]
            width,height=960,540
            if combo:_,(_,_,width,height),_=regions(container['layout'],int(container.get('ratio',50)),container.get('reverse',False),0,0,width,height)
        except (KeyError,TypeError,AttributeError,ValueError):continue
        ids=direction_active_outputs(container,selected_outputs(container,profiles))
        for p in profiles:
            output=p['id']
            if output not in ids:continue
            for index,(head,body) in enumerate(slides):
                if not combo and direction_content(row,index,output)[0] in ('image','black','none'):continue
                payload=song_payload(cfg,row,slides,index,head,body,'#000000','#FFFFFF',output,
                    headers.get(output,output=='Stage'),container.get('heading','Standard'),legacy_font,legacy_size,False)
                if combo:payload=without_next_slide(payload)
                g=text_geometry(canvas,payload,width,height)
                if g['minimum_missed'] or len(g['lines'])*g['lineheight']>g['bottom']-g['top']:
                    warnings.append((i,f"{p['name']}: {head} (Folie {index+1}) passt nicht in den gewählten Schriftgrößenbereich. Bitte aufteilen oder Schriftgröße anpassen."))
    return warnings


def multiple_song_styles(cfg,row,profiles):
    """Use the existing per-screen preview grid when customized scopes differ."""
    if row.get('kind')!='song' or len(profiles)<2:return False
    if not (cfg.get('song_settings') or row.get('song_settings')):return False
    effective=[resolve_song_style(cfg,row,p['id']) for p in profiles]
    for style in effective:style.pop('line_warning',None)
    return any(style!=effective[0] for style in effective[1:])
