"""German Bible-reference extraction from local speech transcripts.

No Bible text, audio, or user information leaves this module. The app
validates the resulting references against the installed translation.
"""
import re
import unicodedata
from dataclasses import dataclass


def normalize(text):
    return unicodedata.normalize('NFKC',str(text)).casefold().replace('−','-').replace('—','-').replace('–','-')


_ONES=('null','eins','zwei','drei','vier','fünf','sechs','sieben','acht','neun','zehn','elf','zwölf','dreizehn','vierzehn','fünfzehn','sechzehn','siebzehn','achtzehn','neunzehn')
_TENS={20:'zwanzig',30:'dreißig',40:'vierzig',50:'fünfzig',60:'sechzig',70:'siebzig',80:'achtzig',90:'neunzig'}

def number_word(n):
    if n<20:return _ONES[n]
    if n<100:
        rest=n%10
        return (('ein' if rest==1 else _ONES[rest])+'und' if rest else '')+_TENS[n-rest]
    return 'einhundert'+(number_word(n-100) if n>100 else '')

NUMBERS={normalize(number_word(n)):n for n in range(1,200)}
NUMBERS.update({'ein':1,'eine':1,'einen':1,'einem':1,'zwo':2})
for n in range(100,200):
    NUMBERS[normalize(number_word(n).removeprefix('ein'))]=n
for key,n in tuple(NUMBERS.items()):
    NUMBERS[key.replace('ä','ae').replace('ö','oe').replace('ü','ue')]=n

def number(value):
    value=normalize(value)
    if value.isascii() and value.isdigit():return int(value)
    return NUMBERS.get(value,0)

_NUM=r'(?:[0-9]{1,3}(?![0-9])|'+'|'.join(sorted(NUMBERS,key=len,reverse=True))+r')(?!\w)'
_SEP=r'\s*[,.:]?\s*'
_VERSE=r'(?:(?:(?:und|die|der|den|dem|im|in|ab|von|aus)\s+)*(?:verse?n?|ferse?n?|v\.)(?:\s+(?:nummer|nr\.?))?)'
_CHAPTER=r'(?:(?:im|in|aus)\s+(?:dem\s+)?)?(?:kapitel|kapittel|kap\.)(?:\s+(?:nummer|nr\.?))?\s*[:.]?\s*'
_RANGE=r'\s*(?:bis(?:\s+einschliesslich)?|-)\s*(?:'+_VERSE+r'\s+)?'
_ORDINALS={1:('erste','ersten','erster','erstes'),2:('zweite','zweiten','zweiter','zweites'),3:('dritte','dritten','dritter','drittes'),4:('vierte','vierten','vierter','viertes'),5:('fünfte','fünften','fünfter','fünftes')}
_SINGLE_CHAPTER={'Obadja','Philemon','2. Johannes','3. Johannes','Judas'}
_PREFIXES={str(n):n for n in range(1,6)}
_PREFIXES.update({normalize(_ONES[n]):n for n in range(1,6)})
_PREFIXES.update({word:n for n,words in _ORDINALS.items() for word in words})

def book_key(value):
    return normalize(value).replace('ae','a').replace('oe','o').replace('ue','u').translate(str.maketrans('äöü','aou'))

def edit_distance(a,b):
    # Damerau-Levenshtein, including a neighboring swapped pair.
    prevprev=None;prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            distance=min(curr[-1]+1,prev[j]+1,prev[j-1]+(x!=y))
            if i>1 and j>1 and x==b[j-2] and a[i-2]==y:distance=min(distance,prevprev[j-2]+1)
            curr.append(distance)
        prevprev,prev=prev,curr
    return prev[-1]

@dataclass(frozen=True)
class BibleReference:
    book:str
    chapter:int
    first:int|None=None
    last:int|None=None

    def __str__(self):
        ref=f'{self.book} {self.chapter}'
        if self.first is not None:
            ref+=f',{self.first}'
            if self.last is not None and self.last!=self.first:ref+=f'-{self.last}'
        return ref


