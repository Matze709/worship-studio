"""Stable logical output IDs, independent of editable display labels."""
import uuid

LEGACY_OUTPUTS=('Beamer','Stage','Zusatz')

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
        result.append({'id':identifier,'name':name,'default':bool(profile.get('default',True))})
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
