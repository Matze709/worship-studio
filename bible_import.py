"""Local XML Bible import and export: Zefania and numbered book/chapter/verse XML."""
from pathlib import Path
import re
import os
import tempfile
import xml.etree.ElementTree as ET

# Verse-part suffixes (a/b) are reference annotations. Our XML modules
# index whole verses by integer, so keep the notation in the plan while
# resolving the complete numbered verses; never guess a textual split.
BIBLE_VERSE_RANGE=r'(?:[,:]\s*(\d+)(?:\s*[aAbB](?!\w))?(?:\s*[-–—−]\s*(\d+)(?:\s*[aAbB](?!\w))?)?)?'

def has_partial_verse(reference):
    return bool(re.search(r'\d\s*[aAbB](?!\w)',reference.split('(',1)[0]))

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
    # Exported Zefania uses biblename for the installed display name and
    # INFORMATION for the original title and attribution.
    display_name=root.get('biblename') if tag=='xmlbible' else None
    for e in root.iter():
        kind=local_tag(e)
        if kind=='rights' and not metadata['copyright']:metadata['copyright']=''.join(e.itertext()).strip()
        if kind=='source' and tag=='xmlbible' and not metadata['source']:metadata['source']=''.join(e.itertext()).strip()
    if tag=='xmlbible':
        information=next((e for e in root if local_tag(e)=='information'),None)
        original_title=next((e for e in information if local_tag(e)=='title'),None) if information is not None else None
        if original_title is not None:
            metadata['title']=''.join(original_title.itertext()).strip() or metadata['title']
        elif not display_name:
            legacy_title=next((e for e in root.iter() if local_tag(e)=='title'),None)
            if legacy_title is not None:metadata['title']=''.join(legacy_title.itertext()).strip() or metadata['title']
    title=display_name or metadata['title']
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

def export_translation(db,name,path):
    """Export a single installed translation as UTF-8 Zefania XML.

    No database changes. Write to a temporary sibling first so failed exports
    cannot truncate a previously saved XML.
    """
    path=Path(path)
    if path.suffix.casefold()!='.xml':raise ValueError('Bitte eine Datei mit der Endung .xml wählen.')
    rows=db.execute('SELECT book,chapter,verse,text FROM verses WHERE version=? ORDER BY book,chapter,verse',(name,)).fetchall()
    if not rows:raise ValueError('Die gewählte Übersetzung enthält keine gespeicherten Verse.')
    title,copyright,source=name,'',''
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_modules'").fetchone():
        meta=db.execute('SELECT title,copyright,source FROM bible_modules WHERE version=?',(name,)).fetchone()
        if meta:title,copyright,source=meta
    root=ET.Element('XMLBIBLE',{'biblename':name})
    info=ET.SubElement(root,'INFORMATION')
    for key,value in [('title',title or name),('rights',copyright),('source',source)]:
        if value:ET.SubElement(info,key).text=value
    current_book=current_chapter=None
    for book,chapter,verse,text in rows:
        if not 1<=book<=66 or min(chapter,verse)<1 or not text or not text.strip():
            raise ValueError(f'Ungültiger gespeicherter Vers: {book}:{chapter}:{verse}')
        if current_book!=book:
            book_node=ET.SubElement(root,'BIBLEBOOK',{'bnumber':str(book)})
            current_book=book;current_chapter=None
        if current_chapter!=chapter:
            chapter_node=ET.SubElement(book_node,'CHAPTER',{'cnumber':str(chapter)})
            current_chapter=chapter
        ET.SubElement(chapter_node,'VERS',{'vnumber':str(verse)}).text=text
    ET.indent(root,space='  ')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',dir=path.parent,prefix='.bible-export-',suffix='.xml',delete=False) as out:
            temp=Path(out.name)
            ET.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
        # Verify the generated file is valid for our own importer before
        # publishing it. Detect invalid XML characters or lost verse text.
        _,exported=read_bible_xml(temp)
        if exported!=rows:raise ValueError('Der XML-Export würde Versdaten verändern.')
        os.replace(temp,path)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return len(rows)


