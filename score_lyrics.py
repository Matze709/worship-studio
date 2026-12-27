"""Local extraction of grouped, numbered verses from text-based music PDFs.

The printed staff systems contain one lyric row per verse. Use text positions
and graphical syllable hyphens, not the PDF's drawing order. Unsupported
layouts are not guessed or sent to external services.
"""
import re
import statistics

GROUP=re.compile(r'(?:VERS(?:E)?|STROPHEN?)\s+(\d+(?:\s*,\s*\d+)+)',re.I)
CUE=re.compile(r'^\(?(\d+)\.$')

def page_lines(page):
    tp=page.get_textpage();tokens=[];chars=[]
    def flush():
        if chars:
            tokens.append((''.join(c[0] for c in chars),min(c[1] for c in chars),max(c[2] for c in chars),statistics.median(c[3] for c in chars)))
            chars.clear()
    try:
        if tp.count_chars()>100000:raise ValueError('PDF-Seite enthält zu viel Text.')
        for i in range(tp.count_chars()):
            ch=tp.get_text_range(i,1)
            if not ch or ch.isspace():flush();continue
            x,b,r,t=tp.get_charbox(i)
            if r<=x or t<=b:continue
            _,lo,_,hi=tp.get_charbox(i,loose=True)
            y=(lo+hi)/2
            if chars and (abs(y-chars[-1][3])>2 or x<chars[-1][1]-.5 or x-chars[-1][2]>4):flush()
            chars.append((ch,x,r,y))
        flush()
    finally:tp.close()
    rows=[]
    for token in sorted(tokens,key=lambda t:-t[3]):
        if not rows or abs(token[3]-rows[-1][0])>2:rows.append((token[3],[]))
        rows[-1][1].append(token)
    marks=[]
    for obj in page.get_objects():
        if obj.type!=2:continue
        x,b,r,t=obj.get_pos() if hasattr(obj,'get_pos') else obj.get_bounds()
        if 1<r-x<5 and 0<t-b<1.2:marks.append((x,b,r,t))
    return [(y,sorted(row,key=lambda t:t[1])) for y,row in rows],marks

def line_text(row,marks):
    out='';prev=None
    for word,x,r,y in row:
        join=prev is not None and any(prev[2]-.5<=a and c<=x+.5 and abs((b+d)/2-y)<5 for a,b,c,d in marks)
        out+=('' if not out or join else ' ')+word
        prev=(word,x,r,y)
    return out

# Some SongSelect scores have no "VERS 1, 2, 3" heading. Instead the
# first staff system labels its lyric rows 1., 2., 3. on the left.
NUMBERED=re.compile(r'^\(?(\d{1,2})[.)]\)?(?:\s+|$)')
CHORD=re.compile(r'[A-GH](?:#|b|♯|♭|is|es)?(?:m|maj|min|dim|aug|sus|add)?\d*(?:[+#b-]\d+)?(?:/[A-GH](?:#|b|♯|♭)?)?')
FOOTER=re.compile(r'^(?:CCLI\b|©|Copyright\b|For use solely\b|Alle Rechte\b|All rights\b|www\.|https?://|Seite\s+\d+|Page\s+\d+)',re.I)

def numbered_row(words):
    if not words:return None,words
    first=words[0]
    # PDF generators may store "1." separately or together with the word.
    m=NUMBERED.match(first[0])
    if not m:return None,words
    n=int(m[1])
    if not 1<=n<=30:return None,words
    rest=first[0][m.end():]
    content=([(rest,*first[1:])]+words[1:]) if rest else words[1:]
    if content and content[0][0].endswith(')') and first[0].startswith('('):
        content=[(content[0][0][:-1],*content[0][1:])]+content[1:]
    return n,content

def chord_row(words):
    return bool(words) and all(CHORD.fullmatch(w[0]) for w in words)

def score_metadata(pages):
    metadata={}
    for page_index,(rows,_) in enumerate(pages):
        for i,(_,words) in enumerate(rows):
            text=line_text(words,[])
            if page_index==0 and i==0:metadata.setdefault('Title',text)
            m=re.fullmatch(r'CCLI\s+(?:Song|Lied)(?:nummer|\s*[- ]?\s*Nr\.?)?\s*#?\s*:?\s*(\d+)',text,re.I)
            if m:metadata['CCLI']=m[1];continue
            if text.startswith('©'):metadata['Copyright']=text;continue
            if text.startswith('Text:') and 'Musik:' in text and i+1<len(rows):
                names=rows[i+1][1]
                gaps=[names[j+1][1]-names[j][2] for j in range(len(names)-1)]
                if gaps and max(gaps)>40:
                    split=gaps.index(max(gaps))+1
                    metadata['Author']=line_text(names[:split],[])
                    metadata['Composer']=line_text(names[split:],[])
            else:
                m=re.fullmatch(r'(Text|Autor|Words|Musik|Music|Komponist|Verlag|Publisher):\s*(.+)',text,re.I)
                if m:
                    key={'text':'Author','autor':'Author','words':'Author','musik':'Composer','music':'Composer','komponist':'Composer','verlag':'Publisher','publisher':'Publisher'}[m[1].casefold()]
                    metadata[key]=m[2]
    return metadata

