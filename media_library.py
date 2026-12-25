"""Local, reusable media catalog. Import never starts playback."""
import copy
import json
import shutil
import uuid
from pathlib import Path

IMAGE_TYPES={'.png','.jpg','.jpeg','.bmp','.webp','.gif'}
VIDEO_TYPES={'.mp4','.mov','.webm','.mkv','.avi','.m4v'}
AUDIO_TYPES={'.mp3','.wav','.m4a','.aac','.ogg','.flac'}
PRESENTATION_TYPES={'.ppt','.pptx','.pdf'}
TYPES=IMAGE_TYPES|VIDEO_TYPES|AUDIO_TYPES|PRESENTATION_TYPES
CATEGORIES=('Alle Medien','Bilder','Videos','Audio','PowerPoint','PDF')
LABELS={'Bilder':'Bild','Videos':'Video','Audio':'Audio','PowerPoint':'PowerPoint','PDF':'PDF'}
MAX_FILES=30
MAX_TOTAL=500*1024**2
MAX_SINGLE=500*1024**2
FILETYPES=[('Alle unterstützten Medien',' '.join('*'+s for s in sorted(TYPES))),
           ('Bilder',' '.join('*'+s for s in sorted(IMAGE_TYPES))),
           ('Videos',' '.join('*'+s for s in sorted(VIDEO_TYPES))),
           ('Audio',' '.join('*'+s for s in sorted(AUDIO_TYPES))),
           ('PowerPoint / PDF','*.ppt *.pptx *.pdf')]

def category(path):
    suffix=Path(path).suffix.lower()
    if suffix in IMAGE_TYPES:return 'Bilder'
    if suffix in VIDEO_TYPES:return 'Videos'
    if suffix in AUDIO_TYPES:return 'Audio'
    if suffix=='.pdf':return 'PDF'
    if suffix in PRESENTATION_TYPES:return 'PowerPoint'
    return None

def sidecar(path):
    path=Path(path)
    return path.with_name(path.name+'.json')

def thumbnail_path(path):
    path=Path(path)
    return path.with_name(path.name+'.preview.jpg')

def metadata(path):
    try:
        value=json.loads(sidecar(path).read_text(encoding='utf-8'))
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError,TypeError):return {}

def media_title(path):
    value=metadata(path).get('title')
    return value if isinstance(value,str) and value else Path(path).stem

def catalog(home,filter_name='Alle Medien',query=''):
    folder=Path(home)/'media';folder.mkdir(parents=True,exist_ok=True)
    valid=[p for p in folder.iterdir() if p.is_file() and not p.name.endswith('.preview.jpg') and category(p)]
    return sorted((p for p in valid if (filter_name=='Alle Medien' or category(p)==filter_name)
                   and query.casefold() in media_title(p).casefold()),key=lambda p:(media_title(p).casefold(),p.name))

def video_thumbnail(path):
    """Still image only (no audio); invalid codecs simply have no poster."""
    try:
        import cv2
        from PIL import Image
        cap=cv2.VideoCapture(str(path))
        try:
            ok,frame=cap.read()
            if ok:
                image=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                image.thumbnail((640,360))
                return image
        finally:cap.release()
    except Exception:pass
    return None

def import_medium(source,home,import_image,import_presentation,*,title=None):
    """Copy originals; store the selected native or static presentation mode."""
    source=Path(source).resolve()
    kind=category(source)
    if kind is None:raise ValueError('Dateiformat nicht unterstützt.')
    if not source.is_file() or not 0<source.stat().st_size<=MAX_SINGLE:
        raise ValueError('Datei fehlt, ist leer oder überschreitet 500 MB.')
    if kind=='Bilder':return import_image(source)
    folder=Path(home)/'media';folder.mkdir(parents=True,exist_ok=True)
    dst=folder/(uuid.uuid4().hex+source.suffix.lower())
    incoming=dst.with_name(dst.name+'.part')
    info={'title':title or source.stem}
    deck=None
    try:
        shutil.copy2(source,incoming)
        if kind in ('PowerPoint','PDF'):
            deck=import_presentation(source,home)
            info['presentation']=deck
        elif kind=='Videos':
            image=video_thumbnail(incoming)
            if image is not None:image.save(thumbnail_path(dst),'JPEG',quality=85)
        sidecar(dst).write_text(json.dumps(info,ensure_ascii=False),encoding='utf-8')
        incoming.replace(dst)
    except Exception:
        for path in (incoming,dst,sidecar(dst),thumbnail_path(dst)):path.unlink(missing_ok=True)
        if deck and deck.get('pages'):shutil.rmtree(Path(deck['pages'][0]).parent,ignore_errors=True)
        if deck and deck.get('kind')=='native_presentation':Path(deck['path']).unlink(missing_ok=True)
        if deck and deck.get('preview_pages'):shutil.rmtree(Path(deck['preview_pages'][0]).parent,ignore_errors=True)
        raise
    return dst

def import_batch(paths,home,import_image,import_presentation):
    copied=[];warnings=[];remaining=MAX_TOTAL
    if len(paths)>MAX_FILES:warnings.append('Nur die ersten 30 Dateien werden verarbeitet.')
    for raw in paths[:MAX_FILES]:
        path=Path(raw)
        try:
            size=path.stat().st_size
            if size>remaining:raise ValueError('Gesamtlimit von 500 MB überschritten.')
            remaining-=size
            copied.append(import_medium(path,home,import_image,import_presentation))
        except Exception as exc:warnings.append(path.name+': '+str(exc)[:180])
    return copied,warnings

def media_row(path):
    path=Path(path);kind=category(path);title=media_title(path)
    if not path.is_file():raise ValueError('Mediendatei fehlt.')
    if kind=='Bilder':return {'kind':'image','title':title,'path':str(path)}
    if kind in ('PowerPoint','PDF'):
        from presentation_import import presentation_pages
        deck=metadata(path).get('presentation')
        if not isinstance(deck,dict):raise ValueError('Präsentation bitte erneut importieren.')
        if deck.get('kind')=='native_presentation':
            from native_powerpoint import native_slides
            native_slides(deck)
        else:presentation_pages(deck)
        return copy.deepcopy(deck)
    if kind in ('Videos','Audio'):
        return {'kind':'media','media_type':'video' if kind=='Videos' else 'audio','title':title,'path':str(path)}
    raise ValueError('Dateiformat nicht unterstützt.')

def poster(path):
    """Saved first video image, picture itself or first converted slide."""
    path=Path(path);kind=category(path)
    if kind=='Bilder':return path
    if kind=='Videos':
        thumb=thumbnail_path(path)
        return thumb if thumb.is_file() else None
    if kind in ('PowerPoint','PDF'):
        deck=metadata(path).get('presentation',{})
        pages=deck.get('preview_pages',[]) if deck.get('kind')=='native_presentation' else deck.get('pages',[])
        if pages and Path(pages[0]).is_file():return Path(pages[0])
    return None

def validate_av(row):
    path=Path(row.get('path',''))
    kind=category(path)
    expected={'video':'Videos','audio':'Audio'}.get(row.get('media_type'))
    if expected is None or expected!=kind:raise ValueError('Audio-/Videoformat nicht unterstützt.')
    if not path.is_file() or not path.stat().st_size:raise ValueError('Mediendatei fehlt oder ist leer.')
    return path

def playback_options(row):
    import math
    raw=row.get('volume',1.0)
    try:volume=float(raw)
    except (ValueError,TypeError,OverflowError):volume=1.0
    if not math.isfinite(volume):volume=1.0
    return max(0.,min(1.,volume)),row.get('loop') is True