def save_translation(db,name,metadata,rows):
    name=name.strip()
    if not name or any(c in name for c in '();'):raise ValueError('Bitte einen Namen ohne Klammern oder Semikolon verwenden.')
    if not rows:raise ValueError('Keine Verse zum Speichern.')
    if resolve_version(db,name)!=name:raise ValueError('Dieser Name gehört bereits zu einer umbenannten Übersetzung.')
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS bible_modules(version TEXT PRIMARY KEY,title TEXT,copyright TEXT,source TEXT)')
        db.execute('DELETE FROM verses WHERE version=?',(name,))
        db.executemany('INSERT INTO verses(version,book,chapter,verse,text) VALUES(?,?,?,?,?)',((name,*r) for r in rows))
        db.execute('INSERT OR REPLACE INTO bible_modules VALUES(?,?,?,?)',(name,metadata['title'],metadata['copyright'],metadata['source']))
    return len(rows)

def installed_versions(db):
    return [r[0] for r in db.execute('SELECT DISTINCT version FROM verses ORDER BY version')]

# Edition-aware aliases. An explicit year must never select a different edition.
_VERSION_FAMILIES={
    'schlachter':('schlachter','schl','sch','slt','sl','s'),
    'luther':('lutherbibel','luther','lut','lu','luth','lutherübersetzung'),
    'elberfelder':('elberfelderbibel','elberfelder','elb','uelb','elberf','revidierte elberfelder','unrevidierte elberfelder'),
    'ngue':('neue genfer übersetzung','neue genfer','ngü','ngue','ngu'),
    'hfa':('hoffnung für alle','hfa'),
    'neue':('neue evangelistische übersetzung','neue evangelistische','neü','neue','neü bibel.heute','bibel.heute'),
    'gnb':('gute nachricht bibel','gute nachricht','gnb','gn'),
    'eue':('einheitsübersetzung','eü','eue','eub','eu'),
    'nlb':('neues leben bibel','neues leben','nlb','nl'),
    'menge':('menge bibel','menge','meng','men'),
    'zuercher':('zürcher bibel','zürcher','zb','zu'),
    'basis':('basisbibel','basis bibel','bb'),
    'buber':('buber rosenzweig','buber'),
    'kingjames':('king james version','king james','kjv'),
    'niv':('new international version','niv'),
    'esv':('english standard version','esv'),
}

def translation_key(value):
    import unicodedata
    value=unicodedata.normalize('NFKC',str(value)).casefold().translate(str.maketrans({'ä':'ae','ö':'oe','ü':'ue'}))
    return ''.join(ch for ch in value if ch.isalnum())

def translation_identity(value,*,strict=False):
    """Recognize known edition names even inside descriptive XML module titles."""
    import unicodedata
    normalized=unicodedata.normalize('NFKC',str(value)).casefold().translate(str.maketrans({'ä':'ae','ö':'oe','ü':'ue'}))
    normalized=re.sub(r'[^\w]+',' ',normalized).strip().replace('_',' ')
    families=set();years=set()
    for family,aliases in _VERSION_FAMILIES.items():
        for alias in aliases:
            # Long descriptive names and short codes with optional edition year.
            words=re.findall(r'[^\W_]+',alias.casefold().translate(str.maketrans({'ä':'ae','ö':'oe','ü':'ue'})))
            pattern=r'(?<![a-z0-9])'+r'\s*'.join(map(re.escape,words))+r'(?:\s*(\d{4}|\d{2}))?(?![a-z0-9])'
            for m in re.finditer(pattern,normalized):
                if alias in ('neue','neü') and m.group(0)!=normalized:continue
                if strict and m.group(0)!=normalized:continue
                families.add(family)
                if m[1]:
                    year=int(m[1])
                    if len(m[1])==2:
                        historical=(family,year) in (('elberfelder',5),('luther',12))
                        year=(2000 if year<=30 and not historical else 1900)+year
                    years.add(year)
    if len(families)!=1:return None
    # Some metadata includes a descriptive edition year separated from the name.
    years.update(map(int,re.findall(r'(?<!\d)(?:18|19|20)\d{2}(?!\d)',normalized)))
    return (next(iter(families)),next(iter(years)) if len(years)==1 else None) if len(years)<=1 else None

def translation_catalog(db):
    """Installed names plus locally recorded original titles and rename aliases."""
    catalog={name:[] for name in installed_versions(db)}
    for table,column in (('bible_modules','title'),('bible_version_aliases','alias')):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            for name,label in db.execute(f'SELECT version,{column} FROM {table}'):
                if name in catalog and label:catalog[name].append(label)
    return catalog

