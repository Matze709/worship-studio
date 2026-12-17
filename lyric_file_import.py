"""Extract editable song text from local files, without executing document content."""
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
from importer import decode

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

def read_lyrics(path):
    path=Path(path)
    ext=path.suffix.lower()
    if ext in ('.txt','.md'):
        text=decode(path.read_bytes())
    elif ext=='.pdf':
        import pypdfium2 as pdfium
        doc=pdfium.PdfDocument(str(path))
        parts=[]
        try:
            for page in doc:
                try:
                    tp=page.get_textpage()
                    try:parts.append(tp.get_text_range())
                    finally:tp.close()
                finally:page.close()
        finally:doc.close()
        text='\n\n'.join(parts)
        if fragmented_score_text(text):
            raise ValueError('Notenblatt erkannt, aber die Verse konnten nicht sicher zugeordnet werden. Bitte eine Liedtext-PDF oder SNG-Datei verwenden.')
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
