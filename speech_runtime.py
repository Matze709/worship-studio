"""Opt-in local microphone and Whisper runtime; no Tk or SQLite in workers."""
from collections import deque
from dataclasses import dataclass
import hashlib
import math
import sys
import time
import os
from pathlib import Path
import queue
import shutil
import ssl
import tempfile
import threading
import urllib.parse
import urllib.request

MODEL_REPO='Systran/faster-whisper-base'
MODEL_REVISION='ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66'
MODEL_URL=f'https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/'
MODEL_FILES=('config.json','tokenizer.json','vocabulary.txt','model.bin')
MODEL_SHA256='d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9'
MODEL_LIMIT=160*1024*1024
TARGET_RATE=16000
BIBLE_MIN_SECONDS=2.0
BIBLE_HOP_SECONDS=1.5
BIBLE_OVERLAP_SECONDS=4.5
SONG_MIN_SECONDS=2.5
SONG_HOP_SECONDS=1.5
SONG_OVERLAP_SECONDS=5.0

def model_directory(home):
    return Path(home)/'speech-models'/('whisper-base-'+MODEL_REVISION[:7])

def model_ready(path):
    path=Path(path)
    try:
        return all((path/f).is_file() and (path/f).stat().st_size>0 for f in MODEL_FILES) and (path/'model.bin').stat().st_size>100_000_000
    except OSError:return False

class SpeechCancelled(Exception):pass

def _approved_host(url):
    u=urllib.parse.urlsplit(url)
    host=u.hostname or ''
    return u.scheme=='https' and u.username is None and u.password is None and (
        host=='huggingface.co' or host.endswith('.huggingface.co') or host.endswith('.hf.co'))

class _ModelRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not _approved_host(newurl):raise ValueError('Unzulässiges Downloadziel für das Sprachmodell.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download_model(destination,stop,progress,opener=None):
    """Download only the fixed revision, bounded and cancelable; publish atomically.

    The GUI must obtain explicit consent before calling this function.
    No audio or credentials are sent. The model weights are SHA-256 verified.
    """
    destination=Path(destination)
    if model_ready(destination):return
    if destination.exists():raise ValueError('Modellordner unvollständig. Bitte den Ordner entfernen und erneut herunterladen: '+str(destination))
    if stop.is_set():raise SpeechCancelled()
    destination.parent.mkdir(parents=True,exist_ok=True)
    if opener is None:
        import certifi
        opener=urllib.request.build_opener(_ModelRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())))
    staging=Path(tempfile.mkdtemp(prefix='.whisper-',dir=destination.parent))
    total=0
    try:
        for filename in MODEL_FILES:
            if stop.is_set():raise SpeechCancelled()
            request=urllib.request.Request(MODEL_URL+filename,headers={'User-Agent':'Worship-Studio/Whisper','Accept-Encoding':'identity'})
            digest=hashlib.sha256()
            with opener.open(request,timeout=20) as response,(staging/filename).open('wb') as out:
                if not _approved_host(response.geturl()):raise ValueError('Unzulässiges Downloadziel.')
                length=response.headers.get('Content-Length')
                if length and int(length)+total>MODEL_LIMIT:raise ValueError('Sprachmodell überschreitet das Downloadlimit.')
                while True:
                    if stop.is_set():raise SpeechCancelled()
                    block=response.read(256*1024)
                    if not block:break
                    total+=len(block)
                    if total>MODEL_LIMIT:raise ValueError('Sprachmodell überschreitet das Downloadlimit.')
                    digest.update(block);out.write(block)
                    progress(total)
            if filename=='model.bin' and digest.hexdigest()!=MODEL_SHA256:
                raise ValueError('Prüfsumme des Sprachmodells stimmt nicht.')
        if stop.is_set():raise SpeechCancelled()
        if not model_ready(staging):raise ValueError('Sprachmodell unvollständig.')
        os.replace(staging,destination)
    finally:
        if staging.exists():shutil.rmtree(staging,ignore_errors=True)

@dataclass(frozen=True)
class AudioDevice:
    index:int
    name:str
    hostapi:int
    host_name:str
    channels:int
    samplerate:int

    @property
    def label(self):
        return f'{self.name} · {self.host_name} ({self.index})'

