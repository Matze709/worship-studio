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

    def test_recent_and_favorites_persist_and_keep_originals(self):
        from media_library import update_library,library_sections,library_state
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp);folder=home/'media';folder.mkdir()
            paths=[folder/f'Medium{i}.png' for i in range(8)]
            for path in paths:path.write_bytes(b'image')
            self.assertEqual(library_sections(home)[:3],([],[],paths))
            for path in paths:update_library(home,[path],'recent')
            self.assertEqual(library_state(home)['recent'],[p.name for p in paths[::-1][:6]])
            update_library(home,[paths[2]],'recent')
            recent,pinned,other,starred=library_sections(home)
            self.assertEqual(recent,[paths[2],paths[7],paths[6],paths[5],paths[4],paths[3]])
            update_library(home,[paths[0],paths[2]],'favorite')
            recent,pinned,other,starred=library_sections(home)
            self.assertEqual(pinned,[paths[0],paths[2]])
            self.assertEqual(other,[paths[1]])
            self.assertEqual(starred,{paths[0].name,paths[2].name})
            self.assertEqual(library_sections(home,'Videos')[:3],([],[],[]))
            self.assertEqual(library_sections(home,'Bilder','Medium0')[1],[paths[0]])
            update_library(home,[paths[0]],'remove')
            self.assertTrue(paths[0].is_file())
            self.assertEqual(library_sections(home)[1],[paths[2]])
            self.assertEqual(library_sections(home)[0],recent)
            external=home/'outside.png';external.write_bytes(b'image')
            update_library(home,[external],'favorite')
            self.assertEqual(library_state(home)['favorites'],[paths[2].name])
            # A user-data directory moved between machines keeps relative IDs.
            new=home/'relocated'
            import shutil
            shutil.copytree(folder,new/'media')
            shutil.copy2(home/'media-library.json',new/'media-library.json')
            self.assertEqual([p.name for p in library_sections(new)[1]],[paths[2].name])

    def test_media_history_queued_after_live_and_converted_deck_matched(self):
        from media_library import queue_recent_media,library_state,row_library_media
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp);source=home/'slides.pdf';source.write_bytes(b'PDF')
            page=home/'page.png';page.write_bytes(b'PNG')
            deck={'kind':'presentation','title':'Deck','pages':[str(page)]}
            stored=import_medium(source,home,None,Mock(return_value=deck))
            app=Mock();app.data_home=home
            self.assertEqual(row_library_media(home,deck),[stored])
            queue_recent_media(app,deck)
            self.assertEqual(library_state(home)['recent'],[])
            app.r.after_idle.call_args.args[0]()
            self.assertEqual(library_state(home)['recent'],[stored.name])
            queue_recent_media(app,deck);app.r.after_idle.assert_called_once()
            self.assertEqual(library_state(home)['recent'],[stored.name])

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
                # Old unmarked media stays in the catalog but not the main view.
                self.assertFalse(any(isinstance(x,ttk.Label) and x.cget('text')=='Weitere Medien' for x in walk(w)))
                self.assertFalse(any(isinstance(x,ttk.Button) and x.cget('text')=='Audio · Musik' for x in walk(w)))
                manage=next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')=='★ Favoriten verwalten')
                manage.invoke();root.update()
                manager=root.winfo_children()[-1]
                available=next(x for x in walk(manager) if isinstance(x,tk.Listbox) and x.size()==1)
                available.selection_set(0)
                pin=next(x for x in walk(manager) if isinstance(x,ttk.Button) and x.cget('text')=='Zu Favoriten hinzufügen →')
                pin.invoke();root.update()
                manager.destroy()
                selector=next(x for x in walk(w) if isinstance(x,ttk.Combobox))
                selector.set('Videos');root.update()
                self.assertFalse(any(isinstance(x,ttk.Button) and x.cget('text')=='Audio · Musik' for x in walk(w)))
                selector.set('Audio');root.update()
                self.assertTrue(any(isinstance(x,ttk.Button) and x.cget('text')=='★ Entfernen' for x in walk(w)))
                from media_library import library_state
                self.assertEqual(len(library_state(home)['favorites']),1)
                manage=next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')=='★ Favoriten verwalten')
                manage.invoke();root.update()
                manager=root.winfo_children()[-1]
                favorites=next(x for x in walk(manager) if isinstance(x,tk.Listbox) and x.size()==1)
                favorites.selection_set(0)
                remove=next(x for x in walk(manager) if isinstance(x,ttk.Button) and x.cget('text')=='Aus Favoriten entfernen')
                remove.invoke();root.update()
                self.assertEqual(library_state(home)['favorites'],[])
                self.assertEqual(len(catalog(home)),1)
                manager.destroy()
                self.assertFalse(any(isinstance(x,ttk.Button) and x.cget('text')=='Audio · Musik' for x in walk(w)))
                # Normal imports must remain accessible even without the old catalog section.
                fresh=home/'Neu.mp3';fresh.write_bytes(b'audio2')
                import_button=next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')=='Medien importieren …')
                with patch('media_dialog.fd.askopenfilenames',return_value=(str(fresh),)):
                    import_button.invoke()
                    deadline=time.monotonic()+3
                    while not library_state(home)['recent'] and time.monotonic()<deadline:
                        root.update();time.sleep(.02)
                    root.update()
                button=next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')=='Audio · Neu')
                button.invoke();root.update()
                self.assertEqual(len(library_state(home)['recent']),1)
                self.assertEqual(app.append.call_args.args[0]['media_type'],'audio')
                self.assertFalse(w.winfo_exists())
        finally:root.destroy()

    def test_compact_media_columns_and_preview_images(self):
        from media_dialog import media_columns,media_thumbnail,compact_media_label,MEDIA_THUMB_SIZE
        from workspace_style import palette
        from PIL import Image,ImageColor
        self.assertEqual(media_columns(840),6)
        self.assertEqual(media_columns(510),3)
        self.assertEqual(media_columns(2000),6)
        self.assertEqual(media_columns(20),1)
        title=compact_media_label('Bilder','Ein sehr langer Dateiname',len,12)
        self.assertTrue(title.startswith('Bild\n'))
        self.assertTrue(title.endswith('…'))
        self.assertTrue(all(len(line)<=12 for line in title.splitlines()))
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'portrait.png'
            Image.new('RGB',(100,200),'red').save(path)
            colors=palette('light');thumb=media_thumbnail(path,colors)
            self.assertEqual(thumb.size,MEDIA_THUMB_SIZE)
            self.assertEqual(thumb.getpixel((0,0)),ImageColor.getrgb(colors['well']))
            self.assertEqual(thumb.getpixel((52,29)),(255,0,0))
            audio=media_thumbnail(Path(temp)/'song.wav',colors)
            self.assertEqual(audio.size,MEDIA_THUMB_SIZE)
            self.assertGreater(len(audio.getcolors()),1)

    def test_six_recent_tiles_fit_above_favorites_and_resize(self):
        import tkinter as tk
        from tkinter import ttk
        from PIL import Image
        from media_dialog import open_media_library
        from media_library import update_library
        from workspace_style import palette
        from dialog_tools import DialogTools
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('1000x800');root.update()
            with tempfile.TemporaryDirectory() as temp:
                home=Path(temp)
                owner=DialogTools();owner.r=root;owner.data_home=home
                owner.ui_palette=palette('light');owner.guarded=lambda fn:fn();owner.status=Mock()
                paths=[]
                for i in range(6):
                    source=home/f'Testbild {i}.png';Image.new('RGB',(300,200),'red').save(source)
                    paths.append(import_medium(source,home,lambda *a:source,Mock()))
                # Supply the exact catalog names, independent of the import callback.
                with patch('media_dialog.library_sections',return_value=(paths,paths[:2],[],{paths[0].name,paths[1].name})):
                    open_media_library(owner)
                    w=owner.media_library_window;w.geometry('880x660');root.update()
                    def walk(parent):
                        for child in parent.winfo_children():
                            yield child;yield from walk(child)
                    tiles=[x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('style')=='MediaTile.TButton']
                    self.assertEqual(len(tiles),8)
                    self.assertEqual({int(x.master.grid_info()['row']) for x in tiles[:6]},{0})
                    self.assertEqual({int(x.master.grid_info()['column']) for x in tiles[:6]},set(range(6)))
                    canvas=next(x for x in walk(w) if isinstance(x,tk.Canvas))
                    self.assertLessEqual(tiles[6].master.winfo_rooty()+tiles[6].master.winfo_height(),canvas.winfo_rooty()+canvas.winfo_height())
                    w.geometry('500x660');root.update()
                    self.assertEqual({int(x.master.grid_info()['row']) for x in tiles[:6]},{0,1})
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
