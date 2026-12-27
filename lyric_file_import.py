"""Extract editable song text from local files, without executing document content."""
from pathlib import Path
import zipfile
import re
import os
import tempfile
import xml.etree.ElementTree as ET
from importer import decode, normalize_text, normalize_song_sections, section_key

def fragmented_score_text(text):
    """Reject the characteristic syllable-per-line PDF drawing order.
    Normal lyric sheets may have short lines; require several independent
    indicators before declining the plain text fallback.
    """
    import re
    lines=[line.strip() for line in text.splitlines() if line.strip()]
    if len(lines)<18:return False
    short=sum(len(line.split())<=1 and len(line)<=9 for line in lines)
    cues={m[1] for line in lines if (m:=re.match(r'^\(?(\d{1,2})\.\s+\S',line))}
    chords=sum(bool(re.fullmatch(r'(?:[A-GH](?:#|b|is|es)?(?:m|maj|min|dim|sus|add)?\d*(?:/[A-GH])?\s*)+',line)) for line in lines)
    return short/len(lines)>=.60 and (len(cues)>=2 or chords>=2)

def pdf_text(path):
    import pypdfium2 as pdfium
    doc=pdfium.PdfDocument(str(path))
    parts=[]
    try:
        if len(doc)>100:raise ValueError('PDF enthält zu viele Seiten.')
        for page in doc:
            try:
                tp=page.get_textpage()
                try:parts.append(tp.get_text_range())
                finally:tp.close()
            finally:page.close()
    finally:doc.close()
    text=normalize_text('\n\n'.join(parts)).strip()
    if not text:raise ValueError('Kein Text gefunden. Gescannte PDFs benötigen Texterkennung (OCR).')
    if fragmented_score_text(text):
        raise ValueError('Notenblatt erkannt, aber die Verse konnten nicht sicher zugeordnet werden. Bitte eine Liedtext-PDF oder SNG-Datei verwenden.')
    return text

_METADATA=re.compile(r'^(Titel|Title|Text|Autor|Author|Words|Musik|Music|Komponist|Composer|CCLI(?:[- ](?:Nummer|Nr\.?|Song(?:\s*#)?))?|Copyright|Verlag|Publisher|Reihenfolge|Ablauf|VerseOrder)\s*[:=]\s*(.+)$',re.I)
_META_KEYS={'titel':'Title','title':'Title','text':'Author','autor':'Author','author':'Author','words':'Author','musik':'Composer','music':'Composer','komponist':'Composer','composer':'Composer','copyright':'Copyright','verlag':'Publisher','publisher':'Publisher','reihenfolge':'VerseOrder','ablauf':'VerseOrder','verseorder':'VerseOrder'}
_HEADING=re.compile(r'^(Vers(?:e)?|Strophe|Refrain|Chorus|Ref\.?|Bridge|Brücke|Pre[- ]?Chorus|Pre[- ]?Refrain|Intro|Outro|Schluss|Zwischenspiel)(?:\s*(\d+))?\s*(?::\s*(.*))?$',re.I)
_NUMBERED=re.compile(r'^\(?([1-9]\d?)[.)]\)?(?:\s+(.*)|$)')
def pdf_heading(line):
    m=_HEADING.fullmatch(line)
    if m:
        name=m[1].casefold().rstrip('.')
        label={'vers':'Vers','verse':'Vers','strophe':'Vers','refrain':'Refrain','chorus':'Refrain','ref':'Refrain','brücke':'Bridge','schluss':'Outro','pre refrain':'Pre-Chorus','pre-refrain':'Pre-Chorus','pre chorus':'Pre-Chorus','prechorus':'Pre-Chorus','pre-chorus':'Pre-Chorus'}.get(name,name.capitalize())
        return label+(' '+m[2] if m[2] else ''),m[3] or ''
    m=_NUMBERED.fullmatch(line)
    if m:return 'Vers '+m[1],m[2] or ''
    return None