def audio_input_preference(cfg,mode):
    raw=cfg.get('speech_inputs',{}) if isinstance(cfg,dict) else {}
    choice=raw.get(mode,{}) if isinstance(raw,dict) else {}
    return choice if isinstance(choice,dict) else {}

def audio_input_choice(devices,default,saved):
    """Match the device name and host API, not a renumbered PortAudio index."""
    matches=[i for i,d in enumerate(devices) if d.name==saved.get('name') and d.host_name==saved.get('host')]
    if len(matches)==1:index=matches[0]
    else:index=next((i for i in matches if devices[i].index==saved.get('index')),None)
    restored=index is not None
    if not restored:index=next((i for i,d in enumerate(devices) if d.index==default),0 if devices else -1)
    channel=saved.get('channel',1) if restored else 1
    if type(channel) is not int or index<0 or not 1<=channel<=devices[index].channels:channel=1
    return index,channel,bool(saved) and not restored

def audio_input_record(device,channel):
    return {'name':device.name,'host':device.host_name,'index':device.index,'channel':int(channel)}

def audio_devices():
    import sounddevice as sd
    devices=sd.query_devices()
    hosts=sd.query_hostapis()
    result=[AudioDevice(i,str(d['name']),int(d['hostapi']),str(hosts[d['hostapi']]['name']),
                        int(d['max_input_channels']),int(d['default_samplerate']))
            for i,d in enumerate(devices) if d['max_input_channels']>0]
    default=sd.default.device[0]
    return result,int(default) if default is not None else -1

MICROPHONE_HELP = ('Bitte unter macOS in Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon '
                   'den Zugriff für Worship Studio erlauben und die App ggf. neu starten.')

def check_microphone_permission(stop, status):
    """Explicitly request macOS audio authorization only after Start was clicked."""
    if sys.platform != 'darwin':return
    from AVFoundation import (AVCaptureDevice, AVMediaTypeAudio,
                              AVAuthorizationStatusAuthorized, AVAuthorizationStatusNotDetermined)
    permission=AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio)
    if permission==AVAuthorizationStatusAuthorized:return
    if permission!=AVAuthorizationStatusNotDetermined:raise PermissionError(MICROPHONE_HELP)
    status('Warte auf Mikrofonfreigabe von macOS …')
    finished=threading.Event();granted=[]
    def completed(allowed):
        granted.append(bool(allowed));finished.set()
    AVCaptureDevice.requestAccessForMediaType_completionHandler_(AVMediaTypeAudio,completed)
    while not finished.wait(.1):
        if stop.is_set():raise SpeechCancelled()
    if stop.is_set():raise SpeechCancelled()
    if not granted[0]:raise PermissionError(MICROPHONE_HELP)


def microphone_error(exc):
    if isinstance(exc,PermissionError):return 'Audioquelle nicht verfügbar: '+str(exc)
    help_text=MICROPHONE_HELP if sys.platform=='darwin' else 'Bitte Audioquelle, Eingangskanal und Mikrofonberechtigung prüfen.'
    return 'Audioquelle nicht verfügbar: '+str(exc)+'\n'+help_text


class AudioWindow:
    """Bounded rolling audio buffer; inference never queues stale windows."""
    def __init__(self,rate,seconds=9):
        self.rate=rate;self.limit=rate*seconds
        self.blocks=deque();self.size=0;self.end=0
        self.lock=threading.Lock();self.level=0.;self.updated_at=None

    def append(self,samples,discontinuity=False):
        # Called from PortAudio; short copy and bounded queue only.
        import numpy as np
        samples=samples.copy()
        rms=float(np.sqrt(np.mean(samples*samples))) if len(samples) else 0.
        with self.lock:
            self.level=rms if math.isfinite(rms) else 0.
            self.updated_at=time.monotonic()
            if discontinuity:self.blocks.clear();self.size=0
            self.end+=len(samples);self.blocks.append(samples);self.size+=len(samples)
            while self.size>self.limit:
                excess=self.size-self.limit
                first=self.blocks[0]
                if len(first)<=excess:self.size-=len(self.blocks.popleft())
                else:self.blocks[0]=first[excess:];self.size-=excess

    def meter(self):
        with self.lock:
            if self.updated_at is None or time.monotonic()-self.updated_at>1:return None
            return max(-60.,min(0.,20*math.log10(max(self.level,.001))))

    def snapshot(self,last_end,minimum=4,hop=3,overlap=None,with_time=False):
        import numpy as np
        with self.lock:
            if self.size<self.rate*minimum or self.end-last_end<self.rate*hop:return None
            end=self.end;blocks=list(self.blocks);captured_at=self.updated_at
        samples=np.concatenate(blocks)
        if overlap is not None:
            # Keep recent speech context, but do not decode the full rolling
            # nine seconds again every time a new block is available.
            wanted=max(int(self.rate*minimum),end-last_end+int(self.rate*overlap))
            samples=samples[-wanted:]
        return (end,samples,captured_at) if with_time else (end,samples)

