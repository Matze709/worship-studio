"""Audio-only playback through a decoded PCM stream and PortAudio.

The video decoder is not used for audio-only files. Device open and decoding
run off the GUI thread; Tk polls progress and completion on its own thread.
"""
import contextlib
import math
import wave
import threading
import queue
from media_library import validate_av


def audio_dependencies():
    try:
        import av
        import sounddevice as sd
        import numpy as np
        return av,sd,np
    except (ImportError,OSError) as exc:
        raise ValueError('Audiowiedergabe nicht verfügbar (Audio-Bibliothek fehlt): '+str(exc)) from exc


def audio_duration(row):
    """Read local header metadata without opening the audio output device."""
    try:
        path=validate_av(row)
        if path.suffix.casefold()=='.wav':
            try:
                with wave.open(str(path),'rb') as wav:
                    return wav.getnframes()/wav.getframerate()
            except (wave.Error,EOFError):pass
        import av
        with av.open(str(path)) as container:
            if not container.streams.audio:return None
            stream=container.streams.audio[0]
            value=float(stream.duration*stream.time_base) if stream.duration is not None and stream.time_base is not None else (
                float(container.duration)/av.time_base if container.duration is not None else 0.)
            return value if math.isfinite(value) and value>0 else None
    except Exception:return None

def clamp_position(value,duration):
    try:value=float(value)
    except (ValueError,TypeError,OverflowError):return 0.
    if not math.isfinite(value):return 0.
    return max(0.,min(value,duration)) if duration is not None else max(0.,value)


@contextlib.contextmanager
def open_audio_output(path):
    av,sd,np=audio_dependencies()
    # Resolve the current OS default, not the microphone or a hard-coded
    # HDMI output. PortAudio reports an actionable error if none exists.
    try:
        device=sd.query_devices(kind='output')
        rate=int(device['default_samplerate'])
        channels=min(2,int(device['max_output_channels']))
        if channels<1 or rate<1:raise ValueError('Kein Audiogerät verfügbar.')
    except Exception as exc:
        raise ValueError('Kein Audio-Ausgabegerät verfügbar. Bitte System-Tonausgabe prüfen: '+str(exc)) from exc
    with av.open(str(path)) as container:
        if not container.streams.audio:raise ValueError('Die Datei enthält keine Audiospur.')
        source=container.streams.audio[0]
        resampler=av.AudioResampler(format='flt',layout='stereo' if channels==2 else 'mono',rate=rate)
        def blocks():
            for frame in container.decode(source):
                for converted in resampler.resample(frame):
                    yield np.ascontiguousarray(converted.to_ndarray().reshape(-1,channels),dtype='float32')
            for converted in resampler.resample(None):
                yield np.ascontiguousarray(converted.to_ndarray().reshape(-1,channels),dtype='float32')
        try:stream=sd.OutputStream(samplerate=rate,channels=channels,dtype='float32',latency='low')
        except Exception as exc:raise ValueError('Tonausgabe konnte nicht geöffnet werden ('+device['name']+'): '+str(exc)) from exc
        with stream:
            yield stream,blocks(),rate,device['name']


class AudioPlayback:
    def __init__(self,root,row,finished,progress=None,volume=1.,loop=False,backend=None,duration=None,start_position=0.):
        self.root=root;self.path=validate_av(row);self.finished=finished;self.progress=progress
        self.volume=max(0.,min(1.,float(volume)));self.loop=bool(loop)
        self.backend=backend or open_audio_output
        self.paused=False;self.closed=False;self.job=None;self.thread=None
        self.cancel=threading.Event();self.resume=threading.Event();self.resume.set()
        self.events=queue.SimpleQueue()
        self.duration=duration if duration is not None else audio_duration(row)
        self.position=clamp_position(start_position,self.duration);self.peak=0.;self.device='';self.started=False
        self._seek_lock=threading.Lock();self._pending_seek=self.position
        self._seek_event=threading.Event();self._done=False;self.seeking=self.position>0

    def start(self):
        if self.closed or self.thread is not None:return
        self.thread=threading.Thread(target=self._run,daemon=True,name='WorshipAudio')
        self.thread.start();self.job=self.root.after(70,self.poll)

    def seek(self,seconds):
        """Queue a new position; only the decoder thread touches the stream."""
        if self.closed or self.duration is None:return False
        with self._seek_lock:
            if self._done:return False
            self._pending_seek=clamp_position(seconds,self.duration)
            self.position=self._pending_seek;self.peak=0.;self.seeking=True
            self._seek_event.set()
        return True

    def _run(self):
        error=None
        try:
            while not self.cancel.is_set():
                with self._seek_lock:
                    target=self._pending_seek
                    self._pending_seek=0.
                    self._seek_event.clear()
                decoded=0
                with self.backend(self.path) as (stream,blocks,rate,device):
                    self.device=device
                    # Decode-and-discard to the exact sample position. This
                    # avoids container timestamp/keyframe inaccuracies for VBR
                    # MP3 and AAC; it runs off the GUI thread.
                    skip=round(target*rate);written=skip
                    for block in blocks:
                        if self.cancel.is_set() or self._seek_event.is_set():break
                        decoded+=len(block)
                        if skip:
                            count=min(skip,len(block));skip-=count;block=block[count:]
                        if not skip:
                            with self._seek_lock:
                                if not self._seek_event.is_set():self.seeking=False
                        for i in range(0,len(block),max(1,rate//50)):
                            while not self.cancel.is_set() and not self._seek_event.is_set() and not self.resume.wait(.02):pass
                            if self.cancel.is_set() or self._seek_event.is_set():break
                            samples=block[i:i+max(1,rate//50)]*self.volume
                            stream.write(samples)
                            written+=len(samples)
                            with self._seek_lock:
                                if not self._seek_event.is_set():
                                    self.position=written/rate
                                    self.peak=float(abs(samples).max()) if len(samples) else 0.
                                    self.started=True
                        if self.cancel.is_set() or self._seek_event.is_set():break
                    if self.cancel.is_set() or self._seek_event.is_set():stream.abort()
                    elif not decoded:raise ValueError('Die Audiodatei enthält keine abspielbaren Samples.')
                if self.cancel.is_set():break
                with self._seek_lock:
                    if self._seek_event.is_set():continue
                    if not self.loop:
                        self._done=True
                        # Use actual decoded sample count at natural EOF.
                        self.position=decoded/rate
                        break
                    self.position=0.;self.peak=0.
        except Exception as exc:
            error=str(exc) or 'Unbekannter Audiofehler.'
        finally:
            with self._seek_lock:self._done=True;self.seeking=False
            if not self.cancel.is_set():self.events.put(error)

    def poll(self):
        self.job=None
        if self.closed:return
        if self.progress:self.progress(self)
        try:error=self.events.get_nowait()
        except queue.Empty:
            self.job=self.root.after(70,self.poll);return
        self.closed=True
        self.finished(error)

    def pause(self):
        if self.closed:return False
        self.paused=not self.paused
        if self.paused:self.resume.clear()
        else:self.resume.set()
        return self.paused

    def set_volume(self,value):
        self.volume=max(0.,min(1.,float(value)))

    def close(self):
        if self.closed:return
        self.closed=True;self.cancel.set();self.resume.set()
        if self.job is not None:self.root.after_cancel(self.job);self.job=None
        if self.thread is not None:self.thread.join(timeout=.25)