def parse_pdf_text(text,fallback_title):
    """Keep actual lyric lines, explicit verse boundaries and playback order."""
    lines=[line.strip() for line in normalize_text(text).splitlines()]
    lines=[line for line in lines if line]
    if not lines:raise ValueError('Kein Liedtext erkannt.')
    meta={'Title':fallback_title};sections=[];warnings=[]
    # Printed titles must not become the first lyric. Only infer one when
    # supported by the filename or an immediately following heading/byline.
    first=lines[0]
    if not pdf_heading(first) and not _METADATA.fullmatch(first) and (first.casefold()==fallback_title.casefold() or (len(lines)>1 and (pdf_heading(lines[1]) or _METADATA.fullmatch(lines[1])))):
        meta['Title']=lines.pop(0)
    for line in lines:
        m=_METADATA.fullmatch(line)
        if m:
            key='CCLI' if m[1].casefold().startswith('ccli') else _META_KEYS[m[1].casefold()]
            meta[key]=m[2];continue
        m=re.fullmatch(r'CCLI\s+(?:Song\s*#\s*|(?:Nr\.?|Nummer)\s*:?\s*)?(\d+)',line,re.I)
        if m:meta['CCLI']=m[1];continue
        if line.startswith('©'):
            meta['Copyright']=line;continue
        if re.fullmatch(r'(?:Seite|Page)\s+\d+(?:\s*(?:/|von|of)\s*\d+)?',line,re.I) or re.match(r'^CCLI\s+(?:Lizenz|License)\b',line,re.I):continue
        heading=pdf_heading(line)
        if heading:
            label,body=heading
            # A bare number/heading immediately repeated is a formatting
            # duplicate, not a second empty definition.
            if sections and sections[-1]['label']==label and not sections[-1]['text']:
                sections[-1]['text']=body
            else:sections.append({'label':label,'text':body})
            continue
        if not sections:sections.append({'label':'Vers 1','text':''})
        part=sections[-1];part['text']+=('\n' if part['text'] else '')+line
    sections=[part for part in sections if part['text'].strip()]
    if not sections:raise ValueError('Kein Liedtext erkannt.')
    order=[part['label'] for part in sections]
    if meta.get('VerseOrder'):
        raw=re.split(r'\s*[,;–—]\s*|\s+-\s+',meta['VerseOrder'])
        candidates=[]
        for entry in raw:
            heading=pdf_heading(entry.strip())
            candidates.append(heading[0] if heading and not heading[1] else entry.strip())
        names={section_key(p['label']):p['label'] for p in sections}
        if candidates and all(section_key(x) in names for x in candidates):order=[names[section_key(x)] for x in candidates]
        else:
            warnings.append('Gedruckte Abspielreihenfolge nicht eindeutig erkannt. Bitte im Editor prüfen.')
            meta.pop('VerseOrder',None)
    result=normalize_song_sections({'metadata':meta,'sections':sections,'order':order})
    result['warnings']=[*result.get('warnings',[]),*warnings,'PDF-Liedtext erkannt – bitte Abschnitte, Text und Reihenfolge vor dem Speichern kontrollieren.']
    return result

def read_pdf_song(path):
    from score_lyrics import read_score
    path=Path(path)
    parsed=read_score(path)
    if parsed is None:return parse_pdf_text(pdf_text(path),path.stem)
    if not parsed.get('metadata',{}).get('Title'):parsed.setdefault('metadata',{})['Title']=path.stem
    return parsed

def save_local_sng(path,item):
    """Validate the SNG roundtrip before atomically replacing a chosen file."""
    from churchtools_writeback import sng_bytes
    data=sng_bytes(item)
    path=Path(path)
    if path.suffix.lower()!='.sng':raise ValueError('Bitte eine Datei mit der Endung .sng wählen.')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.worship-',suffix='.tmp',delete=False) as handle:
            temp=Path(handle.name)
            handle.write(data)
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()
    return path

def read_lyrics(path):
    path=Path(path)
    ext=path.suffix.lower()
    if ext in ('.txt','.md'):
        text=decode(path.read_bytes())
    elif ext=='.pdf':
        text=pdf_text(path)
    elif ext=='.docx':
        with zipfile.ZipFile(path) as z:
            info=z.getinfo('word/document.xml')
            if info.file_size>10*1024*1024:raise ValueError('Dokument zu groß')
            root=ET.fromstring(z.read(info))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        text='\n'.join(''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in root.findall('.//w:p',ns))
    else:raise ValueError('Nicht unterstütztes Textformat')
    text=text.strip()
    if not text:raise ValueError('Kein Text gefunden. Gescannte PDFs benötigen Texterkennung (OCR).')
    return path.stem+'\n'+text