def resample(samples,source_rate,target_rate=TARGET_RATE):
    import numpy as np
    samples=np.asarray(samples,dtype=np.float32)
    if source_rate==target_rate:return samples
    if source_rate>target_rate:
        # Light low-pass filtering before downsampling typical 44.1/48 kHz mics.
        n=max(1,round(source_rate/target_rate))
        samples=np.convolve(samples,np.ones(n,dtype=np.float32)/n,mode='same')
    count=int(len(samples)*target_rate/source_rate)
    return np.interp(np.arange(count)*source_rate/target_rate,np.arange(len(samples)),samples).astype(np.float32)

def local_whisper(path,cpu_threads=2):
    if not model_ready(path):raise ValueError('Bitte zuerst das lokale Sprachmodell installieren.')
    from faster_whisper import WhisperModel
    return WhisperModel(str(path),device='cpu',compute_type='int8',cpu_threads=cpu_threads,num_workers=1,local_files_only=True)

class SpeechSession:
    """Capture and decoding run independently of one another and of Tk.

    Stopping closes the microphone promptly even if a decode is in progress.
    The UI receives only the current transcript and canonical references; no audio is persisted.
    """
    def __init__(self,path,device,channel,detector,model_factory=local_whisper):
        self.path=path;self.device=device;self.channel=channel;self.detector=detector
        self.model_factory=model_factory;self.stop_event=threading.Event()
        self.events=queue.SimpleQueue();self.thread=None
        self.capture_ready=threading.Event();self.rate=0;self.buffer=None

    def start(self):
        if self.thread is not None:raise RuntimeError('Spracherkennung bereits gestartet.')
        self.thread=threading.Thread(target=self._decode,name='bible-speech-decode',daemon=True);self.thread.start()

    def stop(self):self.stop_event.set()

    def _emit(self,kind,value=None):
        if not self.stop_event.is_set() or kind in ('error','done'):self.events.put((kind,value))

    def meter(self):
        return self.buffer.meter() if self.buffer is not None and not self.stop_event.is_set() else None

    def _capture(self):
        try:
            check_microphone_permission(self.stop_event,lambda message:self._emit('status',message))
            if self.stop_event.is_set():return
            self._emit('status','Mikrofon wird geöffnet …')
            import sounddevice as sd
            info=sd.query_devices(self.device.index,'input')
            if info['name']!=self.device.name or int(info['hostapi'])!=self.device.hostapi:
                raise ValueError('Audioquelle wurde geändert. Bitte Geräteliste aktualisieren.')
            if not 1<=self.channel<=int(info['max_input_channels']):
                raise ValueError('Audiokanal nicht verfügbar.')
            rate=int(info['default_samplerate'])
            try:sd.check_input_settings(device=self.device.index,channels=self.channel,dtype='float32',samplerate=TARGET_RATE);rate=TARGET_RATE
            except Exception:pass
            if rate<=0:raise ValueError('Ungültige Audio-Abtastrate.')
            self.rate=rate;self.buffer=AudioWindow(rate)
            def callback(indata,frames,time,status):
                if not self.stop_event.is_set():
                    self.buffer.append(indata[:,self.channel-1],getattr(status,'input_overflow',False))
            if self.stop_event.is_set():return
            with sd.InputStream(device=self.device.index,channels=self.channel,samplerate=rate,dtype='float32',
                                blocksize=max(1,rate//10),callback=callback) as stream:
                self.capture_ready.set()
                while not self.stop_event.wait(.2):
                    if not stream.active:raise ValueError('Audioaufnahme wurde unterbrochen.')
        except SpeechCancelled:pass
        except Exception as exc:
            if not self.stop_event.is_set():self._emit('error',microphone_error(exc))
            self.stop_event.set()
        finally:
            self.capture_ready.set()

    def _decode(self):
        capture=None
        try:
            import numpy as np
            capture=threading.Thread(target=self._capture,name='bible-speech-input',daemon=True);capture.start()
            while not self.capture_ready.wait(.1):
                if self.stop_event.is_set():return
            if self.stop_event.is_set():return
            self._emit('status','Mikrofon aktiv · lokales Sprachmodell wird geladen …')
            bible_mode=getattr(self.detector,'low_latency',False) is True
            song_mode=getattr(self.detector,'song_mode',False) is True
            try:
                if (bible_mode or song_mode) and self.model_factory is local_whisper:model=self.model_factory(self.path,cpu_threads=max(1,min(4,os.cpu_count() or 2)))
                else:model=self.model_factory(self.path)
            except Exception as exc:
                raise RuntimeError('Whisper-Sprachmodell konnte nicht geladen werden. Modell und Installation prüfen: '+str(exc)) from exc
            if self.stop_event.is_set():return
            self._emit('status','Hört zu · lokal · keine Aufnahme gespeichert')
            end=0;previous_transcript='';previous_end=0
            while not self.stop_event.wait(.06 if bible_mode or song_mode else .15):
                if self.buffer is None:continue
                if song_mode:result=self.buffer.snapshot(end,minimum=SONG_MIN_SECONDS,hop=SONG_HOP_SECONDS,overlap=SONG_OVERLAP_SECONDS,with_time=True)
                elif bible_mode:result=self.buffer.snapshot(end,minimum=BIBLE_MIN_SECONDS,hop=BIBLE_HOP_SECONDS,overlap=BIBLE_OVERLAP_SECONDS)
                else:result=self.buffer.snapshot(end)
                if result is None:continue
                end,samples=result[:2]
                captured_at=result[2] if song_mode else None
                if np.sqrt(np.mean(samples*samples))<.001:
                    previous_transcript='';continue
                audio=resample(samples,self.rate)
                self._emit('status','Sprache wird ausgewertet …')
                options=dict(language='de',beam_size=1,temperature=0,vad_filter=True,condition_on_previous_text=False,without_timestamps=True)
                if bible_mode:options['vad_parameters']={'min_silence_duration_ms':400,'speech_pad_ms':250}
                if song_mode:options.update(word_timestamps=True,vad_parameters={'min_silence_duration_ms':600,'speech_pad_ms':300})
                started=time.monotonic()
                segments,_=model.transcribe(audio,**options)
                segments=list(segments)
                transcript=' '.join(' '.join(s.text.split()) for s in segments).strip()
                if self.stop_event.is_set():break
                context=transcript
                if bible_mode and previous_transcript and transcript and end-previous_end<=self.rate*BIBLE_OVERLAP_SECONDS:
                    from bible_speech import join_reference_context
                    context=join_reference_context(previous_transcript,transcript)
                references=self.detector.detect(context)
                previous_transcript=transcript;previous_end=end
                self._emit('transcript',transcript[-1000:])
                if song_mode:
                    from song_follow import SongObservation,TimedWord
                    audio_start=captured_at-len(samples)/self.rate
                    timing=[]
                    for segment in segments:
                        for word in getattr(segment,'words',None) or ():
                            try:
                                a,b=float(word.start),float(word.end)
                                if math.isfinite(a) and math.isfinite(b) and 0<=a<=b<=len(samples)/self.rate+.25:
                                    timing.append(TimedWord(str(word.word),audio_start+a,min(captured_at,audio_start+b)))
                            except (AttributeError,TypeError,ValueError):continue
                    self._emit('song-observation',SongObservation(transcript,captured_at,tuple(timing)))
                state=('Gesangstext erkannt' if transcript else 'kein Gesangstext erkannt') if song_mode else ('Bibelstelle erkannt' if references else 'keine Bibelstelle erkannt' if transcript else 'keine Sprache erkannt')
                self._emit('status','Hört zu · '+state+(f' · Auswertung {time.monotonic()-started:.1f} s' if bible_mode or song_mode else ''))
                for ref in references:self._emit('reference',str(ref))
        except Exception as exc:
            if not self.stop_event.is_set():self._emit('error','Spracherkennung nicht verfügbar: '+str(exc))
        finally:
            self.stop_event.set()
            if capture is not None:capture.join()
            self.buffer=None  # discard the rolling audio as soon as the session ends
            self._emit('done')