def lyric_row(words):
    # Short final phrases are valid; pure chord/number/glyph rows are not.
    return bool(words) and not chord_row(words) and any(ch.isalpha() for w in words for ch in w[0])

def extract_numbered_score(pages):
    """Recognize unlabelled staff systems from aligned, numbered lyric rows.
    Only activate with notation evidence; never reinterpret ordinary prose
    as sheet music solely because it contains a numbered list.
    """
    starts=[];evidence=False
    for pi,(rows,marks) in enumerate(pages):
        evidence=evidence or bool(marks) or any(chord_row(words) and len(words)>=2 for _,words in rows)
        i=0
        while i<len(rows):
            y,words=rows[i];n,body=numbered_row(words)
            if n is None or not lyric_row(body):i+=1;continue
            group=[(n,y,body)];j=i+1
            while j<len(rows):
                yy,ww=rows[j];nn,bb=numbered_row(ww)
                if nn!=group[-1][0]+1 or not lyric_row(bb) or not 4<=group[-1][1]-yy<=32:break
                if abs(ww[0][1]-words[0][1])>25:break
                group.append((nn,yy,bb));j+=1
            if len(group)>=2:
                starts.append((pi,i,j,group))
                i=j
            else:i+=1
    if not starts or not evidence:return None
    start_map={(pi,i):(j,group) for pi,i,j,group in starts}
    metadata=score_metadata(pages);lyrics={};active=[];spacing=None;pending=[];systems=0
    def add(n,words,marks):
        text=line_text(words,marks).strip()
        if not text:raise ValueError('Notenblatt: leere Verszeile erkannt.')
        last=words[-1]
        trailing=any(0<a-last[2]<12 and abs((b+d)/2-last[3])<3 for a,b,c,d in marks)
        if n in lyrics:
            old,join=lyrics[n];lyrics[n]=(old+('' if join else '\n')+text,trailing)
        else:lyrics[n]=(text,trailing)
    def finish_system(marks):
        nonlocal pending,systems
        if not pending:return
        if len(pending)!=len(active):
            raise ValueError('Notenblatt: Verszeilen nicht eindeutig zuordenbar. Bitte eine Liedtextdatei verwenden oder das Notenblatt prüfen.')
        for n,(_,words) in zip(active,pending):add(n,words,marks)
        pending=[];systems+=1
    for pi,(rows,marks) in enumerate(pages):
        i=0
        while i<len(rows):
            y,words=rows[i];text=line_text(words,[])
            explicit=start_map.get((pi,i))
            if explicit:
                finish_system(marks)
                j,group=explicit
                numbers=[n for n,_,_ in group]
                if set(numbers)&set(lyrics) and numbers!=active:
                    raise ValueError('Notenblatt: wechselnde Versnummern nicht eindeutig.')
                active=numbers
                spacing=statistics.median(group[k][1]-group[k+1][1] for k in range(len(group)-1))
                for n,_,body in group:add(n,body,marks)
                systems+=1;i=j;continue
            i+=1
            if not active:continue
            if FOOTER.match(text) or re.match(r'^(?:Text|Autor|Words|Musik|Music|Komponist|Verlag|Publisher):',text,re.I) or re.fullmatch(r'.+\s[-–]\s\d+',text) or text==metadata.get('Title'):
                finish_system(marks);continue
            if not lyric_row(words):continue
            # A continuation is a block of the same number of vertically
            # aligned rows as the first numbered system.
            if pending:
                gap=pending[-1][0]-y
                if not max(4,spacing*.60)<=gap<=min(35,spacing*1.50):
                    finish_system(marks)
            n,body=numbered_row(words)
            if n is not None:
                expected=active[len(pending)]
                if n!=expected:raise ValueError('Notenblatt: unerwartete Versnummer.')
                words=body
            if not lyric_row(words):continue
            pending.append((y,words))
            if len(pending)==len(active):finish_system(marks)
        finish_system(marks)
    if systems<1 or not lyrics:return None
    sections=[{'label':f'Vers {n}','text':lyrics[n][0]} for n in sorted(lyrics)]
    return {'metadata':metadata,'sections':sections,'order':[part['label'] for part in sections],
            'warnings':['Notenblatt mit nummerierten Verszeilen automatisch erkannt – bitte Silben, Worttrennungen und Wiederholungen prüfen.']}

def extract_score(doc):
    if len(doc)>100:raise ValueError('PDF enthält zu viele Seiten.')
    pages=[]
    for page in doc:
        try:pages.append(page_lines(page))
        finally:page.close()
    if any(GROUP.fullmatch(line_text(words,[])) for rows,_ in pages for _,words in rows):
        return extract_grouped_score(pages)
    return extract_numbered_score(pages)

