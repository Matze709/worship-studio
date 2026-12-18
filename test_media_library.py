"""Catalog, type routing, silent previews and decoder lifecycle."""
import os
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch

from media_library import (category, catalog, import_medium, import_batch, media_row, poster, sidecar, validate_av)
from media_playback import MediaPlayback
from file_drop import prepare_dropped_files
from studio_ui import check_plan

class Scheduler:
    def __init__(self):self.pending={};self.counter=0
    def after(self,delay,callback):
        self.counter+=1;self.pending[self.counter]=callback;return self.counter
    def after_cancel(self,job):self.pending.pop(job,None)
    def step(self):
        if self.pending:
            key=next(iter(self.pending));self.pending.pop(key)()

class MediaLibraryTests(unittest.TestCase):
    def test_import_originals_and_reuse_converted_deck(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp);source=home/'Predigt.PDF';source.write_bytes(b'pdf')
            page=home/'slides'/'1.png';page.parent.mkdir();Image.new('RGB',(40,30)).save(page)
            converter=Mock(return_value={'kind':'presentation','title':'Predigt','pages':[str(page)]})
            stored=import_medium(source,home,Mock(),converter)
            self.assertEqual(stored.read_bytes(),b'pdf');self.assertEqual(category(stored),'PDF')
            self.assertEqual(poster(stored),page);source.unlink()
            self.assertEqual(media_row(stored)['pages'],[str(page)])
            self.assertEqual(media_row(stored)['title'],'Predigt')
            self.assertEqual(catalog(home,'PDF','pred'),[stored])
            self.assertEqual(catalog(home,'Videos'),[])
            converter.assert_called_once()

    def test_audio_video_copy_and_filter_no_playback(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp);audio=home/'Musik.MP3';audio.write_bytes(b'audio')
            video=home/'Film.mp4';video.write_bytes(b'video')
            with patch('media_library.video_thumbnail',return_value=Image.new('RGB',(32,20))) as preview:
                clips,warnings=import_batch([audio,video,home/'bad.xyz'],home,Mock(),Mock())
            self.assertEqual(len(clips),2);self.assertEqual(len(warnings),1)
            self.assertEqual(media_row(clips[0])['media_type'],'audio')
            self.assertEqual(media_row(clips[1])['media_type'],'video')
            self.assertTrue(poster(clips[1]).is_file())
            self.assertIsNone(poster(clips[0]));preview.assert_called_once()
            self.assertEqual(len(catalog(home)),2)
            self.assertEqual(catalog(home,'Audio','MUSIK'),[clips[0]])
            self.assertEqual(validate_av(media_row(clips[0])),clips[0])
            self.assertEqual(prepare_dropped_files([audio],Mock(),Mock(),Mock(),home)[0][0]['media_type'],'audio')

    def test_failed_conversion_removes_catalog_source(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp);source=home/'bad.pptx';source.write_bytes(b'bad')
            with self.assertRaises(ValueError):
                import_medium(source,home,Mock(),Mock(side_effect=ValueError('bad')))
            self.assertEqual(catalog(home),[])

    def test_playback_controller_stops_and_loops(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'music.wav';path.write_bytes(b'abc')
            row={'kind':'media','media_type':'audio','path':str(path)}
            scheduler=Scheduler();factory=Mock()
            factory.return_value.get_frame.return_value=(None,0.02)
            ended=Mock();frame=Mock()
            playback=MediaPlayback(scheduler,row,frame,ended,factory=factory)
            factory.assert_not_called();playback.start();scheduler.step()
            self.assertTrue(factory.call_args.kwargs['ff_opts']['vn'])
            self.assertTrue(playback.pause());self.assertFalse(playback.pause())
            playback.set_volume(.3);factory.return_value.set_volume.assert_called_with(.3)
            playback.loop=True;factory.return_value.get_frame.return_value=(None,'eof')
            scheduler.step();self.assertEqual(factory.call_count,2);ended.assert_not_called()
            playback.loop=False;scheduler.step();ended.assert_called_once_with(None)
            self.assertTrue(playback.closed);self.assertFalse(scheduler.pending)
            frame.assert_not_called()

    def test_error_and_explicit_close_never_schedule_again(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'video.mp4';path.write_bytes(b'abc')
            row={'kind':'media','media_type':'video','path':str(path)}
            scheduler=Scheduler();factory=Mock();ended=Mock()
            factory.return_value.get_frame.return_value=(None,0.01)
            playback=MediaPlayback(scheduler,row,Mock(),ended,factory=factory);playback.start()
            factory.call_args.kwargs['callback']('read:error','kaputt');scheduler.step()
            ended.assert_called_once_with('kaputt');self.assertFalse(scheduler.pending)
            playback.close();factory.return_value.close_player.assert_called_once()

    def test_media_dialog_native_filter_and_add(self):
        import tkinter as tk
        from tkinter import ttk
        from media_dialog import open_media_library
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            with tempfile.TemporaryDirectory() as temp:
                home=Path(temp);audio=home/'Musik.mp3';audio.write_bytes(b'audio')
                import_medium(audio,home,Mock(),Mock())
                app=Mock();app.r=root;app.data_home=home;app.ui_palette=palette('light');app.media_library_window=None
                app.dialog_window.side_effect=lambda *a,**k:tk.Toplevel(root)
                app.guarded.side_effect=lambda fn:fn()
                root.update();open_media_library(app);w=app.media_library_window;root.update()
                def walk(parent):
                    for child in parent.winfo_children():
                        yield child
                        yield from walk(child)
                selector=next(x for x in walk(w) if isinstance(x,ttk.Combobox))
                selector.set('Videos');root.update()
                self.assertFalse(any(isinstance(x,ttk.Button) and x.cget('text')=='Audio · Musik' for x in walk(w)))
                selector.set('Audio');root.update()
                button=next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')=='Audio · Musik')
                button.invoke();root.update()
                self.assertEqual(app.append.call_args.args[0]['media_type'],'audio')
                self.assertFalse(w.winfo_exists())
        finally:root.destroy()

    def test_real_decoder_silent_audio_and_video(self):
        # No physical sound device required in automated Windows CI.
        with patch.dict(os.environ,{'SDL_AUDIODRIVER':'dummy'}):
            try:from ffpyplayer.player import MediaPlayer
            except ImportError:
                if os.environ.get('GITHUB_ACTIONS')=='true':self.fail('ffpyplayer missing from Windows test environment')
                self.skipTest('ffpyplayer not installed')
            import cv2
            import numpy as np
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);audio=root/'test.wav';video=root/'test.avi'
                with wave.open(str(audio),'wb') as sound:
                    sound.setnchannels(1);sound.setsampwidth(2);sound.setframerate(16000)
                    sound.writeframes(b'\0\0'*6400)
                writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),15,(64,48))
                self.assertTrue(writer.isOpened())
                for i in range(10):writer.write(np.full((48,64,3),i*20,dtype=np.uint8))
                writer.release()
                for path,kind in ((video,'video'),(audio,'audio')):
                    with self.subTest(kind=kind):
                        scheduler=Scheduler();frames=[];ended=[]
                        playback=MediaPlayback(scheduler,{'media_type':kind,'path':str(path)},frames.append,ended.append,volume=0)
                        try:
                            playback.start();deadline=time.monotonic()+8
                            while not ended and time.monotonic()<deadline:
                                scheduler.step();time.sleep(.02)
                            self.assertEqual(ended,[None])
                            if kind=='video':self.assertTrue(frames);self.assertEqual(frames[0].size,(64,48))
                            else:self.assertEqual(frames,[])
                        finally:playback.close()

if __name__=='__main__':unittest.main()
