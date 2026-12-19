"""Read-only linked song folder with a separate persistent SQLite index."""
import json
import os
import re
import unicodedata
from pathlib import Path
from importer import song, normalize_song_sections

def init_folder_index(db):
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS folder_songs(root TEXT,path TEXT,title TEXT,data TEXT,PRIMARY KEY(root,path))')

def scan_folder(db,folder):
    """Replace the index only after a complete traversal; retain it if offline."""
    root=Path(folder)
    if not root.is_dir():raise OSError('Liederordner nicht erreichbar. Die zuletzt eingelesenen Lieder bleiben verfügbar.')
    entries=[];errors=[]
    def failed(exc):raise exc
    for directory,dirs,files in os.walk(root,onerror=failed,followlinks=False):
        dirs.sort();files.sort()
        for filename in files:
            p=Path(directory)/filename
            if p.suffix.casefold()!='.sng' or p.is_symlink():continue
            relative=str(p.relative_to(root))
            try:
                if p.stat().st_size>4*1024**2:raise ValueError('Datei zu groß')
                item=song(p.read_bytes())
                if not any(x['text'].strip() for x in item['sections']):raise ValueError('Kein Liedtext')
                title=item['metadata'].get('Title','').strip() or p.stem
                item['metadata']['Title']=title
                entries.append((str(root),relative,title,json.dumps(item,ensure_ascii=False)))
            except (OSError,ValueError) as exc:errors.append((relative,str(exc)))
    with db:
        db.execute('DELETE FROM folder_songs WHERE root=?',(str(root),))
        db.executemany('INSERT INTO folder_songs VALUES(?,?,?,?)',entries)
    return len(entries),errors

def library_entries(db,folder,query=''):
    """Local edits take precedence over matching titles; different files retain identity."""
    q=query.casefold().strip()
    local=db.execute('SELECT title,data FROM songs').fetchall()
    results=[(title,data,'Intern') for title,data in local]
    local_titles={t.casefold() for t,_ in local}
    if folder:
        for path,title,data in db.execute('SELECT path,title,data FROM folder_songs WHERE root=?',(folder,)):
            if title.casefold() not in local_titles:results.append((title,data,path))
    return sorted((r for r in results if not q or q in r[0].casefold() or q in r[1].casefold() or q in r[2].casefold()),key=lambda r:(r[0].casefold(),r[2].casefold()))

def match_key(value):
    return ' '.join(unicodedata.normalize('NFC',value).casefold().split())

def path_key(value):
    return match_key(value.replace('\\','/').strip('/'))

def recover_missing_songs(db,folder,rows):
    """Use only the configured folder's index, never a fuzzy lyric match.

    Prefer a unique relative path, then basename, then exact title or stem.
    Standard-Arrangement is a known export suffix; named arrangements
    otherwise require an exact title match. Ambiguity stays an error.
    """
    if not folder:return 0
    entries=db.execute('SELECT path,title,data FROM folder_songs WHERE root=?',(folder,)).fetchall()
    paths={};names={};titles={}
    def add(index,key,entry):
        if key:index.setdefault(key,[]).append(entry)
    for entry in entries:
        path,title,_=entry
        normalized=path_key(path)
        basename=normalized.rsplit('/',1)[-1]
        add(paths,normalized,entry)
        add(names,basename,entry)
        for key in {match_key(title),basename[:-4] if basename.endswith('.sng') else basename}:
            add(titles,key,entry)
    count=0
    for row in rows:
        if row.get('kind')!='song' or row.get('song') or row.get('churchtools_song') or row.get('churchtools_origin'):continue
        filename=path_key(str(row.get('properties',{}).get('FileName','')))
        candidates=[]
        if filename.endswith('.sng'):
            candidates=paths.get(filename,[]) or names.get(filename.rsplit('/',1)[-1],[])
        if not candidates:
            title=match_key(row.get('title',''))
            candidates=titles.get(title,[])
            if not candidates:
                base=re.sub(r'\s+[-–]\s+standard[- ]arrangement$','',title)
                if base!=title:candidates=titles.get(base,[])
        if len(candidates)>1:
            row['warning']='Mehrere passende .sng-Dateien im Liederordner – bitte zuordnen'
            continue
        if not candidates:continue
        path,_,data=candidates[0]
        item=normalize_song_sections(json.loads(data))
        if not item.get('sections') or not any(p['text'].strip() for p in item['sections']):continue
        row['song']=item
        row['resolved_file']=str(Path(folder)/path)
        row['resolved_source']='song_folder'
        row.pop('warning',None)
        count+=1
    return count
