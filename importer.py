"""Independent, standard-library import prototype; no original program code."""
import argparse, json, re, zipfile, unicodedata
from pathlib import Path, PurePosixPath

# Correct only unambiguous UTF-8 byte sequences misread as Windows-1252/Latin-1.
# Do not reinterpret a complete otherwise valid German or international text.
_MOJIBAKE={}
for _char in 'äöüÄÖÜßẞéèêáàâçñ–—„“”‘’…':
    for _codec in ('cp1252','latin-1'):
        try:_wrong=_char.encode('utf-8').decode(_codec)
        except UnicodeDecodeError:continue
        _MOJIBAKE[_wrong]=_char
_MOJIBAKE_PATTERN=re.compile('|'.join(re.escape(s) for s in sorted(_MOJIBAKE,key=len,reverse=True)))

def normalize_text(text):
    return unicodedata.normalize('NFC',_MOJIBAKE_PATTERN.sub(lambda m:_MOJIBAKE[m.group()],text))

def decode(data):
    if data.startswith((b'\xff\xfe\x00\x00',b'\x00\x00\xfe\xff')):
        text=data.decode('utf-32')
    elif data.startswith((b'\xff\xfe',b'\xfe\xff')):
        text=data.decode('utf-16')
    elif len(data)>=4 and len(data)%2==0 and data[1::2].count(0)>len(data)//8 and not data[::2].count(0)>len(data)//8:
        text=data.decode('utf-16-le')
    elif len(data)>=4 and len(data)%2==0 and data[::2].count(0)>len(data)//8 and not data[1::2].count(0)>len(data)//8:
        text=data.decode('utf-16-be')
    else:
        try:text=data.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:text=data.decode('cp1252')
            except UnicodeDecodeError:text=data.decode('latin-1')
    return normalize_text(text)

def property_value(value):
    """Delphi text-form string literals: 'Gr'#252#223'e' or plain tokens."""
    if not value.startswith(("'",'#')):return value
    tokens=re.compile(r"'(?:''|[^'])*'|#(?:\$[0-9A-Fa-f]+|\d+)")
    parts=[];pos=0
    for m in tokens.finditer(value):
        if value[pos:m.start()].strip():return value
        token=m.group()
        if token.startswith("'"):parts.append(token[1:-1].replace("''","'"))
        else:
            try:
                code=int(token[2:],16) if token.startswith('#$') else int(token[1:])
                if not 0<=code<=0x10ffff or 0xd800<=code<=0xdfff:return value
                parts.append(chr(code))
            except ValueError:return value
        pos=m.end()
    if not parts or value[pos:].strip():return value
    return normalize_text(''.join(parts))

def section_key(s):
    s=s.strip().rstrip(':').casefold()
    return re.sub(r'^(verse|strophe)\b','vers',re.sub(r'^chorus$','refrain',s))

def song(data):
    text=decode(data); blocks=re.split(r'^---\s*$',text,flags=re.M); meta={}
    for line in blocks[0].splitlines():
        if line.startswith('#') and '=' in line:
            k,v=line[1:].split('=',1); meta[k]=v
    sections=[]
    for block in blocks[1:]:
        lines=block.strip('\r\n').splitlines()
        if not lines: continue
        label,*lyrics=lines
        if lyrics and section_key(lyrics[0])==section_key(label): lyrics.pop(0)
        sections.append({'label':label,'text':'\n'.join(lyrics)})
    order=meta.get('VerseOrder','').split(',') if meta.get('VerseOrder') else [x['label'] for x in sections]
    return {'metadata':meta,'sections':sections,'order':order,'warnings':[f'Unbekannter Abschnitt: {x}' for x in order if section_key(x) not in {section_key(y['label']) for y in sections}]}

def song_marker(props, churchtools=False):
    """Known export markers; blue is a ChurchTools-specific heuristic."""
    title=props.get('Caption','')
    if re.search(r'\s[-–]\s[^\r\n]*\barrangement\s*$',title,re.I):return True
    if churchtools and not props.get('FileName','').strip() and props.get('Color','').strip().casefold() in ('clblue','16711680','$00ff0000'):return True
    return False

def missing_songs(rows):
    return [row for row in rows if row.get('kind')=='song' and not row.get('song')]

