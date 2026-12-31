"""Portable service plans. Resolve only unambiguous bundled files; never extract archive paths."""
import copy
import json
import shutil
import stat
import tempfile
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from importer import schedule, song, churchtools_headings, normalize_text
from media_library import IMAGE_TYPES, VIDEO_TYPES, AUDIO_TYPES, PRESENTATION_TYPES

MAX_TOTAL=512*1024**2
MAX_FILES=10000
MAX_PLAN=16*1024**2
MAX_SONG=4*1024**2
MARKERS={'',':lyrics:',':black:',':no_image:'}

def parts(name):
    return tuple(normalize_text(p).casefold() for p in str(name).replace('\\','/').split('/') if p not in ('','.'))

def ignored(name):
    return any(p=='__macosx' or p=='.ds_store' or p.startswith('._') for p in parts(name))

def safe_member(name):
    pos=PurePosixPath(name.replace('\\','/'))
    return not pos.is_absolute() and '..' not in pos.parts and not any(':' in p or '\x00' in p for p in pos.parts)

def valid_rows(value):
    return isinstance(value,list) and all(isinstance(row,dict) and isinstance(row.get('kind'),str) for row in value)

class Files:
    def __init__(self,items,read,stream):
        self.items=items
        self.read=read
        self.stream=stream
        self.names={name:parts(name) for name in items}
        self.by_basename={}
        for name,path in self.names.items():
            if path:self.by_basename.setdefault(path[-1],[]).append(name)

    def locate(self,ref,relative_to=''):
        query=parts(ref)
        if not query:return None
        # Prefer an exact reference relative to the selected plan, even when
        # another folder contains a file with the same basename.
        target=parts(relative_to)[:-1]+query
        choices=self.by_basename.get(query[-1],[])
        for wanted in (target,query):
            exact=[n for n in choices if self.names[n]==wanted]
            if exact:return exact[0] if len(exact)==1 else None
        ranked=[]
        for name in choices:
            score=0
            for a,b in zip(reversed(query),reversed(self.names[name])):
                if a!=b:break
                score+=1
            ranked.append((score,name))
        if not ranked:return None
        best=max(score for score,_ in ranked)
        matches=[name for score,name in ranked if score==best]
        return matches[0] if len(matches)==1 else None

def archive_files(z):
    infos={}
    for i in z.infolist():
        if i.is_dir() or ignored(i.filename):continue
        if not safe_member(i.filename) or stat.S_ISLNK(i.external_attr>>16):
            raise ValueError('Unsicherer Dateipfad im ZIP-Archiv.')
        if i.filename in infos:raise ValueError('Doppelter Dateiname im ZIP-Archiv.')
        infos[i.filename]=i
    if len(infos)>MAX_FILES or sum(i.file_size for i in infos.values())>MAX_TOTAL:
        raise ValueError('Archiv überschreitet das Limit von 512 MB / 10.000 Dateien.')
    return Files(infos,lambda n,limit:read_limited(z.open(infos[n]),limit),lambda n:z.open(infos[n]))

def read_limited(stream,limit):
    with stream:
        data=stream.read(limit+1)
    if len(data)>limit:raise ValueError('Datei ist zu groß.')
    return data

def folder_files(folder):
    folder=folder.resolve();items={}
    for p in folder.rglob('*'):
        if p.is_symlink() or not p.is_file():continue
        name=p.relative_to(folder).as_posix()
        if ignored(name) or not p.resolve().is_relative_to(folder):continue
        items[name]=p
        if len(items)>MAX_FILES:raise ValueError('Zu viele Dateien im Ablaufordner. Bitte einen eigenen Ordner für den Ablauf verwenden.')
    return Files(items,lambda n,limit:read_limited(items[n].open('rb'),limit),lambda n:items[n].open('rb'))

def json_rows(data):
    value=json.loads(data.decode('utf-8-sig'))
    if not valid_rows(value):raise ValueError('Ungültiger Worship-Studio-Ablauf.')
    return value

def select_plan(files,churchtools):
    cols=[n for n in files.items if n.casefold().endswith('.col')]
    candidates=[(n,None) for n in cols]
    if churchtools is None:
        for n in files.items:
            if not n.casefold().endswith('.json'):continue
            try:rows=json_rows(files.read(n,MAX_PLAN))
            except (ValueError,UnicodeError):continue
            candidates.append((n,rows))
    if not candidates:raise ValueError('ZIP enthält keinen gültigen Ablaufplan (.col oder Worship-Studio-.json).')
    if len(candidates)!=1:
        raise ValueError('ZIP enthält mehrere Ablaufpläne: '+', '.join(n for n,_ in candidates[:8])+'. Bitte nur einen Ablaufplan verpacken.')
    return candidates[0]

