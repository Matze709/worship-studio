"""Audio routing, song association, transport independence and portable plans."""
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch
from audio_output import AudioPlayback
import contextlib,threading,time
from audio_playback_tools import AudioPlaybackTools,associate_playback,detach_playback,playback_track
from app import App
from plan_transfer import save_package,load_plan
from test_media_library import Scheduler

def audio_file(directory,name='Playback.wav'):
    path=Path(directory)/name
    with wave.open(str(path),'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000);out.writeframes(b'\0\0'*4000)
    return {'kind':'media','media_type':'audio','title':name,'path':str(path),'volume':.7}

def song_row():
    return {'kind':'song','title':'Lied','song':{'metadata':{},'sections':[{'label':'Vers 1','text':'Text'}],'order':['Vers 1']},'outputs':['Stage']}

class AudioHarness(AudioPlaybackTools):
    def __init__(self):
        self.r=Scheduler();self.audio_owner=None;self.audio_track=None;self.audio_session=None
        for key in ('audio_title','audio_status','audio_device','audio_elapsed','audio_controls','audio_toggle_button','audio_stop_button','status','live','parts','audio_seekbar','audio_seek_value','audio_remaining','audio_loop','audio_meter'):
            setattr(self,key,Mock())
        self.audio_loop.get.return_value=False
        self.media_playback=None
    stop_media=App.stop_media

class DummyAudio:
    def __init__(self,root,row,finished,**kw):
        self.finished=finished;self.paused=False;self.closed=False;self.volume=kw['volume'];self.duration=kw.get('duration');self.position=kw.get('start_position',0.);self.peak=0.;self.started=True;self.device='Test'
    def start(self):pass
    def pause(self):self.paused=not self.paused;return self.paused
    def seek(self,value):self.position=value;return True
    def close(self):self.closed=True

class AudioPlaybackTests(unittest.TestCase):
    def test_combine_move_replace_detach_and_package(self):
        with tempfile.TemporaryDirectory() as d:
            audio=audio_file(d);song=song_row();other=audio_file(d,'Andere.wav')
            rows=[audio,song,other]
            self.assertEqual(associate_playback(rows,song,audio,audio),0)
            self.assertEqual(rows,[song,other]);self.assertEqual(playback_track(song),audio)
            self.assertEqual(song['outputs'],['Stage'])
            associate_playback(rows,song,other,other)
            self.assertEqual(rows,[song,audio]);self.assertEqual(playback_track(song),other)
            package=Path(d)/'Ablauf.zip';save_package(package,rows)
            Path(other['path']).unlink()
            imported=load_plan(package,Path(d)/'target')
            self.assertTrue(Path(imported[0]['playback']['path']).is_file())
            self.assertEqual(imported[0]['playback']['title'],other['title'])
            self.assertEqual(detach_playback(rows,song),0)
            self.assertEqual(rows,[song,other,audio])
            self.assertNotIn('playback',song)

    def test_sources_prefer_plan_and_keep_library_only_files(self):
        from audio_playback_tools import playback_sources
        from media_library import import_medium,media_row
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)/'app'
            one=audio_file(d,'Eins.wav');two=audio_file(d,'Zwei.wav')
            first=import_medium(one['path'],home,None,None,title='Gleicher Titel')
            other=import_medium(two['path'],home,None,None,title='Gleicher Titel')
            track=media_row(first)
            track['title']='Umbenannt im Ablauf'
            rows=[song_row(),track]
            sources=playback_sources(rows,home)
            self.assertEqual(len(sources),2)
            self.assertEqual(sources[0][0],'02 · Umbenannt im Ablauf')
            self.assertIs(sources[0][1],track)
            self.assertIs(sources[0][2],track)
            self.assertEqual(sources[1][1]['path'],str(other))
            self.assertIsNone(sources[1][2])
            self.assertTrue(first.exists());self.assertTrue(other.exists())
            self.assertEqual(rows[1],track)

    def test_sources_keep_multiple_intentional_plan_positions_and_missing_file(self):
        from audio_playback_tools import playback_sources
        from media_library import import_medium,media_row
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)/'app'
            track=audio_file(d)
            path=import_medium(track['path'],home,None,None)
            first=media_row(path);second=dict(first)
            missing=dict(first,path=str(Path(d)/'missing.wav'))
            sources=playback_sources([first,second,missing],home)
            self.assertEqual(len(sources),3)
            self.assertIs(sources[0][2],first)
            self.assertIs(sources[1][2],second)
            self.assertIs(sources[2][2],missing)
            self.assertEqual(len(playback_sources([],home)),1)
            self.assertTrue(path.exists())

    def test_bad_audio_does_not_change_plan(self):
        song=song_row();bad={'kind':'media','media_type':'video','path':'bad.mp4'}
        rows=[song,bad]
        with self.assertRaises(ValueError):associate_playback(rows,song,bad,bad)
        self.assertEqual(rows,[song,bad]);self.assertNotIn('playback',song)

    def test_close_audio_controls_confirms_if_playing_and_does_not_change_live(self):
        a=AudioHarness();row=song_row();a.audio_owner=row;a.audio_track={}
        a.audio_session=session=Mock();session.paused=False
        with patch('tkinter.messagebox.askyesno',return_value=False):
            a.close_audio_controls()
        self.assertIs(a.audio_session,session)
        a.audio_controls.pack_forget.assert_not_called()
        with patch('tkinter.messagebox.askyesno',return_value=True):
            a.close_audio_controls()
        session.close.assert_called_once()
        self.assertIsNone(a.audio_session);self.assertIsNone(a.audio_owner)
        a.audio_controls.pack_forget.assert_called_once()
        a.live.assert_not_called()
        with patch('tkinter.messagebox.askyesno') as confirm:
            a.close_audio_controls()
            confirm.assert_not_called()

    def test_audio_transport_never_changes_visual_output_and_can_restart(self):
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);row=song_row();row['playback']=track
            a=AudioHarness();factory=Mock(side_effect=DummyAudio)
            with patch('audio_output.AudioPlayback',factory):
                a.arm_audio(row,track);factory.assert_not_called()
                a.start_audio();first=a.audio_session
                a.start_audio();self.assertIs(a.audio_session,first);factory.assert_called_once()
                a.pause_audio();self.assertTrue(first.paused)
                a.pause_audio();self.assertFalse(first.paused)
                self.assertEqual(first.volume,1.0);a.seek_audio(.25);self.assertEqual(first.position,.25)
                a.stop_media(keep_audio=True);self.assertIs(a.audio_session,first)
                a.stop_audio();self.assertIsNone(a.audio_session);self.assertFalse(a.r.pending)
                self.assertIs(a.audio_owner,row)
                a.start_audio();self.assertEqual(factory.call_count,2)
                a.audio_session.finished(None);self.assertIsNone(a.audio_session)
                a.audio_status.set.assert_called_with('Beendet')
                a.stop_media();self.assertIsNone(a.audio_owner)
            a.live.assert_not_called();a.parts.assert_not_called()

    def test_combined_play_pause_and_loop_control(self):
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);a=AudioHarness()
            with patch('audio_output.AudioPlayback',side_effect=DummyAudio) as factory:
                a.arm_audio(track,track)
                a.audio_toggle_button.set_text.assert_called_with('Start')
                self.assertEqual(a.audio_toggle_button.icon,'play')
                a.toggle_audio()
                session=a.audio_session
                a.audio_toggle_button.set_text.assert_called_with('Pause')
                self.assertEqual(a.audio_toggle_button.icon,'pause')
                a.toggle_audio()
                self.assertTrue(session.paused)
                a.audio_toggle_button.set_text.assert_called_with('Weiter')
                a.toggle_audio()
                self.assertFalse(session.paused)
                a.toggle_audio_loop()
                a.audio_loop.set.assert_called_with(True)
                a.audio_loop.get.return_value=True
                a.toggle_audio_loop()
                a.audio_loop.set.assert_called_with(False)
                a.stop_audio()
                self.assertTrue(session.closed)
                a.audio_toggle_button.set_text.assert_called_with('Start')
                a.toggle_audio()
                self.assertEqual(factory.call_count,2)
                a.stop_audio()
            a.live.assert_not_called();a.parts.assert_not_called()

    def test_progress_track_uses_same_seek_coordinates(self):
        from studio_ui import AudioSeekBar
        from workspace_style import palette
        from types import SimpleNamespace
        bar=Mock()
        bar.p=palette('light');bar.duration=100.;bar.focused=False
        bar.winfo_width.return_value=216;bar.winfo_height.return_value=24
        bar.variable.get.return_value=25.
        AudioSeekBar.draw(bar)
        progress=bar.create_line.call_args_list[-1]
        self.assertEqual(progress.args,(8,12.,58.,12.))
        self.assertEqual(progress.kwargs['fill'],bar.p['accent'])
        a=AudioHarness();a.audio_duration_seconds=100.;a.audio_seek_dragging=False
        a.audio_seek_pointer(SimpleNamespace(widget=bar,x=58),'press')
        a.audio_seek_pointer(SimpleNamespace(widget=bar,x=58),'release')
        self.assertEqual(a.audio_position,25.)
        bar.duration=0.;bar.create_oval.reset_mock()
        AudioSeekBar.draw(bar);bar.create_oval.assert_not_called()

    def test_standalone_audio_no_output_and_no_restart_when_live_clicked_again(self):
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);a=AudioHarness();factory=Mock(side_effect=DummyAudio)
            with patch('audio_output.AudioPlayback',factory):
                a.go_audio(track);a.go_audio(track)
                factory.assert_called_once()
                self.assertIs(a.audio_owner,track)
                a.stop_media();self.assertIsNone(a.audio_session)
            a.live.assert_not_called();a.parts.assert_not_called()

    def test_song_slide_progression_preserves_decoder_and_switching_song_stops_it(self):
        from test_song_routing_integration import SongRoutingTests
        with tempfile.TemporaryDirectory() as d:
            a=SongRoutingTests().make_app()
            row=song_row();row['playback']=audio_file(d)
            a.audio_owner=None;a.audio_track=None
            def arm(owner,track):
                a.audio_owner=owner;a.audio_track=track
            a.arm_audio.side_effect=arm
            App.go_song(a,row,*a.slides[0],0,['Beamer','Stage'],'#101820','#FFFFFF')
            a.arm_audio.assert_called_once_with(row,row['playback'])
            a.stop_media.assert_called_once_with()
            App.go_song(a,row,*a.slides[1],1,['Beamer','Stage'],'#101820','#FFFFFF')
            a.stop_media.assert_called_with(keep_audio=True)
            a.arm_audio.assert_called_once()
            a.windows['Stage'][1].text_slide.assert_called()
            self.assertEqual(a.windows['Stage'][1].text_slide.call_args.args[1],a.slides[1][1])
            App.go_song(a,song_row(),*a.slides[2],2,['Beamer','Stage'],'#101820','#FFFFFF')
            a.stop_media.assert_called_with()

    def test_gui_transport_buttons_keep_lyrics_visible(self):
        import tkinter as tk
        import app
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        a=None
        try:
            root.withdraw()
            with tempfile.TemporaryDirectory() as d:
                with patch.object(app,'HOME',Path(d)),patch.object(App,'data_home',Path(d)):
                    a=App(root)
                    row=song_row();track=audio_file(d);row['playback']=track
                    a.live.text_slide('Vers 1','Liedtext','#101820','#FFFFFF','Arial',48,'song','')
                    payload=a.live.payload
                    factory=Mock(side_effect=DummyAudio)
                    with patch('audio_output.AudioPlayback',factory):
                        a.rows=[row];a.refresh(0)
                        self.assertIs(a.audio_owner,row)
                        self.assertEqual(a.audio_controls.winfo_manager(),'pack')
                        self.assertEqual(a.audio_seekbar.winfo_manager(),'pack')
                        self.assertEqual(a.audio_meter.winfo_manager(),'pack')
                        self.assertFalse(hasattr(a,'audio_volume'))
                        from studio_ui import AudioSeekBar
                        self.assertIsInstance(a.audio_seekbar,AudioSeekBar)
                        self.assertAlmostEqual(a.audio_seekbar.duration,.5)
                        self.assertEqual(a.audio_toggle_button.text,'Start')
                        self.assertEqual(a.audio_loop_button.text,'Loop aus')
                        a.audio_loop_button.invoke()
                        self.assertTrue(a.audio_loop.get())
                        self.assertEqual(a.audio_loop_button.text,'Loop an')
                        a.seek_audio(.25)
                        a.audio_toggle_button.invoke()
                        self.assertIsNotNone(a.audio_session)
                        self.assertEqual(a.audio_toggle_button.text,'Pause')
                        self.assertEqual(a.audio_toggle_button.icon,'pause')
                        self.assertEqual(a.audio_session.position,.25)
                        a.audio_toggle_button.invoke()
                        self.assertTrue(a.audio_session.paused)
                        self.assertEqual(a.audio_toggle_button.text,'Weiter')
                        self.assertEqual(a.audio_toggle_button.icon,'play')
                        a.audio_loop_button.invoke()
                        self.assertFalse(a.audio_session.loop)
                        a.audio_toggle_button.invoke()
                        self.assertFalse(a.audio_session.paused)
                        a.audio_stop_button.invoke()
                        self.assertIsNone(a.audio_session)
                        self.assertEqual(a.audio_toggle_button.text,'Start')
                        self.assertEqual(a.live.payload,payload)
                        a.audio_toggle_button.invoke()
                        self.assertEqual(factory.call_count,2)
                    a.clear_audio()
                    self.assertEqual(a.audio_controls.winfo_manager(),'')
                    a.finish_close();a=None
        finally:
            if a is not None:a.finish_close()
            else:
                try:root.destroy()
                except tk.TclError:pass

    def test_selection_prepares_audio_without_start_and_keeps_running_track(self):
        with tempfile.TemporaryDirectory() as d:
            first=audio_file(d);second=audio_file(d,'Andere.wav')
            a=AudioHarness();factory=Mock(side_effect=DummyAudio)
            with patch('audio_output.AudioPlayback',factory):
                a.sync_audio_selection(first)
                factory.assert_not_called();self.assertIs(a.audio_owner,first)
                a.start_audio();session=a.audio_session
                a.sync_audio_selection(second)
                self.assertIs(a.audio_session,session);self.assertIs(a.audio_owner,first)
                a.stop_audio()
                self.assertTrue(session.closed);self.assertIs(a.audio_owner,second)
                factory.assert_called_once()

    def test_pcm_stream_writes_nonzero_samples_and_reports_device(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);scheduler=Scheduler();finished=Mock();progress=Mock()
            stream=Mock()
            @contextlib.contextmanager
            def backend(path):
                yield stream,iter([np.full((100,2),.5,dtype='float32')]),1000,'Test-Lautsprecher'
            session=AudioPlayback(scheduler,track,finished,progress,volume=.6,backend=backend)
            session.start();session.thread.join(2);scheduler.step()
            self.assertTrue(session.started)
            self.assertEqual(session.device,'Test-Lautsprecher')
            self.assertAlmostEqual(session.position,.1)
            self.assertAlmostEqual(session.peak,.3,places=5)
            self.assertEqual(sum(len(c.args[0]) for c in stream.write.call_args_list),100)
            self.assertTrue(all(np.allclose(c.args[0],.3) for c in stream.write.call_args_list))
            finished.assert_called_once_with(None)

    def test_missing_device_and_empty_file_are_errors_not_success(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d)
            @contextlib.contextmanager
            def failure(path):
                raise ValueError('Kein Audiogerät verfügbar')
                yield
            @contextlib.contextmanager
            def empty(path):
                yield Mock(),iter([]),1000,'Test'
            for backend,message in ((failure,'Kein Audiogerät'),(empty,'keine abspielbaren Samples')):
                scheduler=Scheduler();finished=Mock()
                session=AudioPlayback(scheduler,track,finished,backend=backend)
                session.start();session.thread.join(2);scheduler.step()
                self.assertIn(message,finished.call_args.args[0])
                self.assertFalse(session.started)

    def test_real_pyav_decode_to_portaudio_sink(self):
        import os,numpy as np
        try:import av
        except ImportError:
            if os.environ.get('GITHUB_ACTIONS')=='true':self.fail('PyAV missing from CI')
            self.skipTest('PyAV not installed')
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);path=Path(track['path'])
            samples=(np.sin(np.arange(4000)*2*np.pi*440/8000)*10000).astype('<i2')
            with wave.open(str(path),'wb') as out:
                out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000);out.writeframes(samples.tobytes())
            sink=Mock();sink.__enter__=Mock(return_value=sink);sink.__exit__=Mock(return_value=False)
            sd=Mock();sd.query_devices.return_value={'default_samplerate':48000,'max_output_channels':2,'name':'USB Audio'}
            sd.OutputStream.return_value=sink
            scheduler=Scheduler();finished=Mock()
            with patch('audio_output.audio_dependencies',return_value=(av,sd,np)):
                session=AudioPlayback(scheduler,track,finished)
                session.start();session.thread.join(5);scheduler.step()
            finished.assert_called_once_with(None)
            self.assertEqual(session.device,'USB Audio')
            self.assertGreater(session.position,.45)
            self.assertGreater(max(float(abs(c.args[0]).max()) for c in sink.write.call_args_list),.1)
            sd.OutputStream.assert_called_once_with(samplerate=48000,channels=2,dtype='float32',latency='low')

    def test_seek_before_start_and_time_display(self):
        from audio_playback_tools import meter_segments,format_audio_time
        from audio_output import audio_duration
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);a=AudioHarness()
            self.assertAlmostEqual(audio_duration(track),.5)
            a.arm_audio(track,track)
            a.audio_duration_seconds=185.
            a.seek_audio(65)
            a.audio_elapsed.set.assert_called_with('01:05 / 03:05')
            a.audio_remaining.set.assert_called_with('Rest 02:00')
            with patch('audio_output.AudioPlayback',side_effect=DummyAudio) as factory:
                a.start_audio()
                self.assertEqual(factory.call_args.kwargs['start_position'],65.)
                a.pause_audio()
                a.seek_audio(90)
                self.assertTrue(a.audio_session.paused)
                self.assertEqual(a.audio_session.position,90.)
                a.stop_audio()
                a.audio_elapsed.set.assert_called_with('00:00 / 03:05')
        self.assertEqual(format_audio_time(3661),'1:01:01')
        self.assertEqual(set(meter_segments(0)),{None})
        self.assertIn('#38AB79',meter_segments(.1))
        self.assertIn('#E4AA38',meter_segments(1))
        self.assertIn('#E05252',meter_segments(1))

    def test_pcm_seek_initial_position_exact_samples(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);scheduler=Scheduler();finished=Mock();stream=Mock()
            data=np.arange(100,dtype='float32').reshape(-1,1)/100
            @contextlib.contextmanager
            def backend(path):
                yield stream,iter([data[:35],data[35:]]),100,'Test'
            session=AudioPlayback(scheduler,track,finished,backend=backend,duration=1.,start_position=.44)
            session.start();session.thread.join(2);scheduler.step()
            self.assertFalse(session.thread.is_alive())
            np.testing.assert_array_equal(np.concatenate([c.args[0] for c in stream.write.call_args_list]),data[44:])
            finished.assert_called_once_with(None)
            self.assertAlmostEqual(session.position,1.)

    def test_seek_while_paused_coalesces_to_latest_and_preserves_pause(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);scheduler=Scheduler();finished=Mock()
            data=np.arange(100,dtype='float32').reshape(-1,1)/100
            first_write=threading.Event();release=threading.Event();second_open=threading.Event()
            streams=[]
            @contextlib.contextmanager
            def backend(path):
                stream=Mock();streams.append(stream)
                if len(streams)==1:
                    def wait_write(samples):
                        first_write.set();release.wait(2)
                    stream.write.side_effect=wait_write
                else:second_open.set()
                yield stream,iter([data]),100,'Test'
            session=AudioPlayback(scheduler,track,finished,backend=backend,duration=1.)
            try:
                session.start();self.assertTrue(first_write.wait(2))
                self.assertTrue(session.pause())
                self.assertTrue(session.seek(.25));self.assertTrue(session.seek(.6))
                release.set();self.assertTrue(second_open.wait(2))
                self.assertTrue(session.paused);self.assertAlmostEqual(session.position,.6)
                streams[0].abort.assert_called_once()
                streams[1].write.assert_not_called()
                self.assertFalse(session.pause())
                session.thread.join(2);scheduler.step()
                self.assertFalse(session.thread.is_alive())
                np.testing.assert_array_equal(np.concatenate([c.args[0] for c in streams[1].write.call_args_list]),data[60:])
                finished.assert_called_once_with(None)
            finally:release.set();session.close()