def extract_grouped_score(pages):
    groups=[];metadata={};active=None;lyrics={};pickup={};alt=None;row_count=0;last_y=None;ending=[]
    def append_line(n,words,marks):
        if not words:return
        if CUE.fullmatch(words[0][0]):
            words=words[1:]
            if words and words[0][0].endswith(')'):
                words=[(words[0][0][:-1],*words[0][1:])]+words[1:]
        for i,word in enumerate(words):
            m=CUE.fullmatch(word[0])
            if m and i>0:
                if i+1<len(words):pickup[int(m[1])]=words[i+1][0].rstrip(')')
                words=words[:i];break
        if not words:return
        text=line_text(words,marks)
        last=words[-1]
        trailing=any(0<a-last[2]<12 and abs((b+d)/2-last[3])<3 for a,b,c,d in marks)
        if n not in lyrics:lyrics[n]=[text,trailing]
        else:
            old,join=lyrics[n];lyrics[n]=[old+('' if join else '\n')+text,trailing]
    for rows,marks in pages:
        for row_index,(y,words) in enumerate(rows):
            text=line_text(words,[])
            m=re.fullmatch(r'CCLI Song\s*#\s*(\d+)',text,re.I)
            if m:metadata['CCLI']=m[1];continue
            if text.startswith('©'):
                metadata['Copyright']=text;continue
            if FOOTER.match(text):continue
            if not active and not groups:
                if row_index==0:metadata.setdefault('Title',text)
                if text.startswith('Text:') and 'Musik:' in text and row_index+1<len(rows):
                    names=rows[row_index+1][1]
                    # Two separate bylines, on opposite sides of the page.
                    gaps=[names[i+1][1]-names[i][2] for i in range(len(names)-1)]
                    if gaps and max(gaps)>40:
                        split=gaps.index(max(gaps))+1
                        metadata['Author']=line_text(names[:split],[])
                        metadata['Composer']=line_text(names[split:],[])
            m=GROUP.fullmatch(text)
            if m:
                if active and row_count%len(active):raise ValueError('Notenblatt: Verszeilen nicht eindeutig. Bitte Text prüfen.')
                active=[int(s.strip()) for s in m[1].split(',')]
                if len(active)>8 or len(set(groups+active))!=len(groups+active):
                    raise ValueError('Notenblatt: Versnummern nicht eindeutig.')
                groups.extend(active);row_count=0;alt=None;last_y=None
                continue
            if not active:continue
            if text==metadata.get('Title') or re.match(r'^(?:Text|Autor|Words|Musik|Music|Komponist|Verlag|Publisher):',text,re.I):continue
            m=re.fullmatch(r'(\d+(?:,\d+)+) (\d+)',text)
            if m and m[1].split(',')==[str(i) for i in range(1,len(active))] and int(m[2])==len(active):
                alt=words[-1][1]-3;ending=[];continue
            if not lyric_row(words) or re.fullmatch(r'.+ - \d+',text):continue
            if row_count%len(active) and (last_y is None or not 5<last_y-y<25):
                raise ValueError('Notenblatt: Verszeilen nicht eindeutig. Bitte Text prüfen.')
            n=active[row_count%len(active)];idx=row_count%len(active);row_count+=1;last_y=y
            if alt is not None:
                left=[w for w in words if w[1]<alt];right=[w for w in words if w[1]>=alt]
                if idx==0:
                    ending=[]
                    for i,w in enumerate(right):
                        m=CUE.fullmatch(w[0])
                        if m:
                            if i+1<len(right):pickup[int(m[1])]=right[i+1][0].rstrip(')')
                            break
                        ending.append(w)
                for i,w in enumerate(left):
                    m=CUE.fullmatch(w[0])
                    if m and i+1<len(left):pickup[int(m[1])]=left[i+1][0].rstrip(')');left=left[:i];break
                if idx==len(active)-1:
                    words=left+(right if right and not CUE.fullmatch(right[0][0]) else ending)
                    if right and CUE.fullmatch(right[0][0]) and len(right)>1:pickup[int(CUE.fullmatch(right[0][0])[1])]=right[1][0].rstrip(')')
                    alt=None
                else:
                    if right and CUE.fullmatch(right[0][0]) and len(right)>1:pickup[int(CUE.fullmatch(right[0][0])[1])]=right[1][0].rstrip(')')
                    words=left
            append_line(n,words,marks)
    if not groups:return None
    if row_count%len(active) or set(groups)!=set(lyrics):raise ValueError('Notenblatt: Verse nicht vollständig erkannt.')
    result=[]
    for n in groups:
        text=lyrics[n][0]
        if n in pickup and not text.startswith(pickup[n]+' '):text=pickup[n]+' '+text
        result.append({'label':f'Vers {n}','text':text})
    return {'metadata':metadata,'sections':result,'order':[part['label'] for part in result],
            'warnings':['Notenblatt automatisch erkannt – bitte Silben, Worttrennungen und Wiederholungen prüfen.']}

def read_score(path):
    import pypdfium2 as pdfium
    doc=pdfium.PdfDocument(str(path))
    try:return extract_score(doc)
    finally:doc.close()