def row_tree(rows):
    for row in rows:
        if not isinstance(row,dict):continue
        yield row
        if row.get('kind')=='combination':
            yield from row_tree([row.get('visual'),row.get('content')])
        if row.get('kind')=='song' and isinstance(row.get('playback'),dict):
            yield from row_tree([row['playback']])

def path_slots(row):
    """Only fields which represent local files; never rewrite lyrics, settings or URLs."""
    if row.get('kind') in ('image','media','native_presentation') and isinstance(row.get('path'),str):
        yield row,'path'
    if isinstance(row.get('song_background'),str) and row['song_background']:yield row,'song_background'
    layout=row.get('countdown_layout')
    if isinstance(layout,dict) and isinstance(layout.get('image'),str) and layout['image']:yield layout,'image'
    for field in ('pages','preview_pages'):
        if isinstance(row.get(field),list):
            for i,value in enumerate(row[field]):
                if isinstance(value,str):yield row[field],i
    direction=row.get('image_direction')
    if isinstance(direction,dict):
        for k,value in direction.items():
            if isinstance(value,str) and value not in MARKERS:yield direction,k

def load_plan(path,home=None,churchtools=None):
    """Read JSON/COL or ZIP; keep imported media in a persistent local directory."""
    path=Path(path).resolve()
    if path.suffix.casefold()=='.zip':
        with zipfile.ZipFile(path) as z:
            files=archive_files(z)
            plan,rows=select_plan(files,churchtools)
            return load_from(files,plan,rows,home,churchtools,archive=True)
    if path.suffix.casefold() not in ('.col','.json'):raise ValueError('Unbekanntes Ablaufdateiformat.')
    files=folder_files(path.parent)
    rows=json_rows(read_limited(path.open('rb'),MAX_PLAN)) if path.suffix.casefold()=='.json' else None
    return load_from(files,path.name,rows,home,churchtools,archive=False)

def load_from(files,plan,rows,home,churchtools,archive):
    def lookup(ref):
        name=files.locate(ref,plan)
        return files.read(name,MAX_SONG) if name is not None else None
    is_col=rows is None
    if is_col:
        ct=parts(plan)[-1]=='schedule.col' if churchtools is None else churchtools
        rows=schedule(files.read(plan,MAX_PLAN),lookup,churchtools=ct)
    else:ct=False
    if home is None:
        return churchtools_headings(rows) if ct else rows
    base=Path(home)/'plan-imports';base.mkdir(parents=True,exist_ok=True)
    dest=base/uuid.uuid4().hex;dest.mkdir()
    copied={};total=0
    def resolve(ref):
        nonlocal total
        # Prefer bundled files. A plain JSON can also reference local files
        # from this very computer. An archive cannot read outside itself.
        if not archive:
            candidate=Path(ref)
            if candidate.is_absolute() and candidate.is_file():return str(candidate.resolve())
        name=files.locate(ref,plan)
        if name is None:return None
        if name not in copied:
            suffix=PurePosixPath(name.replace('\\','/')).suffix.lower()
            if suffix not in IMAGE_TYPES|VIDEO_TYPES|AUDIO_TYPES|PRESENTATION_TYPES:
                return None
            target=dest/(uuid.uuid4().hex+suffix)
            try:
                with files.stream(name) as src,target.open('wb') as out:
                    while True:
                        block=src.read(1024*1024)
                        if not block:break
                        total+=len(block)
                        if total>MAX_TOTAL:raise ValueError('Archiv überschreitet 512 MB.')
                        out.write(block)
            except Exception:
                target.unlink(missing_ok=True);raise
            copied[name]=str(target)
        return copied[name]
    try:
        for row in row_tree(rows):
            filename=row.get('properties',{}).get('FileName','') if isinstance(row.get('properties'),dict) else ''
            if row.get('kind')=='song' and not row.get('song'):
                ref=filename or row.get('path') or row.get('title','')+'.sng'
                if ref.lower().endswith('.sng'):
                    try:
                        data=lookup(ref)
                        parsed=song(data) if data is not None else None
                        if parsed and any(p['text'].strip() for p in parsed['sections']):
                            row['song']=parsed;row.pop('warning',None)
                    except (ValueError,UnicodeError):pass
            if is_col and row.get('kind')=='media':
                suffix=PurePosixPath(filename.replace('\\','/')).suffix.lower()
                if suffix in IMAGE_TYPES|VIDEO_TYPES|AUDIO_TYPES|PRESENTATION_TYPES:
                    resolved=resolve(filename)
                    if resolved is None:
                        # Keep a visible, actionable placeholder instead of
                        # silently treating a missing attachment as a heading.
                        row.update(kind='note',warning='Mediendatei fehlt oder ist mehrdeutig: '+filename)
                        row['missing_media']=True
                    else:
                        row.pop('status',None)
                        if suffix in IMAGE_TYPES:row.update(kind='image',path=resolved)
                        elif suffix in VIDEO_TYPES|AUDIO_TYPES:row.update(kind='media',path=resolved,media_type='video' if suffix in VIDEO_TYPES else 'audio')
                        else:
                            try:
                                if suffix=='.pptx':
                                    from native_powerpoint import import_native
                                    imported=import_native(resolved,home)
                                else:
                                    from presentation_import import import_presentation
                                    imported=import_presentation(resolved,home)
                                imported['title']=row.get('title') or imported['title'];row.update(imported)
                            except Exception as exc:row.update(kind='note',warning='Präsentation konnte nicht übernommen werden: '+str(exc),missing_media=True)
            missing=[];preview_missing=False
            for obj,key in list(path_slots(row)):
                old=obj[key]
                if old in copied.values():continue
                if not archive and isinstance(old,str) and Path(old).is_absolute() and Path(old).is_file() and is_col:continue
                # A freshly imported presentation is already local.
                if is_col and isinstance(old,str) and Path(old).is_absolute() and Path(old).is_file():continue
                resolved=resolve(old)
                if resolved:obj[key]=resolved
                elif obj is row.get('preview_pages'):
                    preview_missing=True
                else:
                    missing.append(PurePosixPath(old.replace('\\','/')).name)
                    # Keep diagnostics, but never let a ZIP reference an arbitrary
                    # absolute path on the importing computer.
                    if archive:obj[key]=str(dest/('missing-'+uuid.uuid4().hex))
            if preview_missing:
                row.pop('preview_pages',None);row.pop('preview_error',None)
            if missing:row['warning']='Datei fehlt oder ist mehrdeutig: '+', '.join(dict.fromkeys(missing))
            elif str(row.get('warning','')).startswith('Datei fehlt oder ist mehrdeutig: '):row.pop('warning',None)
        if not copied:dest.rmdir()
        return churchtools_headings(rows) if ct else rows
    except Exception:
        shutil.rmtree(dest,ignore_errors=True);raise

