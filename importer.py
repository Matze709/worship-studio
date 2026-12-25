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
    """Delphi text-form strings, including + concatenation across lines."""
    value=value.strip()
    if not value.startswith(("'",'#')):return value
    tokens=re.compile(r"'(?:''|[^'])*'|#(?:\$[0-9A-Fa-f]+|\d+)")
    parts=[];pos=0
    for m in tokens.finditer(value):
        gap=value[pos:m.start()].strip()
        # A plus between literals joins them; a plus inside a literal is text.
        if gap and (gap!='+' or not parts):return value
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

_SECTION_HEADING=re.compile(r'(?:Vers|Verse|Strophe|Refrain|Chorus|Bridge|Brücke|Pre[- ]?Chorus|Pre[- ]?Refrain|Teil|Part|Intro|Outro|Schluss|Zwischenspiel)(?:\s*\d+)?(?:\s+[-–—]\s+[^,]+)?\s*:?',re.I)
_SEPARATOR=re.compile(r'-{2,3}')

def normalize_song_sections(item):
    """Separate lyric definitions from playback occurrences and repair legacy imports."""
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
        if len(labels)>1:expansions[section_key(part['label'])]=labels
    if not changed:sections=item.get('sections',[])
    # Keep an explicit complete playback order; expand legacy orders that
    # only refer to the first section of a formerly merged block.
    original_order=item.get('order') or [p['label'] for p in item.get('sections',[])]
    listed={section_key(label) for label in original_order}
    order=[]
    for label in original_order:
        expanded=expansions.get(section_key(label),[label])
        if len(expanded)>1 and any(section_key(v) not in listed for v in expanded[1:]):
            order.extend(v for n,v in enumerate(expanded) if n==0 or section_key(v) not in listed)
        else:order.append(label)
    # Consecutive same-name blocks with distinct text are pages of one
    # section. Identical blocks start a new occurrence (intentional repeats).
    runs=[]
    for part in sections:
        key=section_key(part['label'])
        if runs and runs[-1][0]==key and part['text'] not in [p['text'] for p in runs[-1][1]]:
            runs[-1][1].append(part)
        else:runs.append((key,[part]))
    reserved={section_key(p['label']) for p in sections}
    definitions={};unique=[];physical={};logical={}
    for run_id,(key,parts) in enumerate(runs):
        body='\n'.join(p['text'] for p in parts)
        variants=definitions.setdefault(key,{})
        if body not in variants:
            label=parts[0]['label']
            if variants:
                # Non-adjacent, genuinely different lyrics cannot safely be
                # assumed to be a continuation. Preserve their own definition.
                n=2
                while section_key(f'{label} (Variante {n})') in reserved:n+=1
                label=f'{label} (Variante {n})'
                reserved.add(section_key(label))
            variants[body]=label
            unique.append(dict(parts[0],label=label,text=body))
        name=variants[body]
        logical.setdefault(key,[]).append(name)
        physical.setdefault(key,[]).extend([(run_id,name)]*len(parts))
    from collections import Counter
    counts=Counter(section_key(v) for v in order)
    consumed=Counter()
    sequence=[];previous_run=None
    for v in order:
        key=section_key(v);index=consumed[key];consumed[key]+=1
        if key not in logical:
            sequence.append(v);previous_run=None;continue
        # A flattened order refers to each physical block once. Consolidate
        # only adjacent references to the same run; otherwise respect the
        # explicitly specified logical repetitions.
        if len(physical[key])>len(logical[key]) and counts[key]==len(physical[key]):
            run_id,name=physical[key][index]
            if run_id!=previous_run:sequence.append(name)
            previous_run=run_id
        else:
            choices=logical[key]
            sequence.append(choices[index%len(choices)])
            previous_run=None
    if not changed and unique==item.get('sections',[]) and sequence==original_order:return item
    result=dict(item,sections=unique,order=sequence)
    result['metadata']=dict(item.get('metadata',{}))
    if 'VerseOrder' in result['metadata']:result['metadata']['VerseOrder']=','.join(sequence)
    keys={section_key(p['label']) for p in unique}
    result['warnings']=[f'Unbekannter Abschnitt: {v}' for v in sequence if section_key(v) not in keys]
    return result

def section_pages(text, max_lines=0):
    """Keep sections whole by default; ignore SNG slide separators in display."""
    lines=[line for line in text.splitlines() if not _SEPARATOR.fullmatch(line.strip())]
    while lines and not lines[-1].strip():lines.pop()
    while lines and not lines[0].strip():lines.pop(0)
    if not lines:return []
    limit=max_lines if isinstance(max_lines,int) and max_lines>0 else len(lines)
    return ['\n'.join(lines[i:i+limit]) for i in range(0,len(lines),limit)]


def normalize_plan_songs(rows):
    for row in rows:
        if isinstance(row.get('song'),dict):row['song']=normalize_song_sections(row['song'])
        if row.get('kind')=='combination':
            normalize_plan_songs([child for k in ('visual','content') if isinstance((child:=row.get(k)),dict)])

# Read SNG aliases without changing the original header keys. In particular
# SongBeamer's #(c) is copyright, not an unknown extra field.
SONG_METADATA_ALIASES={
    'Title':('Title',), 'Author':('Author',),
    'Composer':('Composer','Music'), 'CCLI':('CCLI','CCLI-Lizenz','CCLI-License'),
    'Copyright':('Copyright','(c)','©'), 'Publisher':('Publisher','Verlag'),
    'Categories':('Categories','Category'),
}
def song_metadata_value(metadata,key):
    aliases=SONG_METADATA_ALIASES.get(key,(key,))
    for alias in aliases:
        for name,value in metadata.items():
            if name.casefold()==alias.casefold() and str(value).strip():return value
    return ''

def update_song_metadata(metadata,values):
    """Apply edits to original SNG keys, preserving all untouched headers."""
    result=dict(metadata)
    for key,value in values.items():
        if value==song_metadata_value(metadata,key):continue
        aliases=SONG_METADATA_ALIASES.get(key,(key,))
        matches=[name for name in metadata if name.casefold() in {a.casefold() for a in aliases}]
        if matches:
            for name in matches:result[name]=value
        elif value or key=='Title':result[key]=value
    return result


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
        # Delphi wraps long strings (even their extensions) across lines.
        # Bound each value by the next property, not the next newline.
        fields=list(re.finditer(r'^[ \t]*(\w+)[ \t]*=[ \t]*',block,re.M))
        for index,field in enumerate(fields):
            end=fields[index+1].start() if index+1<len(fields) else len(block)
            value=block[field.end():end].strip()
            if value and not value.startswith(("'",'#')):
                value=value.splitlines()[0].strip()
            props[field.group(1)]=property_value(value)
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
        if entry['kind'] in ('song','bible_reference','image','presentation','native_presentation') or (entry['kind']=='media' and entry.get('path')) or entry.get('missing_media'):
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
    """Auto-detect portable JSON/COL archives and ignore OS metadata."""
    from plan_transfer import load_plan
    return load_plan(path,churchtools=churchtools)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('path'); args=p.parse_args(); print(json.dumps(import_path(args.path),ensure_ascii=False,indent=2))
