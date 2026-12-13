"""Extract editable song text from local files, without executing document content."""
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
from importer import decode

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