def collect_plan_assets(rows,prefix):
    rows=copy.deepcopy(rows);files={};total=0
    for row in row_tree(rows):
        if row.get('kind')=='song' and not row.get('song'):raise ValueError('Lieddatei fehlt: '+str(row.get('title','')))
        for obj,key in path_slots(row):
            ref=obj[key];source=Path(ref)
            if not source.is_file():
                if obj is row.get('preview_pages'):continue
                raise ValueError('Datei fehlt: '+source.name)
            source=source.resolve()
            if source not in files:
                total+=source.stat().st_size
                if total>MAX_TOTAL or len(files)>=MAX_FILES-1:raise ValueError('Ablaufpaket überschreitet 512 MB / 10.000 Dateien.')
                files[source]=prefix+'/'+uuid.uuid4().hex+source.suffix.lower()
            obj[key]=files[source]
        # Never retain missing optional preview references in a portable plan.
        if isinstance(row.get('preview_pages'),list) and any(p not in files.values() for p in row['preview_pages']):
            row.pop('preview_pages',None);row.pop('preview_error',None)
    data=json.dumps(rows,ensure_ascii=False).encode('utf-8')
    if len(data)>MAX_PLAN or total+len(data)>MAX_TOTAL:raise ValueError('Ablaufpaket ist zu groß.')
    return data,files

def save_package(path,rows):
    """Write an atomic ZIP containing relative file references and all available assets."""
    path=Path(path);data,files=collect_plan_assets(rows,'media')
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.tmp',delete=False) as tmp:temporary=Path(tmp.name)
    try:
        with zipfile.ZipFile(temporary,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('Ablauf.json',data)
            for source,name in files.items():z.write(source,name)
        temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def save_local_plan(path,rows):
    """Save JSON plus a unique sibling asset directory; never reference the temp cache.
    Previous saved asset folders remain intact, so overwrites cannot break another plan.
    """
    path=Path(path)
    name=path.stem+'-Medien-'+uuid.uuid4().hex[:12]
    data,files=collect_plan_assets(rows,name)
    directory=path.parent/name
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.tmp',delete=False) as tmp:
        temporary=Path(tmp.name)
    created=False
    try:
        if files:
            directory.mkdir();created=True
            for source,relative in files.items():
                shutil.copy2(source,path.parent/relative)
        temporary.write_bytes(data);temporary.replace(path)
    except Exception:
        if created:shutil.rmtree(directory,ignore_errors=True)
        raise
    finally:temporary.unlink(missing_ok=True)
