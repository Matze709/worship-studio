"""Audio-only playback through a decoded PCM stream and PortAudio.

The video decoder is not used for audio-only files. Device open and decoding
run off the GUI thread; Tk polls progress and completion on its own thread.
"""
import contextlib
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
    def __init__(self,root,row,finished,progress=None,volume=1.,loop=False,backend=None):
        self.root=root;self.path=validate_av(row);self.finished=finished;self.progress=progress
        self.volume=max(0.,min(1.,float(volume)));self.loop=bool(loop)
        self.backend=backend or open_audio_output
        self.paused=False;self.closed=False;self.job=None;self.thread=None
        self.cancel=threading.Event();self.resume=threading.Event();self.resume.set()
        self.events=queue.SimpleQueue()
        self.position=0.;self.peak=0.;self.device='';self.started=False

    def start(self):
        if self.closed or self.thread is not None:return
        self.thread=threading.Thread(target=self._run,daemon=True,name='WorshipAudio')
        self.thread.start();self.job=self.root.after(70,self.poll)

    def _run(self):
        error=None
        try:
            while not self.cancel.is_set():
                written=0
                with self.backend(self.path) as (stream,blocks,rate,device):
                    self.device=device
                    for block in blocks:
                        # Keep latency and stop/pause response bounded even
                        # when a decoder returns unusually large frames.
                        for i in range(0,len(block),max(1,rate//50)):
                            while not self.cancel.is_set() and not self.resume.wait(.05):pass
                            if self.cancel.is_set():break
                            samples=block[i:i+max(1,rate//50)]*self.volume
                            stream.write(samples)
                            written+=len(samples);self.position=written/rate
                            self.peak=float(abs(samples).max()) if len(samples) else 0.
                            self.started=True
                        if self.cancel.is_set():break
                    if self.cancel.is_set():stream.abort();break
                    if not written:raise ValueError('Die Audiodatei enthält keine abspielbaren Samples.')
                if not self.loop:break
                self.position=0.
        except Exception as exc:
            error=str(exc) or 'Unbekannter Audiofehler.'
        finally:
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
