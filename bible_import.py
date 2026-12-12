"""Local XML Bible import: Zefania and numbered book/chapter/verse XML."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

def local_tag(element):
    return element.tag.rsplit('}',1)[-1].casefold()

def read_bible_xml(path):
    path=Path(path)
    if path.stat().st_size>100*1024**2:raise ValueError('XML-Datei zu groß (maximal 100 MB).')
    try:root=ET.parse(path).getroot()
    except ET.ParseError as exc:raise ValueError('Ungültige XML-Datei: '+str(exc)) from exc
    tag=local_tag(root)
    if tag not in ('bible','xmlbible'):raise ValueError('Unbekanntes Bibel-XML-Format.')
    metadata={'title':root.get('translation') or root.get('biblename') or path.stem,
              'copyright':root.get('status',''),'source':root.get('link','')}
    for e in root.iter():
        if local_tag(e)=='rights' and not metadata['copyright']:metadata['copyright']=''.join(e.itertext()).strip()
        if local_tag(e)=='title' and tag=='xmlbible' and not root.get('biblename'):
            metadata['title']=''.join(e.itertext()).strip() or metadata['title']
    title=metadata['title']
    match=re.search(r'\bSCH2000\b',title,re.I)
    suggested='Schlachter 2000' if match else re.sub(r'[();]',' ',title)
    metadata['name']=' '.join(suggested.split())[:100] or path.stem
    rows=[];seen=set()
    for b in root.iter():
        if local_tag(b) not in ('book','biblebook'):continue
        for c in b:
            if local_tag(c)!='chapter':continue
            for v in c:
                if local_tag(v) not in ('verse','vers'):continue
                try:key=(int(b.get('number') or b.get('bnumber','')),int(c.get('number') or c.get('cnumber','')),int(v.get('number') or v.get('vnumber','')))
                except ValueError as exc:raise ValueError('Buch-, Kapitel- oder Versnummer fehlt oder ist ungültig.') from exc
                if not 1<=key[0]<=66 or min(key[1:])<1:raise ValueError('Nicht unterstützte Bibelnummerierung: '+str(key))
                if key in seen:raise ValueError('Doppelte Versnummer: '+str(key))
                text=''.join(v.itertext()).strip()
                if not text:continue
                seen.add(key);rows.append((*key,text))
    if not rows:raise ValueError('Keine Bibelverse gefunden.')
    return metadata,rows

def save_translation(db,name,metadata,rows):
    name=name.strip()
    if not name or any(c in name for c in '();'):raise ValueError('Bitte einen Namen ohne Klammern oder Semikolon verwenden.')
    if not rows:raise ValueError('Keine Verse zum Speichern.')
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS bible_modules(version TEXT PRIMARY KEY,title TEXT,copyright TEXT,source TEXT)')
        db.execute('DELETE FROM verses WHERE version=?',(name,))
        db.executemany('INSERT INTO verses(version,book,chapter,verse,text) VALUES(?,?,?,?,?)',((name,*r) for r in rows))
        db.execute('INSERT OR REPLACE INTO bible_modules VALUES(?,?,?,?)',(name,metadata['title'],metadata['copyright'],metadata['source']))
    return len(rows)

def installed_versions(db):
    return [r[0] for r in db.execute('SELECT DISTINCT version FROM verses ORDER BY version')]

def default_version(db,saved):
    versions=installed_versions(db)
    return saved if saved in versions else (versions[0] if versions else '')
