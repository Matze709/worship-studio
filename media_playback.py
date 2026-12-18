"""One synchronized audio/video decoder, driven by Tk's scheduler.

No decoder or audio device opens while browsing the catalog. Frame callbacks
run on the Tk thread; decoder callbacks are queued, never call Tk directly.
"""
import math
import queue
from media_library import validate_av

def player_factory():
    try:
        from ffpyplayer.player import MediaPlayer
        return MediaPlayer
    except (ImportError,OSError) as exc:
        raise ValueError('Audio-/Videowiedergabe ist in dieser Installation nicht verfügbar.') from exc

class MediaPlayback:
    def __init__(self,root,row,frame,finished,volume=1.0,loop=False,factory=None):
        self.root=root;self.path=validate_av(row);self.audio=row['media_type']=='audio'
        self.frame=frame;self.finished=finished;self.volume=max(0.,min(1.,float(volume)))
        self.loop=bool(loop);self.factory=factory or player_factory()
        self.player=None;self.job=None;self.paused=False;self.closed=False
        self.events=queue.SimpleQueue()

    def start(self):
        if self.closed:return
        events=self.events=queue.SimpleQueue()
        def callback(selector,value):
            if selector=='eof' or selector.endswith(':error'):events.put((selector,value))
        self.player=self.factory(str(self.path.resolve()),callback=callback,
                                 # Normalize channel layouts before the SDL sink (mono, stereo,
                                 # and multichannel); avoids FFmpeg channel-layout changes.
                                 ff_opts={'vn':self.audio,'out_fmt':'rgb24','volume':self.volume,'sn':True,
                                          'af':'aresample=async=1:first_pts=0,aformat=sample_fmts=s16:channel_layouts=stereo'}, 
                                 lib_opts={'protocol_whitelist':'file'},loglevel='error')
        self.job=self.root.after(10,self.poll)

    def poll(self):
        self.job=None
        if self.closed or self.player is None:return
        try:
            eof=False
            while not self.events.empty():
                key,value=self.events.get_nowait()
                if key.endswith(':error'):raise ValueError(str(value or 'Datei konnte nicht dekodiert werden.'))
                if key=='eof':eof=True
            frame,delay=self.player.get_frame()
            if frame is not None and not self.audio:
                from PIL import Image
                img,_=frame
                size=img.get_size()
                rgb=Image.frombytes('RGB',size,bytes(img.to_bytearray()[0]))
                rgb.thumbnail((1920,1080))
                self.frame(rgb)
            if self.paused:delay=0.1
            elif eof or delay=='eof':
                if self.loop:
                    self._close_decoder();self.start();return
                self.close();self.finished(None);return
            ms=max(10,min(100,round(float(delay)*1000))) if isinstance(delay,(int,float)) and math.isfinite(delay) else 50
            self.job=self.root.after(ms,self.poll)
        except Exception as exc:
            self.close();self.finished(str(exc))

    def pause(self):
        if self.closed or self.player is None:return False
        self.paused=not self.paused
        self.player.set_pause(self.paused)
        return self.paused

    def set_volume(self,value):
        self.volume=max(0.,min(1.,float(value)))
        if not self.closed and self.player is not None:self.player.set_volume(self.volume)

    def _close_decoder(self):
        player,self.player=self.player,None
        if player is not None:player.close_player()

    def close(self):
        if self.closed:return
        self.closed=True
        if self.job is not None:
            self.root.after_cancel(self.job);self.job=None
        self._close_decoder()
