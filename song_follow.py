"""Conservative, local lyric position tracking for the operator's slide browser.

Uses only lyrics already loaded by the operator and timestamped microphone
transcripts. Never creates lyrics or changes the live output itself.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import math
import re
import unicodedata


def words(text):
    return re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',str(text)).casefold())


@dataclass(frozen=True)
class TimedWord:
    text:str
    start:float
    end:float


@dataclass(frozen=True)
class SongObservation:
    text:str
    audio_end:float
    timing:tuple=()

    def tokens(self):
        if self.timing:
            pairs=[(token,t.end) for t in self.timing for token in words(t.text)]
            if pairs:return [t for t,_ in pairs],[end for _,end in pairs]
        return words(self.text),[]


class SongTranscriptDetector:
    song_mode=True
    def detect(self,text):return []


@dataclass(frozen=True)
class Match:
    end:int                     # exclusive word position in the slide
    score:float
    support:int
    heard_count:int
    ambiguous:bool=False


def match_tail(heard,target,previous=0,threshold=.85):
    """Align a recent sung phrase to a slide, allowing a few word errors.

    Exact suffix matches are cheap; the fallback aligns different lengths.
    Repeated equal phrases without a clear local position are ambiguous.
    """
    if len(heard)<2 or len(target)<2:return None
    heard=list(heard[-12:]);target=list(target)
    minimum=min(3,len(target))
    if len(heard)<minimum:return None
    hits=[]
    for n in range(min(len(heard),len(target)),minimum-1,-1):
        tail=heard[-n:]
        hits=[Match(j+n,1.,n,n) for j in range(len(target)-n+1) if target[j:j+n]==tail]
        if hits:break
    if not hits:
        for n in range(min(12,len(heard)),minimum-1,-1):
            tail=heard[-n:]
            for length in range(max(minimum,n-1),min(len(target),n+1)+1):
                for j in range(len(target)-length+1):
                    segment=target[j:j+length]
                    if tail[-1]!=segment[-1]:continue  # locate the latest heard word
                    matcher=SequenceMatcher(None,tail,segment,autojunk=False)
                    score=matcher.ratio()
                    if score<threshold:continue
                    support=sum(block.size for block in matcher.get_matching_blocks())
                    if support>=minimum:hits.append(Match(j+length,score,support,n))
            if hits:break
    if not hits:return None
    quality=lambda m:(round(m.score,3),m.support)
    best=max(quality(m) for m in hits)
    contenders={m.end:m for m in hits if quality(m)==best}
    if len(contenders)==1:return next(iter(contenders.values()))
    # The tracked position resolves a repeated phrase only if there is a
    # unique nearest non-regressing occurrence. Initially do not guess.
    if previous:
        forward=sorted((end-previous,end) for end in contenders if end>=previous)
        if forward and forward[0][0]<=max(3,contenders[forward[0][1]].support):
            return contenders[forward[0][1]]
    return Match(next(iter(contenders)),best[0],best[1],next(iter(contenders.values())).heard_count,True)


def line_word_ranges(body,lines):
    """Map wrapped display lines to source-word ranges, even for long splits."""
    offsets=[];cursor=0
    for token in words(body):
        offsets.append((cursor,cursor+len(token)));cursor+=len(token)
    result=[];cursor=0;index=0
    for line in lines:
        length=sum(map(len,words(line)));end=cursor+length
        while index<len(offsets) and offsets[index][1]<=cursor:index+=1
        stop=index
        while stop<len(offsets) and offsets[stop][0]<end:stop+=1
        result.append((index,stop) if length else (index,index))
        cursor=end
    return result


@dataclass(frozen=True)
class FollowResult:
    position:int=0
    total:int=0
    score:float=0.
    next_index:int|None=None
    suggested:int|None=None
    automatic:bool=False
    message:str='Warte auf eindeutigen Gesang …'


class SongFollower:
    def __init__(self):self.reset((),0,0.)

    def reset(self,slides,index,now):
        self.slides=tuple(words(body) for _,body in slides);self.index=index;self.started=now
        self.position=0;self.score=0.;self.last_audio_end=-math.inf;self.last_word_end=-math.inf
        self.next_evidence=None;self.progress_observations=0;self.last_result=FollowResult()

    def observe(self,observation,now,threshold=.85):
        if not 0<=self.index<len(self.slides):return FollowResult()
        total=len(self.slides[self.index]);following=self.index+1 if self.index+1<len(self.slides) else None
        def result(message,suggested=None,automatic=False):
            r=FollowResult(self.position,total,self.score,following,suggested,automatic,message);self.last_result=r;return r
        if observation.audio_end<=self.last_audio_end:return result('Warte auf neue Audioauswertung …')
        self.last_audio_end=observation.audio_end
        heard,times=observation.tokens()
        if observation.audio_end<=self.started:return result('Warte auf Audio nach dem Folienwechsel …')
        if times:
            # Overlapping decoder windows can contain words sung before a
            # manual/automatic slide change. Never apply them to the new slide.
            keep=next((i for i,t in enumerate(times) if t>self.started+.15),len(times))
            heard,times=heard[keep:],times[keep:]
        last_time=times[-1] if times else None
        fresh=last_time is not None and last_time>self.started+.15 and last_time>self.last_word_end+.08 and 0<=now-last_time<=3.0
        if last_time is not None and last_time>self.last_word_end:self.last_word_end=last_time
        if not heard:return result('Warte auf Gesang …')
        current=match_tail(heard,self.slides[self.index],self.position,threshold)
        next_match=match_tail(heard,self.slides[following],0,threshold) if following is not None else None
        reliable=lambda m,minimum=3:m is not None and not m.ambiguous and m.score>=threshold and m.support>=minimum
        current_ok=reliable(current,min(3,total)) and total>=2
        # Favor the current slide when the same phrase occurs in both. Longer
        # supporting phrases beat short coincidences; a close result cannot jump.
        next_clear=reliable(next_match) and (not current_ok or next_match.score>current.score+.10 or
                   (next_match.score>=current.score and next_match.support>=current.support+2))
        if current_ok and not next_clear:
            before=self.position
            if fresh and current.end<before and current.end<=max(3,total//2) and current.score>=.92 and current.support>=3:
                self.position=current.end;self.score=current.score;self.progress_observations=1;self.next_evidence=None
                return result('Wiederholung erkannt · Textposition zurückgesetzt')
            if current.end>=before:
                self.position=current.end;self.score=current.score
                if fresh and self.position>before:self.progress_observations+=1
            self.next_evidence=None
            if following is None:return result('Letzte Folie · bleibt live')
            if not fresh:return result('Textposition erkannt · warte auf frischen Gesang')
            if current.end<before:return result('Wiederholung erkannt · bleibt auf der Folie')
            # Estimate at most the final word from measured recent word timing.
            # No silent timer, no extrapolation across an unrecognized phrase.
            remaining=total-self.position
            pace=None
            count=min(current.heard_count,len(times),6)
            if count>=3:
                elapsed=times[-1]-times[-count]
                if elapsed>0:pace=max(.18,min(1.6,elapsed/(count-1)))
            near_end=(remaining==0 or (remaining==1 and pace is not None and self.progress_observations>=2 and pace-(now-last_time)<=.25))
            if near_end and current.support>=3 and (self.progress_observations>=2 or current.support>=5):
                return result('Folienende erkannt · nächste Folie bereit',following,True)
            return result(f'Gesang erkannt · {self.position}/{total} Wörter')
        if next_clear and fresh:
            previous=self.next_evidence
            self.next_evidence=(next_match.end,last_time)
            confirmed=previous is not None and next_match.end>previous[0] and last_time>previous[1]+.08
            if confirmed or (self.position>=max(1,total-2) and self.progress_observations and next_match.support>=4):
                return result('Nächster Abschnitt eindeutig erkannt',following,True)
            return result('Nächsten Abschnitt gehört · warte auf Bestätigung',following,False)
        self.next_evidence=None
        # Non-sequential passages may be suggested, but never auto-jumped:
        # repeated refrains or an unexpected order need operator confirmation.
        if fresh and not current_ok:
            other=[]
            for i,target in enumerate(self.slides):
                if i in (self.index,following):continue
                match=match_tail(heard,target,0,threshold)
                if reliable(match) and match.support>=4:other.append((i,match))
            if len(other)==1:return result('Abweichender Abschnitt erkannt · bitte bestätigen',other[0][0],False)
        return result('Keine eindeutige Textposition · bleibt auf aktueller Folie')
