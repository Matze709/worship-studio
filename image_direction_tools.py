"""Image selection and inheritance helpers for song image direction."""
from pathlib import Path
from combination_tools import child_rows

NO_IMAGE = ":no_image:"
DIRECTION_LABELS = {"": "Liedtext", ":lyrics:": "Liedtext", ":black:": "Schwarz", NO_IMAGE: "Kein Bild"}

def plan_image_choices(rows):
    """List existing image positions, including image children of combinations."""
    result=[]
    seen=set()
    for i,row in enumerate(rows,1):
        for item in child_rows(row) if row.get('kind')=='combination' else [row]:
            path=item.get('path')
            if item.get('kind')!='image' or not isinstance(path,str) or not path or path in seen:continue
            seen.add(path)
            title=item.get('title') or Path(path).name
            result.append((f'{i:02d} · {title}',path))
    return result

def effective_direction(mapping,index):
    for j in range(index,-1,-1):
        value=mapping.get(str(j))
        if value:return value
    return ''

# Independent from editable output names. Old plans need no migration.
OUTPUT_MODES = {
    'images': 'Zugeordnete Bilder',
    'lyrics': 'Liedtext',
    'both': 'Bild und Liedtext',
    'black': 'Schwarz',
    'none': 'Keine Ausgabe',
}

def direction_enabled(row):
    return row.get('kind') == 'song' and bool(row.get('image_direction') or row.get('image_direction_outputs'))

def output_mode(row, output):
    stored = row.get('image_direction_outputs') or {}
    default = 'images' if output == 'Beamer' else 'lyrics'
    mode = stored.get(output, default)
    return mode if mode in OUTPUT_MODES else default

def direction_content(row, index, output):
    """Return mode and inherited path for one slide on one logical output.

    Per-verse reset markers apply only to image-capable outputs. Without an
    assigned image, fall back to lyrics (the behavior of older plans).
    """
    if not direction_enabled(row):
        return 'lyrics', ''
    mode = output_mode(row, output)
    if mode in ('lyrics', 'black', 'none'):
        return mode, ''
    value = effective_direction(row.get('image_direction', {}), index)
    if value == NO_IMAGE:
        return ('black' if mode == 'images' else 'lyrics'), ''
    if value == ':black:':
        return 'black', ''
    if value in ('', ':lyrics:'):
        return 'lyrics', ''
    return ('both' if mode == 'both' else 'image'), value

def direction_active_outputs(row, selected):
    return [n for n in selected if not direction_enabled(row) or output_mode(row, n) != 'none']

def direction_background(image):
    """Darken the original without cropping so overlaid white lyrics read well."""
    from PIL import ImageEnhance
    return ImageEnhance.Brightness(image).enhance(.38)

def save_direction(row, enabled, mapping, outputs):
    """Update only the song position; caller snapshots undo before applying."""
    if enabled:
        row['image_direction'] = dict(mapping)
        row['image_direction_outputs'] = dict(outputs)
    else:
        row.pop('image_direction', None)
        row.pop('image_direction_outputs', None)
