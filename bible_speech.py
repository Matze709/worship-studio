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
_VERSE=r'(?:(?:die\s+|und\s+)?verse?n?|v\.)'
_RANGE=r'\s*(?:bis(?:\s+einschliesslich)?|-)\s*(?:verse?\s+)?'
_ORDINALS={1:('erste','ersten','erster','erstes'),2:('zweite','zweiten','zweiter','zweites'),3:('dritte','dritten','dritter','drittes'),4:('vierte','vierten','vierter','viertes'),5:('fünfte','fünften','fünfter','fünftes')}
_SINGLE_CHAPTER={'Obadja','Philemon','2. Johannes','3. Johannes','Judas'}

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
    def __init__(self,books):
        aliases={}
        def add(alias,book):aliases[normalize(alias)]=book
        for book in books:
            add(book,book)
            numbered=re.fullmatch(r'(\d)\. (.+)',book)
            if numbered:
                n=int(numbered[1]);name=numbered[2]
                for alias in (f'{n} {name}',f'{n}.{name}',f'{n}. {name}'):
                    add(alias,book)
                for prefix in _ORDINALS.get(n,()):
                    for alias in (f'{prefix} {name}',f'{prefix} {name}brief',f'{prefix} brief an die {name}',
                                  f'{prefix} brief des {name}'):
                        add(alias,book)
            elif book in ('Matthäus','Markus','Lukas','Johannes'):
                for alias in (book+'evangelium',book+' evangelium','evangelium nach '+book):add(alias,book)
            elif book in ('Römer','Galater','Epheser','Philipper','Kolosser','Titus','Philemon','Hebräer','Jakobus','Judas'):
                add(book+'brief',book)
                add('brief an die '+book,book)
        for alias,canonical in {
            'genesis':'1. Mose','exodus':'2. Mose','levitikus':'3. Mose','numeri':'4. Mose','deuteronomium':'5. Mose',
            'psalmen':'Psalm','psalms':'Psalm','ps':'Psalm','sprichwörter':'Sprüche','hoheslied':'Hohelied',
            'apokalypse':'Offenbarung','offenbarung johannes':'Offenbarung','joh':'Johannes','röm':'Römer',
            'mt':'Matthäus','mk':'Markus','lk':'Lukas','ruth':'Rut','haggai':'Haggai',
            'offenbarung des johannes':'Offenbarung','jesaia':'Jesaja','ezekiel':'Hesekiel'
        }.items():
            if canonical in books:add(alias,canonical)
        self.aliases=aliases
        # Longest alias first prevents "Johannes" matching a numbered letter.
        alias_pattern='|'.join(re.escape(a) for a in sorted(aliases,key=len,reverse=True))
        book=r'(?<!\w)(?P<book>'+alias_pattern+r')(?!\w)'
        self.pattern=re.compile(
            book+_SEP+r'(?:(?:im\s+)?kapitel\s+)?(?P<chapter>'+_NUM+r')'
            r'(?:(?:'+_SEP+_VERSE+r'\s+|\s*[:,]\s*|\s+)(?P<first>'+_NUM+r')'
            r'(?:'+_RANGE+r'(?P<last>'+_NUM+r'))?)?')
        self.single=re.compile(book+_SEP+_VERSE+r'\s+(?P<first>'+_NUM+r')(?:'+_RANGE+r'(?P<last>'+_NUM+r'))?')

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

    def detect(self,text):
        value=normalize(text)
        # Whisper can separate a spoken ordinal and the book by punctuation.
        value=re.sub(r'(?<=\d)\.\s*(?=[a-zäöü])','. ',value)
        value=re.sub(r'(?<=[a-zäöü])-(?=[a-zäöü])',' ',value)
        value=re.sub(r'\s+',' ',value)
        matches=[]
        for match in self.pattern.finditer(value):
            book=self.aliases[match['book']]
            chapter=number(match['chapter']);first=number(match['first']) if match['first'] else None
            last=number(match['last']) if match['last'] else None
            if chapter<1 or chapter>150 or (first is not None and not 1<=first<=200) or (last is not None and not first<=last<=200):continue
            if self._incomplete(value[match.end():],first,last):continue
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


def confirmed_reference(reference,version):
    """Keep the selected translation explicit in an ordinary plan entry."""
    reference=str(reference).strip();version=str(version).strip()
    if not reference or not version or any(c in reference+version for c in '();'):
        raise ValueError('Bitte eine Bibelstelle und eine gültige Übersetzung wählen.')
    return f'{reference} ({version})'