class ReferenceDetector:
    low_latency=True

    def __init__(self,books):
        aliases={};self.fuzzy_books={}
        def add(alias,book):aliases[normalize(alias)]=book
        books=tuple(books)
        for book in books:
            add(book,book)
            numbered=re.fullmatch(r'(\d)\. (.+)',book)
            if numbered:
                n=int(numbered[1]);name=numbered[2]
                self.fuzzy_books.setdefault(n,[]).append((book_key(name),book))
                for alias in (f'{n} {name}',f'{n}.{name}',f'{n}. {name}',f'{_ONES[n]} {name}',f'{n}. {name}brief',f'{n} {name}brief'):
                    add(alias,book)
                if name=='Mose':
                    for alias in (f'{n}. Buch Mose',f'{n} Buch Mose'):add(alias,book)
                short={'Korinther':'Kor','Thessalonicher':'Thess','Timotheus':'Tim','Petrus':'Petr','Johannes':'Joh','Samuel':'Sam','Könige':'Kön','Chronik':'Chr'}.get(name)
                if short:
                    for alias in (f'{n}. {short}',f'{n} {short}',f'{n}.{short}'):add(alias,book)
                for prefix in _ORDINALS.get(n,()):
                    for alias in (f'{prefix} {name}',f'{prefix} {name}brief',f'{prefix} brief an die {name}',
                                  f'{prefix} brief des {name}'):
                        add(alias,book)
                    if name=='Mose':add(f'{prefix} buch mose',book)
            else:self.fuzzy_books.setdefault(None,[]).append((book_key(book),book))
            if not numbered and book in ('Matthäus','Markus','Lukas','Johannes'):
                for alias in (book+'evangelium',book+' evangelium','evangelium nach '+book):add(alias,book)
            elif book in ('Römer','Galater','Epheser','Philipper','Kolosser','Titus','Philemon','Hebräer','Jakobus','Judas'):
                add(book+'brief',book)
                add('brief an die '+book,book)
        for alias,canonical in {
            'genesis':'1. Mose','exodus':'2. Mose','levitikus':'3. Mose','numeri':'4. Mose','deuteronomium':'5. Mose',
            'psalmen':'Psalm','psalms':'Psalm','ps':'Psalm','sprichwörter':'Sprüche','hoheslied':'Hohelied',
            'apokalypse':'Offenbarung','offenbarung johannes':'Offenbarung','joh':'Johannes','röm':'Römer',
            'mt':'Matthäus','mk':'Markus','lk':'Lukas','ruth':'Rut','haggai':'Haggai',
            'offenbarung des johannes':'Offenbarung','jesaia':'Jesaja','ezekiel':'Hesekiel',
            'matthaeus':'Matthäus','matteus':'Matthäus','matheus':'Matthäus','matteus evangelium':'Matthäus',
            'johannesevangelium':'Johannes','johannes evangelium':'Johannes','roemer':'Römer',
            'sprüche salomos':'Sprüche','sprueche':'Sprüche','psalm nummer':'Psalm','hebraeer':'Hebräer',
            'apostel geschichte':'Apostelgeschichte','hohes lied':'Hohelied',
            'johann es':'Johannes','johanness':'Johannes','johannis':'Johannes',
            'matth eus':'Matthäus','mathäus':'Matthäus','matteus':'Matthäus',
            'luca':'Lukas','lukass':'Lukas','jesa ja':'Jesaja','hese kiel':'Hesekiel',
            'epheser brief':'Epheser','philipper brief':'Philipper','offen barung':'Offenbarung',
            'heb räer':'Hebräer','hebräerbrief':'Hebräer','römer brief':'Römer'
        }.items():
            if canonical in books:add(alias,canonical)
        self.aliases=aliases
        # Longest alias first prevents "Johannes" matching a numbered letter.
        alias_pattern='|'.join(re.escape(a) for a in sorted(aliases,key=len,reverse=True))
        book=r'(?<!\w)(?P<book>'+alias_pattern+r')(?!\w)'
        suffix=_SEP+r'(?P<chapter_cue>'+_CHAPTER+r')?(?P<chapter>'+_NUM+r')'
        suffix+=r'(?:(?:'+_SEP+_VERSE+r'\s*[:.]?\s*|\s*[:,]\s*|(?<=\d)\.(?=\d)|\s+)(?P<first>'+_NUM+r')'
        suffix+=r'(?:'+_RANGE+r'(?P<last>'+_NUM+r'))?)?'
        self.pattern=re.compile(book+suffix)
        self.single=re.compile(book+_SEP+_VERSE+r'\s*[:.]?\s*(?P<first>'+_NUM+r')(?:'+_RANGE+r'(?P<last>'+_NUM+r'))?')
        prefixes='|'.join(sorted(_PREFIXES,key=len,reverse=True))
        fuzzy_book=r'(?<!\w)(?:(?P<prefix>'+prefixes+r')\.?\s+)?(?P<book>[^\W\d_]{5,})(?!\w)'
        self.fuzzy=re.compile(fuzzy_book+suffix)
        # A citation can end at a book, chapter, or an unfinished cue.
        partial_suffix=r'(?:'+_SEP+r'(?P<chapter_cue>'+_CHAPTER+r')?(?P<chapter>'+_NUM+r')?)?'
        partial_suffix+=r'(?:'+_SEP+r'(?P<verse_cue>'+_VERSE+r')\s*[:.]?\s*)?[ ,.:]*$'
        self.pending_exact=re.compile(book+partial_suffix)
        self.pending_fuzzy=re.compile(fuzzy_book+partial_suffix)

    def fuzzy_book(self,match):
        # Fuzzy names require a clear chapter/verse structure. Never guess
        # which numbered letter a bare, ambiguous book name refers to.
        if not (match['chapter_cue'] or match.groupdict().get('first') or match.groupdict().get('verse_cue')):return None
        word=book_key(match['book']).removesuffix('brief');prefix=_PREFIXES.get(match['prefix'])
        if match['book'] in self.aliases and prefix is None:return None
        limit=2 if len(word)>=8 else 1
        candidates=[]
        for alias,book in self.fuzzy_books.get(prefix,[]):
            if abs(len(word)-len(alias))>limit or len(alias)<5 or word[0]!=alias[0]:continue
            distance=edit_distance(word,alias)
            if distance<=limit:candidates.append((distance,book))
        if not candidates:return None
        best=min(score for score,_ in candidates)
        winners={book for score,book in candidates if score==best}
        return next(iter(winners)) if len(winners)==1 else None

    @staticmethod
    def _incomplete(tail,first,last):
        # Do not publish a partial verse/chapter while the overlapping audio
        # window still ends in "Vers" or "bis".
        explicit=tail.lstrip().startswith((',',':'))
        tail=tail.lstrip(' ,.:')
        if first is None and re.match(r'^'+_VERSE+r'(?:\s|$)',tail):return True
        if first is None and explicit and re.match(r'^\d+',tail):return True
        if first is not None and last is None and re.match(r'^(?:bis\b|-)',tail):return True
        return False

    @staticmethod
    def prepare(text):
        value=normalize(text)
        # Whisper can separate a spoken ordinal and the book by punctuation.
        value=re.sub(r'(?<=\d)\s*\.\s*(?=[a-zäöü])','. ',value)
        value=re.sub(r'(?<=[a-zäöü])-(?=[a-zäöü])',' ',value)
        value=re.sub(r'\s+',' ',value)
        value=re.sub(r'\b(ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)\s+und\s+(zwanzig|dreissig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig)\b',r'\1und\2',value)
        value=re.sub(r'\bein\s+hundert\b','einhundert',value)
        value=re.sub(r'\b(einhundert|hundert)\s+(?:und\s+)?([a-zäöü]+)\b',
                     lambda m:m[1]+m[2] if 0<NUMBERS.get(m[2],0)<100 else m.group(),value)
        ordinal_chapters={word:n for n,words in _ORDINALS.items() for word in words}
        for n in range(6,20):
            stem={7:'siebte',8:'achte'}.get(n,number_word(n)+'te')
            for ending in ('','n','r','s'):ordinal_chapters[normalize(stem+ending)]=n
        value=re.sub(r'\b(?:(?:im|in dem|in)\s+)?([a-zäöü]+)\s+kapitel\b',
                     lambda m:'kapitel '+str(ordinal_chapters[m[1]]) if m[1] in ordinal_chapters else m.group(),value)
        return value

    def extend_context(self,previous,current):
        """Join only recent citation fragments, without crossing into prose."""
        previous=self.prepare(previous)[-240:]
        current=self.prepare(current)
        if not current:return ''
        # A fresh explicit book reference takes precedence over stale context.
        if self.detect(current):return current
        joined=join_reference_context(previous,current)
        if joined!=current:return joined
        continuation=current.lstrip(' ,.:')
        chapter_cue=bool(re.match(r'^'+_CHAPTER,continuation))
        verse_cue=bool(re.match(r'^'+_VERSE+r'(?:\s|[:.]|$)',continuation))
        numeric=bool(re.match(r'^'+_NUM,continuation))
        standalone_number=bool(re.fullmatch(_NUM+r'[ ,.:!?]*',continuation))
        for pattern in (self.pending_exact,self.pending_fuzzy):
            m=pattern.search(previous)
            if not m:continue
            prefix=previous[m.start():m.end()].rstrip(' ,.:')
            if pattern is self.pending_fuzzy and not self.fuzzy_book(m):
                # A fuzzy bare book is only eligible if an explicit chapter
                # follows and the resulting full reference passes the parser.
                if not (chapter_cue and not m['chapter'] and self.detect(prefix+' '+continuation)):continue
            # A single repeated chapter number is normal in overlapping audio.
            repeated=re.match(r'^('+_NUM+r')'+_SEP,continuation)
            if m['chapter'] and repeated and number(repeated[1])==number(m['chapter']):
                rest=continuation[repeated.end():]
                if re.match(r'^'+_VERSE+r'(?:\s|[:.]|$)',rest):
                    return prefix+' '+rest
            if verse_cue and m['verse_cue']:
                # The next window may repeat the unfinished verse marker.
                return previous[m.start():m.start('verse_cue')].rstrip(' ,.:')+' '+continuation
            if (chapter_cue and not m['chapter'] and not m['verse_cue'] and not m['chapter_cue']
                or verse_cue and m['chapter'] and not m['verse_cue']
                or numeric and (m['verse_cue'] or (m['chapter_cue'] and not m['chapter']))
                or standalone_number and m['chapter'] and not m['verse_cue'] and number(continuation.rstrip(' ,.:!?'))!=number(m['chapter'])
                or numeric and not m['chapter'] and not m['chapter_cue'] and any(ref.first is not None for ref in self.detect(prefix+' '+continuation))):
                return prefix+' '+continuation
        if numeric and re.search(r'(?:\bbis(?:\s+einschliesslich)?|-)\s*$',previous):
            combined=previous+' '+continuation
            if self.detect(combined):return combined
        return current

    def detect(self,text):
        value=self.prepare(text)
        matches=[]
        candidates=[(m,self.aliases[m['book']]) for m in self.pattern.finditer(value)]
        # Prefer exact references; fuzzy matches cannot overlap them.
        exact_spans=[m.span() for m,_ in candidates]
        for m in self.fuzzy.finditer(value):
            if any(m.start()<end and m.end()>start for start,end in exact_spans):continue
            book=self.fuzzy_book(m)
            if book:candidates.append((m,book))
        for match,book in candidates:
            chapter=number(match['chapter']);first=number(match['first']) if match['first'] else None
            last=number(match['last']) if match['last'] else None
            if chapter<1 or chapter>150 or (first is not None and not 1<=first<=200) or (last is not None and not first<=last<=200):continue
            tail=value[match.end():]
            if self._incomplete(tail,first,last):continue
            # A person's name followed by a spoken count is not a chapter
            # reference (e.g. "Markus drei Kinder"). Explicit chapter/verse
            # syntax and standalone chapter numbers still work.
            if first is None and not match['chapter_cue'] and not match['chapter'].isdigit() and re.match(r'^\s+\w',tail) and not re.match(r'^\s+(?:steht|lesen|heisst|sagt|schreibt|beginnt)\b',tail):continue
            matches.append((match.start(),BibleReference(book,chapter,first,last)))
        for match in self.single.finditer(value):
            book=self.aliases[match['book']]
            if book not in _SINGLE_CHAPTER:continue
            first=number(match['first']);last=number(match['last']) if match['last'] else None
            if 1<=first<=200 and (last is None or first<=last<=200) and not self._incomplete(value[match.end():],first,last):
                matches.append((match.start(),BibleReference(book,1,first,last)))
        unique={}
        for _,ref in sorted(matches,key=lambda item:item[0]):unique.setdefault(str(ref),ref)
        return list(unique.values())


def join_reference_context(previous,current):
    """Recover a clipped book name across overlapping recognition windows.

    Only join when there is a shared citation-like token overlap; never
    concatenate unrelated utterances or invent words that were not heard.
    """
    before=list(re.finditer(r'\w+',normalize(previous)))
    after=list(re.finditer(r'\w+',normalize(current)))
    for count in range(min(16,len(before),len(after)),1,-1):
        shared=[m.group() for m in before[-count:]]
        if shared!=[m.group() for m in after[:count]]:continue
        if not any(t.isdigit() or t in NUMBERS or t in ('kapitel','vers','verse','bis') for t in shared):continue
        prefix=normalize(previous)[:before[-count].start()].strip()
        return (prefix[-240:]+' '+current).strip() if prefix else current
    return current


def confirmed_reference(reference,version):
    """Keep the selected translation explicit in an ordinary plan entry."""
    reference=str(reference).strip();version=str(version).strip()
    if not reference or not version or any(c in reference+version for c in '();'):
        raise ValueError('Bitte eine Bibelstelle und eine gültige Übersetzung wählen.')
    return f'{reference} ({version})'
