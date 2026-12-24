"""Synthetic text and timestamp tests; no recording, audio model, or live output required."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import threading
from song_follow import SongFollower,SongObservation,TimedWord,FollowResult,match_tail,words,line_word_ranges

SLIDES=(('A','alpha beta gamma delta epsilon zeta eta theta'),('B','eins zwei drei vier fünf sechs'),('C','rot gelb blau schwarz weiss grau'))


def observation(text,start=1.0,pace=.4,audio_end=None):
    timing=tuple(TimedWord(word,start+i*pace,start+(i+1)*pace) for i,word in enumerate(text.split()))
    return SongObservation(text,audio_end if audio_end is not None else (timing[-1].end+.1 if timing else start),timing)


class FollowerTests(unittest.TestCase):
    def test_follow_and_prepare_before_last_word_when_latency_and_pace_agree(self):
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation('alpha beta gamma');first=f.observe(a,a.audio_end+.1)
        self.assertEqual((first.position,first.total,first.next_index),(3,8,1));self.assertIsNone(first.suggested)
        b=observation('alpha beta gamma delta epsilon zeta eta')
        result=f.observe(b,b.audio_end+.2)
        self.assertEqual(result.position,7);self.assertEqual(result.suggested,1);self.assertTrue(result.automatic)

    def test_wait_if_last_word_not_due_and_hold_final_slide(self):
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation('alpha beta gamma',pace=1.)
        f.observe(a,a.audio_end)
        b=observation('alpha beta gamma delta epsilon zeta eta',pace=1.)
        result=f.observe(b,b.audio_end)
        self.assertEqual(result.position,7);self.assertIsNone(result.suggested)
        c=observation('alpha beta gamma delta epsilon zeta eta theta',pace=1.)
        self.assertTrue(f.observe(c,c.audio_end).automatic)
        f.reset(SLIDES,2,0)
        final=observation(SLIDES[2][1]);r=f.observe(final,final.audio_end)
        self.assertEqual(r.position,6);self.assertIsNone(r.suggested);self.assertFalse(r.automatic)

    def test_ambiguity_repetition_and_out_of_order(self):
        repeated=words('alpha beta gamma alpha beta gamma')
        self.assertTrue(match_tail(words('alpha beta gamma'),repeated).ambiguous)
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation(SLIDES[2][1]);r=f.observe(a,a.audio_end)
        self.assertEqual(r.suggested,2);self.assertFalse(r.automatic)
        f.reset((SLIDES[0],SLIDES[1],SLIDES[2],SLIDES[2]),0,0)
        r=f.observe(a,a.audio_end);self.assertIsNone(r.suggested)
        f.reset((SLIDES[0],SLIDES[0]),0,0)
        a=observation('alpha beta gamma');r=f.observe(a,a.audio_end)
        self.assertEqual(r.position,3);self.assertIsNone(r.suggested)

    def test_current_slide_repeat_resets_confirmed_position(self):
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation('alpha beta gamma delta epsilon zeta');r=f.observe(a,a.audio_end)
        self.assertEqual(r.position,6)
        b=observation('alpha beta gamma',start=5);r=f.observe(b,b.audio_end)
        self.assertEqual(r.position,3);self.assertFalse(r.automatic);self.assertIn('Wiederholung',r.message)

    def test_next_slide_needs_fresh_independent_evidence(self):
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation('eins zwei drei');r=f.observe(a,a.audio_end)
        self.assertEqual(r.suggested,1);self.assertFalse(r.automatic)
        r=f.observe(a,a.audio_end+.2);self.assertFalse(r.automatic)
        b=observation('eins zwei drei vier fünf');r=f.observe(b,b.audio_end)
        self.assertTrue(r.automatic);self.assertEqual(r.suggested,1)

    def test_stale_audio_no_timestamps_and_manual_slide_changes_are_safe(self):
        f=SongFollower();f.reset(SLIDES,0,0)
        a=observation(SLIDES[0][1]);r=f.observe(a,a.audio_end+8)
        self.assertFalse(r.automatic);self.assertIsNone(r.suggested)
        f.reset(SLIDES,0,0);r=f.observe(SongObservation(SLIDES[0][1],4),4)
        self.assertEqual(r.position,8);self.assertFalse(r.automatic)
        f.reset((SLIDES[0],SLIDES[0]),1,a.audio_end+.2)
        r=f.observe(a,a.audio_end+.3);self.assertEqual(r.position,0);self.assertFalse(r.automatic)
        f.reset(SLIDES,0,0);a=observation('irrelevant random material');r=f.observe(a,a.audio_end)
        self.assertEqual(r.position,0);self.assertIsNone(r.suggested)

    def test_line_word_mapping_wrap_and_long_token(self):
        self.assertEqual(line_word_ranges('Alpha beta\nGamma delta',['Alpha','beta','Gamma delta']),[(0,1),(1,2),(2,4)])
        self.assertEqual(line_word_ranges('abcdefghij delta',['abcde','fghij','delta']),[(0,1),(0,1),(1,2)])


class IntegrationTests(unittest.TestCase):
    def test_dialog_modes_context_checks_and_manual_override(self):
        from speech_bible_dialog import SpeechBibleDialog
        row={'kind':'song'};a=Mock();a.idx.return_value=0;a.rows=[row];a.slides=list(SLIDES)
        a.song_live_ids=['Beamer'];a.outputs_released=False;a.close_pending=False;a.parts.live_row=row
        a.parts.live_index=0;a.parts.curselection.return_value=(0,)
        dialog=SpeechBibleDialog.__new__(SpeechBibleDialog);dialog.app=a;dialog.lyrics=True
        dialog.session=SimpleNamespace(stop_event=threading.Event());dialog.mode=Mock();dialog.sensitivity=Mock();dialog.sensitivity.get.return_value=.85
        dialog.suggestion=Mock();dialog.pending=None;dialog.last_context=None;dialog.follower=SongFollower()
        for mode in ('Manuell','KI-Assistent','Vollautomatik'):
            dialog.mode.get.return_value=mode;dialog.pending=None;dialog.last_context=None;a.go.reset_mock()
            with patch('speech_bible_dialog.time.monotonic',return_value=0):dialog.sync_song_context()
            a.parts.curselection.return_value=(0,);a.parts.live_index=0
            obs=observation(SLIDES[0][1])
            with patch('speech_bible_dialog.time.monotonic',return_value=obs.audio_end):dialog.match_song(obs)
            if mode=='Vollautomatik':a.go.assert_called_once()
            else:a.go.assert_not_called()
            if mode=='Manuell':self.assertIsNone(dialog.pending)
            if mode=='KI-Assistent':
                self.assertIsNotNone(dialog.pending)
                a.parts.curselection.return_value=(2,)
                with patch('speech_bible_dialog.time.monotonic',return_value=obs.audio_end+.1):dialog.apply_song()
                a.go.assert_not_called();a.parts.curselection.return_value=(0,)
        a.parts.set_song_tracking.assert_called();a.outputs_released=True;self.assertIsNone(dialog.song_context())

    def test_canvas_overlay_uses_only_operator_canvas(self):
        from slide_browser import SlideBrowser
        class Browser:
            tracking_result=SlideBrowser.tracking_result
            refresh_song_tracking=SlideBrowser.refresh_song_tracking
            dim_lyric=staticmethod(SlideBrowser.dim_lyric)
        browser=Browser();row={'kind':'song'};browser.app=SimpleNamespace(idx=lambda:0,rows=[row])
        browser.canvas=Mock();browser.canvas.winfo_exists.return_value=True;browser.canvas.type.return_value='text';browser.canvas.bbox.return_value=(20,30,70,44)
        browser.meta_font=Mock();browser.meta_font.measure.side_effect=lambda t:len(t)*6
        browser.mode='grid';browser.live_row=row;browser.live_index=0;browser.curselection=lambda:(0,)
        browser.song_line_items={0:[(11,0,2,'#FFFFFF','#000000'),(12,2,4,'#FFFFFF','#000000'),(13,4,6,'#FFFFFF','#000000')]}
        browser.song_marked=[];browser.tile_markers={0:(0,12,12,150,110,152,'A','#123456','slide-0',True,True),1:(0,174,12,150,110,152,'B','#123456','slide-1',False,False)}
        browser.song_tracking=(row,0,FollowResult(3,6,1.,1))
        browser.refresh_song_tracking()
        browser.canvas.itemconfigure.assert_any_call(11,fill=browser.dim_lyric('#FFFFFF','#000000'))
        browser.canvas.itemconfigure.assert_any_call(12,fill='#FFFFFF')
        browser.canvas.tag_lower.assert_called_once()
        browser.canvas.create_text.assert_called_once();self.assertEqual(browser.canvas.create_text.call_args.kwargs['text'],'ALS NÄCHSTES')
        browser.song_tracking=None;browser.canvas.reset_mock();browser.refresh_song_tracking()
        browser.canvas.itemconfigure.assert_any_call(11,fill='#FFFFFF');browser.canvas.delete.assert_called_once_with('song-follow-overlay')
        browser.canvas.create_rectangle.assert_not_called()
