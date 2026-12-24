"""Stable logical output IDs, independent of editable display labels."""
import uuid

LEGACY_OUTPUTS=('Beamer','Stage','Zusatz')
BACKGROUND_MODES={'standard':'Standard (wie bisher)','fill':'Hintergrund randlos','text':'Nur Schrift (weiß auf schwarz)'}
TEXT_KINDS={'song','bible_reference','note','heading'}

def background_mode(profiles,identifier):
    if not isinstance(profiles,(list,tuple)):return 'standard'
    profile=next((p for p in profiles if p['id']==identifier),{})
    mode=profile.get('background_mode','standard')
    return mode if isinstance(mode,str) and mode in BACKGROUND_MODES else 'standard'

def apply_output_background(payload,mode):
    # Freeze this per-slide setting in the payload, so changing preferences
    # never alters the current live output on a subsequent resize.
    if mode=='standard' or mode not in BACKGROUND_MODES or payload[6] not in TEXT_KINDS:return payload
    footer=dict(payload[-1]) if isinstance(payload[-1],dict) else {}
    footer['output_background']=mode
    if mode=='text':
        if 'layout' in footer:
            footer['layout']=dict(footer['layout'],color='#FFFFFF',background=False)
        if 'song_text_color' in footer:footer['song_text_color']='#FFFFFF'
        return (*payload[:2],'#000000','#FFFFFF',*payload[4:7],footer)
    return (*payload[:-1],footer)

def payload_background_mode(payload):
    footer=payload[-1]
    return footer.get('output_background','standard') if isinstance(footer,dict) else 'standard'

def output_background_fill(payload,surface_mode):
    if surface_mode=='text' and payload_background_mode(payload) in ('fill','text'):
        return payload[2]
    return None

def background_direction(mode,path,setting):
    # Only suppress a decorative song background, never user-routed pictures.
    return ('lyrics','') if mode=='background' and setting=='text' else (mode,path)


def load_outputs(cfg):
    raw=cfg.get('output_profiles')
    if not isinstance(raw,list) or not raw:
        return [{'id':n,'name':n,'default':True} for n in LEGACY_OUTPUTS]
    return validate_outputs(raw)

def validate_outputs(profiles):
    if not profiles:raise ValueError('Mindestens eine Ausgabe muss vorhanden sein.')
    result=[];ids=set();names=set()
    for profile in profiles:
        identifier=str(profile['id'])
        name=' '.join(str(profile['name']).split())
        if not identifier or identifier in ids:raise ValueError('Ausgabe-ID nicht eindeutig.')
        if not name or len(name)>60 or name.casefold() in names:raise ValueError('Bitte eindeutige Ausgabenamen mit 1 bis 60 Zeichen verwenden.')
        ids.add(identifier);names.add(name.casefold())
        clean={'id':identifier,'name':name,'default':bool(profile.get('default',True))}
        mode=profile.get('background_mode','standard')
        if isinstance(mode,str) and mode in BACKGROUND_MODES and mode!='standard':clean['background_mode']=mode
        result.append(clean)
    return result

def new_output(name):
    return {'id':'output-'+uuid.uuid4().hex,'name':name,'default':True}

def selected_outputs(row,profiles):
    if 'outputs' not in row:
        defaults=[p['id'] for p in profiles if p['default']]
        # Native Office has one physical slideshow output. Make the imported
        # row usable immediately without silently choosing several screens.
        if row.get('kind')=='native_presentation':
            return ['Beamer'] if 'Beamer' in defaults else defaults[:1]
        return defaults
    stored=row.get('outputs') or []
    return [p['id'] for p in profiles if p['id'] in stored]

def output_names(ids,profiles):
    return [p['name'] for p in profiles if p['id'] in ids]

def output_hint(row,profiles):
    if row.get('kind')=='heading' and not row.get('project',False):return ''
    from image_direction_tools import direction_active_outputs
    selected=direction_active_outputs(row,selected_outputs(row,profiles))
    if not selected:return 'Keine Ausgabe'
    if len(selected)==len(profiles):return ''
    return 'Nur '+' + '.join(output_names(selected,profiles))

def save_selection(row,selected,profiles):
    """Explicit selection survives rename, and never enables a new output silently."""
    row['outputs']=[p['id'] for p in profiles if p['id'] in selected]
    return row
