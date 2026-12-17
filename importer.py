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

_SECTION_HEADING=re.compile(r'(?:Vers|Verse|Strophe|Refrain|Chorus|Bridge|Brücke|Pre[- ]?Chorus|Pre[- ]?Refrain|Teil|Part|Intro|Outro|Schluss|Zwischenspiel)(?:\s*\d+)?\s*:?',re.I)
_SEPARATOR=re.compile(r'-{2,3}')

def normalize_song_sections(item):
    """Repair legacy imports containing section headings after double-dash lines."""
    sections=[];expansions={};changed=False
    for part in item.get('sections',[]):
        lines=part.get('text','').splitlines()
        label=part['label'];body=[];labels=[];idx=0
        def emit():
            text='\n'.join(body).strip('\n')
            if not text.strip():return
            sections.append(dict(part,label=label,text=text));labels.append(label)
        while idx<len(lines):
            line=lines[idx]
            if _SEPARATOR.fullmatch(line.strip()):
                following=idx+1
                while following<len(lines) and not lines[following].strip():following+=1
                if following<len(lines) and _SECTION_HEADING.fullmatch(lines[following].strip()):
                    emit();body=[];label=lines[following].strip().rstrip(':').strip()
                    idx=following+1;changed=True;continue
            body.append(line);idx+=1
        emit()
        expansions[section_key(part['label'])]=labels
    if not changed:return item
    # Keep an explicit complete playback order; expand legacy orders that
    # only refer to the first section of a formerly merged block.
    keys={section_key(p['label']) for p in sections}
    original_order=item.get('order') or [p['label'] for p in item.get('sections',[])]
    listed={section_key(label) for label in original_order}
    order=[]
    for label in original_order:
        expanded=expansions.get(section_key(label),[label])
        if len(expanded)>1 and any(section_key(v) not in listed for v in expanded[1:]):
            order.extend(v for n,v in enumerate(expanded) if n==0 or section_key(v) not in listed)
        else:order.append(label)
    # A repeated heading can describe an identical repeated chorus. Do not
    # silently discard conflicting lyrics under the same name.
    unique={}
    for part in sections:
        key=section_key(part['label'])
        if key in unique and unique[key]['text']!=part['text']:return item
        unique.setdefault(key,part)
    result=dict(item,sections=list(unique.values()),order=order)
    result['metadata']=dict(item.get('metadata',{}))
    if 'VerseOrder' in result['metadata']:result['metadata']['VerseOrder']=','.join(order)
    result['warnings']=[f'Unbekannter Abschnitt: {v}' for v in order if section_key(v) not in keys]
    return result

def section_pages(text):
    """A standalone -- is a hard slide break, not projected lyric text."""
    pages=[];lines=[]
    def flush():
        while lines and not lines[-1].strip():lines.pop()
        while lines and not lines[0].strip():lines.pop(0)
        pages.extend('\n'.join(lines[i:i+6]) for i in range(0,len(lines),6))
        lines.clear()
    for line in text.splitlines():
        if _SEPARATOR.fullmatch(line.strip()):flush()
        else:lines.append(line)
    flush()
    return pages

def normalize_plan_songs(rows):
    for row in rows:
        if isinstance(row.get('song'),dict):row['song']=normalize_song_sections(row['song'])
        if row.get('kind')=='combination':
            normalize_plan_songs([child for k in ('visual','content') if isinstance((child:=row.get(k)),dict)])

def song(data):
    text=decode(data); meta={}
    # The first separator introduces the lyric body; subsequent double
    # dashes can indicate either a named section or a slide break.
    first=re.search(r'^[ \t]*-{2,3}[ \t]*\r?$',text,flags=re.M)
    blocks=[text] if first is None else [text[:first.start()]]+re.split(r'^[ \t]*---[ \t]*\r?$',text[first.end():],flags=re.M)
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
    return normalize_song_sections({'metadata':meta,'sections':sections,'order':order,'warnings':[f'Unbekannter Abschnitt: {x}' for x in order if section_key(x) not in {section_key(y['label']) for y in sections}]})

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