def schedule(data, lookup, churchtools=False):
    text=decode(data); entries=[]
    for block in re.findall(r'^\s*item\s*\n(.*?)^\s*end\s*>?\s*$',text,re.M|re.S):
        props={}
        for k,v in re.findall(r'^\s*(\w+)\s*=\s*(.*?)\s*$',block,re.M):
            props[k]=property_value(v)
        title=props.get('Caption',''); filename=props.get('FileName',''); row={'title':title,'properties':props,'kind':'note'}
        if title.casefold().startswith('bibel:'):
            row.update(kind='bible_reference',reference=title.split(':',1)[1].strip(),status='Bibeltext noch nicht aufgelöst')
        elif filename.lower().endswith('.sng'):
            found=lookup(filename); row.update(kind='song',song=None)
            if found is None: row['warning']='.sng-Lieddatei fehlt oder ist mehrdeutig'
            else:
                try:
                    parsed=song(found)
                    if not parsed['sections'] or not any(p['text'].strip() for p in parsed['sections']):raise ValueError('Kein Liedtext')
                    row['song']=parsed
                except (ValueError,UnicodeError) as e:row['warning']='Ungültige .sng-Lieddatei: '+str(e)
        elif song_marker(props,churchtools): row.update(kind='song',warning='Keine .sng-Lieddatei hinterlegt' if not filename else 'Keine gültige .sng-Lieddatei hinterlegt')
        elif filename: row.update(kind='media',status='Noch nicht unterstützt')
        entries.append(row)
    if not entries: raise ValueError('Keine unterstützten Ablaufpositionen gefunden')
    return entries

def basename(s): return normalize_text(PurePosixPath(s.replace('\\','/')).name).casefold()

def heading_key(title):
    """Match exact labels ignoring capitalization and redundant whitespace."""
    return ' '.join(title.split()).casefold()

def churchtools_headings(entries):
    """Convert non-song/Bible items and collapse duplicate headings in one block.

    A song or Bible reference always starts a new block. Original metadata
    of merged entries is retained for inspection; never merge songs or verses.
    """
    result=[];seen={}
    for entry in entries:
        if entry['kind'] in ('song','bible_reference'):
            result.append(entry);seen.clear();continue
        row=dict(entry)
        title=row.get('title','').strip() or 'Unbenannter Programmpunkt'
        key=heading_key(title)
        if key in seen:
            seen[key].setdefault('merged_properties',[]).append(row.get('properties',{}))
            continue
        row.update(kind='heading',title=title,project=False,outputs=['Beamer'],
                   heading_bg='#E7D1B9',heading_fg='#51352A',heading_size=56,
                   imported_kind=entry['kind'])
        row.pop('warning',None)
        seen[key]=row;result.append(row)
    return result

def import_path(path, churchtools=None):
    """Auto-detect ChurchTools Schedule.col; allow explicit override."""

    path=Path(path)
    if path.suffix.lower()=='.zip':
        with zipfile.ZipFile(path) as z:
            files=[i for i in z.infolist() if not i.is_dir()]
            if len(files)>10000 or sum(i.file_size for i in files)>512*1024**2: raise ValueError('Archiv überschreitet Prototyp-Limit')
            cols=[i for i in files if i.filename.lower().endswith('.col')]
            if len(cols)!=1: raise ValueError('Genau ein Ablaufplan erforderlich')
            def lookup(name):
                matches=[i for i in files if basename(i.filename)==basename(name)]
                return z.read(matches[0]) if len(matches)==1 else None
            ct=basename(cols[0].filename)=='schedule.col' if churchtools is None else churchtools
            rows=schedule(z.read(cols[0]),lookup,churchtools=ct)
            return churchtools_headings(rows) if ct else rows
    def lookup(name):
        matches=[p for p in path.parent.rglob('*') if p.is_file() and basename(p.name)==basename(name)]
        return matches[0].read_bytes() if len(matches)==1 else None
    ct=path.name.casefold()=='schedule.col' if churchtools is None else churchtools
    rows=schedule(path.read_bytes(),lookup,churchtools=ct)
    return churchtools_headings(rows) if ct else rows

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('path'); args=p.parse_args(); print(json.dumps(import_path(args.path),ensure_ascii=False,indent=2))
