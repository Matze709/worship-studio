"""Independent, standard-library import prototype; no original program code."""
import argparse, json, re, zipfile
from pathlib import Path, PurePosixPath

def decode(data):
    if data.startswith((b'\xff\xfe',b'\xfe\xff')): return data.decode('utf-16')
    try: return data.decode('utf-8-sig')
    except UnicodeDecodeError: return data.decode('cp1252')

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

def schedule(data, lookup):
    text=decode(data); entries=[]
    for block in re.findall(r'^\s*item\s*\n(.*?)^\s*end\s*>?\s*$',text,re.M|re.S):
        props={}
        for k,v in re.findall(r'^\s*(\w+)\s*=\s*(.*?)\s*$',block,re.M):
            props[k]=v[1:-1].replace("''", "'") if v.startswith("'") and v.endswith("'") else v
        title=props.get('Caption',''); filename=props.get('FileName',''); row={'title':title,'properties':props,'kind':'note'}
        if title.casefold().startswith('bibel:'):
            row.update(kind='bible_reference',reference=title.split(':',1)[1].strip(),status='Bibeltext noch nicht aufgelöst')
        elif filename.lower().endswith('.sng'):
            found=lookup(filename); row.update(kind='song',song=song(found) if found is not None else None)
            if found is None: row['warning']='Lieddatei fehlt oder ist mehrdeutig'
        elif filename: row.update(kind='media',status='Noch nicht unterstützt')
        elif title.casefold().endswith(' - standard-arrangement'): row.update(kind='song',warning='Keine Lieddatei angegeben')
        entries.append(row)
    if not entries: raise ValueError('Keine unterstützten Ablaufpositionen gefunden')
    return entries

def basename(s): return PurePosixPath(s.replace('\\','/')).name.casefold()

def import_path(path):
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
            return schedule(z.read(cols[0]),lookup)
    def lookup(name):
        matches=[p for p in path.parent.rglob('*') if p.is_file() and basename(p.name)==basename(name)]
        return matches[0].read_bytes() if len(matches)==1 else None
    return schedule(path.read_bytes(),lookup)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('path'); args=p.parse_args(); print(json.dumps(import_path(args.path),ensure_ascii=False,indent=2))
