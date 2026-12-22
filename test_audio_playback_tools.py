"""Audio routing, song association, transport independence and portable plans."""
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch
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
        for key in ('audio_title','audio_status','audio_controls','audio_start_button','audio_pause_button','audio_stop_button','status','live','parts','audio_volume','audio_loop'):
            setattr(self,key,Mock())
        self.audio_volume.get.return_value=.7;self.audio_loop.get.return_value=False
        self.media_playback=None
    stop_media=App.stop_media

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

    def test_bad_audio_does_not_change_plan(self):
        song=song_row();bad={'kind':'media','media_type':'video','path':'bad.mp4'}
        rows=[song,bad]
        with self.assertRaises(ValueError):associate_playback(rows,song,bad,bad)
        self.assertEqual(rows,[song,bad]);self.assertNotIn('playback',song)

    def test_audio_transport_never_changes_visual_output_and_can_restart(self):
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);row=song_row();row['playback']=track
            a=AudioHarness();factory=Mock()
            factory.return_value.get_frame.return_value=(None,.02)
            with patch('media_playback.player_factory',return_value=factory):
                a.arm_audio(row,track);factory.assert_not_called()
                a.start_audio();first=a.audio_session
                a.start_audio();self.assertIs(a.audio_session,first);factory.assert_called_once()
                a.pause_audio();self.assertTrue(first.paused)
                a.pause_audio();self.assertFalse(first.paused)
                a.set_audio_volume(.4);factory.return_value.set_volume.assert_called_with(.4)
                a.stop_media(keep_audio=True);self.assertIs(a.audio_session,first)
                a.stop_audio();self.assertIsNone(a.audio_session);self.assertFalse(a.r.pending)
                self.assertIs(a.audio_owner,row)
                a.start_audio();self.assertEqual(factory.call_count,2)
                factory.return_value.get_frame.return_value=(None,'eof')
                a.r.step();self.assertIsNone(a.audio_session)
                a.audio_status.set.assert_called_with('Beendet')
                a.stop_media();self.assertIsNone(a.audio_owner)
            a.live.assert_not_called();a.parts.assert_not_called()

    def test_standalone_audio_no_output_and_no_restart_when_live_clicked_again(self):
        with tempfile.TemporaryDirectory() as d:
            track=audio_file(d);a=AudioHarness();factory=Mock()
            with patch('media_playback.player_factory',return_value=factory):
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
                    factory=Mock();factory.return_value.get_frame.return_value=(None,.02)
                    with patch('media_playback.player_factory',return_value=factory):
                        a.arm_audio(row,track)
                        self.assertEqual(a.audio_controls.winfo_manager(),'pack')
                        a.audio_start_button.invoke()
                        self.assertIsNotNone(a.audio_session)
                        a.audio_pause_button.invoke()
                        self.assertTrue(a.audio_session.paused)
                        a.audio_pause_button.invoke()
                        self.assertFalse(a.audio_session.paused)
                        a.audio_stop_button.invoke()
                        self.assertIsNone(a.audio_session)
                        self.assertEqual(a.live.payload,payload)
                        a.audio_start_button.invoke()
                        self.assertEqual(factory.call_count,2)
                    a.clear_audio()
                    self.assertEqual(a.audio_controls.winfo_manager(),'')
                    a.finish_close();a=None
        finally:
            if a is not None:a.finish_close()
            else:
                try:root.destroy()
                except tk.TclError:pass