def match_translation(value,versions):
    catalog=versions if isinstance(versions,dict) else {name:[] for name in versions}
    if value in catalog:return value
    key=translation_key(value)
    matches=[name for name in catalog if translation_key(name)==key]
    if matches:return matches[0] if len(matches)==1 else None
    matches=[name for name,labels in catalog.items() if any(translation_key(label)==key for label in labels)]
    if matches:return matches[0] if len(matches)==1 else None
    identity=translation_identity(value,strict=True)
    if identity is None:return None
    family,year=identity
    matches=[]
    for name,labels in catalog.items():
        # A specific edition in the current display name takes precedence over
        # historical names. A generic name can be clarified by XML metadata.
        current=translation_identity(name)
        identities=[i for label in labels if (i:=translation_identity(label))]
        if current and current[1] is not None:identities=[current]
        elif current:identities=[current,*[i for i in identities if i[0]==current[0]]]
        if any(f==family and (year is None or y==year) for f,y in identities):matches.append(name)
    return matches[0] if len(matches)==1 else None

def default_version(db,saved):
    versions=installed_versions(db)
    saved=resolve_version(db,saved)
    return saved if saved in versions else (versions[0] if versions else '')

def churchtools_default_version(db,saved,current):
    """The CT preference is independent of the regular Bible selection."""
    versions=installed_versions(db)
    saved=resolve_version(db,saved) if isinstance(saved,str) and saved else ''
    return saved if saved in versions else default_version(db,current)


def resolve_version(db,name):
    """Old saved plans continue to work after a local module rename."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_version_aliases'").fetchone():return name
    row=db.execute('SELECT version FROM bible_version_aliases WHERE alias=?',(name,)).fetchone()
    return row[0] if row else name

def rename_translation(db,old,new):
    new=new.strip()
    if not new or len(new)>100 or any(c in new for c in '();') or any(ord(c)<32 for c in new):
        raise ValueError('Bitte einen Namen mit 1–100 Zeichen ohne Klammern oder Semikolon verwenden.')
    if old not in installed_versions(db):raise ValueError('Übersetzung nicht installiert.')
    if old==new:return old
    if new in installed_versions(db):raise ValueError('Eine Übersetzung mit diesem Namen ist bereits installiert.')
    if resolve_version(db,new) not in (new,old):raise ValueError('Dieser Name gehört bereits zu einer anderen Übersetzung.')
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS bible_version_aliases(alias TEXT PRIMARY KEY,version TEXT NOT NULL)')
        db.execute('UPDATE verses SET version=? WHERE version=?',(new,old))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_modules'").fetchone():
            db.execute('UPDATE bible_modules SET version=? WHERE version=?',(new,old))
        db.execute('DELETE FROM bible_version_aliases WHERE alias=?',(new,))
        db.execute('UPDATE bible_version_aliases SET version=? WHERE version=?',(new,old))
        db.execute('INSERT INTO bible_version_aliases(alias,version) VALUES(?,?)',(old,new))
    return new

def normalize_plan_versions(db,rows):
    """Update explicit version labels in Bible rows, including combination children."""
    for row in rows:
        if row.get('kind')=='bible_reference' and isinstance(row.get('reference'),str):
            old=row['reference']
            parts=[]
            for part in old.split(';'):
                stripped=part.rstrip()
                prefix,sep,suffix=stripped.rpartition('(')
                if sep and suffix.endswith(')') and suffix[:-1] and ')' not in suffix[:-1]:
                    part=prefix+'('+resolve_version(db,suffix[:-1])+')'+part[len(stripped):]
                parts.append(part)
            new=';'.join(parts)
            if new!=old:
                row['reference']=new
                if isinstance(row.get('title'),str):row['title']=row['title'].replace(old,new)
        elif row.get('kind')=='combination':
            normalize_plan_versions(db,[child for key in ('visual','content') if isinstance((child:=row.get(key)),dict)])

def delete_translation(db,name):
    """Remove one installed module and its metadata and obsolete aliases."""
    if name not in installed_versions(db):
        raise ValueError('Übersetzung nicht installiert.')
    with db:
        db.execute('DELETE FROM verses WHERE version=?',(name,))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_modules'").fetchone():
            db.execute('DELETE FROM bible_modules WHERE version=?',(name,))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bible_version_aliases'").fetchone():
            db.execute('DELETE FROM bible_version_aliases WHERE version=? OR alias=?',(name,name))
