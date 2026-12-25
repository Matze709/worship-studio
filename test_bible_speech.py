import hashlib
import io
from pathlib import Path
import queue
import runpy
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from app import BOOKS,bible
from bible_speech import ReferenceDetector,confirmed_reference
from speech_runtime import AudioDevice,AudioWindow,SpeechSession,SpeechCancelled,download_model,resample,MODEL_FILES,check_microphone_permission
from speech_bible_dialog import use_suggestion


class ReferenceTests(unittest.TestCase):
    def setUp(self):self.detector=ReferenceDetector(BOOKS)

    def detect(self,text):return [str(x) for x in self.detector.detect(text)]

    def test_spoken_german_and_multiple_passages(self):
        examples={
            'Wir lesen jetzt Johannes Kapitel drei, Vers sechzehn bis achtzehn.':['Johannes 3,16-18'],
            'Johannes Kapitel drei, Vers sechzehn bis Vers achtzehn.':['Johannes 3,16-18'],
            'Johannes 3,16-18. Psalm 23.':['Johannes 3,16-18','Psalm 23'],
            'Im ersten Brief an die Korinther 13, Vers 4 bis 7.':['1. Korinther 13,4-7'],
            'Römerbrief acht, achtundzwanzig.':['Römer 8,28'],
            'Dritter Johannesbrief Vers fünf.':['3. Johannes 1,5'],
            'Psalm einhundertneunzehn Vers einhundertsechsundsiebzig.':['Psalm 119,176'],
            'Das Evangelium nach Johannes Kapitel drei, die Verse 16 bis 18.':['Johannes 3,16-18'],
            '1.Johannes 4,8. 2. Könige 5,1.':['1. Johannes 4,8','2. Könige 5,1'],
            'Genesis 1,1. Matthäus 5,3–12.':['1. Mose 1,1','Matthäus 5,3-12'],
            'Johannes 3 16. Johannes 3,16.':['Johannes 3,16'],
        }
        for sample,expected in examples.items():
            with self.subTest(sample=sample):self.assertEqual(self.detect(sample),expected)

    def test_no_incomplete_or_invalid_references(self):
        for text in ['Johannes hat drei Kinder','Johannes Kapitel 3 Vers','Johannes 3,16 bis',
                     'Johannes 0,1','Psalm 153','Johannes 3,16-15','Johannes 3,9999','Johannes 3,0',
                     'Vers 17','Dreizehn Personen']:
            with self.subTest(text=text):self.assertEqual(self.detect(text),[])

    def test_near_correct_transcripts_and_spoken_number_variants(self):
        samples={
            'Johanes Kapitel drei und Vers sechzehn':['Johannes 3,16'],
            'Johaness 3,16':['Johannes 3,16'],
            'Erster Korinter 13,4 bis 7':['1. Korinther 13,4-7'],
            'zwei Korinther 5,17':['2. Korinther 5,17'],
            'Im ersten Buch Mose Kapitel 1 Vers 1':['1. Mose 1,1'],
            '1. Kor. 13,4':['1. Korinther 13,4'],
            'Matteus Kapitel fünf, die Verse drei bis zwölf':['Matthäus 5,3-12'],
            'Johannes Kapitel 3. und Vers 16':['Johannes 3,16'],
            'Römer 8 Vers acht und zwanzig':['Römer 8,28'],
            'Psalm ein hundert neunzehn Vers hundert sechs und siebzig':['Psalm 119,176'],
            'Johannes 3 Ferse 16':['Johannes 3,16'],
            'Wir treffen Markus drei Kinder':[],
            'Korinter 13,4':[],  # no first/second book specified
            'Johaness 3':[],  # fuzzy name without explicit citation structure
            'Johanes Kapitel drei und Vers':[],
            'Johannes 3,16 bis einschließlich':[],
        }
        for sample,expected in samples.items():
            with self.subTest(sample=sample):self.assertEqual(self.detect(sample),expected)

    def test_join_only_actual_overlapping_reference_context(self):
        from bible_speech import join_reference_context
        self.assertEqual(self.detect(join_reference_context('Wir lesen Johanes Kapitel drei','Kapitel drei, Vers sechzehn.')),['Johannes 3,16'])
        self.assertEqual(join_reference_context('Johannes drei','Vers sechzehn'),'Vers sechzehn')
        self.assertEqual(join_reference_context('Heute ist es schön und warm','und warm, Vers sechzehn'),'und warm, Vers sechzehn')

    def test_whisper_punctuation_and_spoken_citation_cues(self):
        for text,expected in {
            'Johann es 3 16':'Johannes 3,16',
            'Johannis Kapitel 3 im Vers 16':'Johannes 3,16',
            'Johannes im dritten Kapitel Vers sechzehn':'Johannes 3,16',
            'Johannes 3.16':'Johannes 3,16',
            'Johannes Kapitel drei und der Vers sechzehn':'Johannes 3,16',
            'Johannes 3, Vers Nummer 16':'Johannes 3,16',
            'Erster Korinterbrief 13,4':'1. Korinther 13,4',
            'Mathäus Kapitel 5 Vers 3':'Matthäus 5,3',
        }.items():
            with self.subTest(text=text):self.assertEqual(self.detect(text),[expected])
        self.assertEqual(self.detect('Johannes 3. 1. Mose 1,1'),['Johannes 3','1. Mose 1,1'])
        self.assertEqual(self.detect('Johannes 3, Vers Nummer'),[])

    def test_recent_context_recovers_split_citations_without_guessing_prose(self):
        for chunks,expected in [
            (['Johanes','Kapitel drei','Vers sechzehn'],'Johannes 3,16'),
            (['Johannes Kapitel','3','Vers','16'],'Johannes 3,16'),
            (['Johannes Kapitel 3 Vers','Vers 16'],'Johannes 3,16'),
            (['Johannes 3','3 Vers 16'],'Johannes 3,16'),
            (['Johannes 3','16'],'Johannes 3,16'),
            (['Johannes','3 16'],'Johannes 3,16'),
            (['Johannes 3,16 bis','18'],'Johannes 3,16-18'),
            (['Johannes 3','Römer 8,28'],'Römer 8,28'),
        ]:
            with self.subTest(chunks=chunks):
                context=''
                for chunk in chunks:context=self.detector.extend_context(context,chunk)
                self.assertEqual(self.detect(context),[expected])
        for before,after in [('Markus war gestern','Vers 16'),('Wir sehen Markus','3 Kinder'),
                             ('Johannes 3,16','Vers 17'),('Johannes 3','3'),('Korinther','Kapitel 13 Vers 4')]:
            with self.subTest(before=before,after=after):
                self.assertEqual(self.detect(self.detector.extend_context(before,after)),[])

    def test_confirmed_reference_and_safe_routing(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.execute('INSERT INTO verses VALUES(?,?,?,?,?)',('TEST',43,3,16,'Testtext'))
        try:
            a=Mock();a.db=db;a.rows=[];a.resolve_bible.side_effect=lambda ref:bible(db,ref,'TEST')
            a.append.side_effect=lambda row:a.rows.append(row)
            a.idx.side_effect=lambda:len(a.rows)-1
            a.slides=[('Test','Text')];a.parts.curselection.return_value=(0,)
            self.assertTrue(use_suggestion(a,'Johannes 3,16','TEST'))
            a.go.assert_not_called();self.assertEqual(a.rows[0]['reference'],'Johannes 3,16 (TEST)')
            self.assertTrue(use_suggestion(a,'Johannes 3,16','TEST',True));a.go.assert_called_once()
            a.idx.side_effect=None;a.idx.return_value=0
            self.assertFalse(use_suggestion(a,'Johannes 3,16','TEST',True));a.go.assert_called_once()
            count=len(a.rows)
            with self.assertRaises(ValueError):use_suggestion(a,'Johannes 3,99','TEST',True)
            with self.assertRaises(ValueError):use_suggestion(a,'Johannes 3,16','NOT INSTALLED',True)
            self.assertEqual(len(a.rows),count);a.go.assert_called_once()
        finally:db.close()


class BootstrapTests(unittest.TestCase):
    def test_worker_freeze_support_runs_before_gui(self):
        # Simulate the PyInstaller runtime hook diverting a spawned worker.
        # Its SystemExit must be reached before any Tk initialization/import.
        import builtins
        real_import=builtins.__import__
        def guard(name,*args,**kwargs):
            if name=='tkinter':self.fail('Tk was imported before worker dispatch')
            return real_import(name,*args,**kwargs)
        with patch('multiprocessing.freeze_support',side_effect=SystemExit(0)) as freeze,patch('builtins.__import__',side_effect=guard):
            with self.assertRaises(SystemExit) as result:
                runpy.run_path(str(Path(__file__).with_name('app.py')),run_name='__main__')
            self.assertEqual(result.exception.code,0);freeze.assert_called_once()


class PermissionTests(unittest.TestCase):
    def test_macos_authorized_denied_and_request(self):
        camera=Mock();framework=SimpleNamespace(AVCaptureDevice=camera,AVMediaTypeAudio='audio',
                                              AVAuthorizationStatusAuthorized=3,AVAuthorizationStatusNotDetermined=0)
        with patch('speech_runtime.sys.platform','darwin'),patch.dict(sys.modules,{'AVFoundation':framework}):
            stop=threading.Event();status=Mock()
            camera.authorizationStatusForMediaType_.return_value=3
            check_microphone_permission(stop,status)
            camera.requestAccessForMediaType_completionHandler_.assert_not_called()
            camera.authorizationStatusForMediaType_.return_value=2
            with self.assertRaisesRegex(PermissionError,'Datenschutz'):check_microphone_permission(stop,status)
            camera.authorizationStatusForMediaType_.return_value=0
            camera.requestAccessForMediaType_completionHandler_.side_effect=lambda media,cb:cb(True)
            check_microphone_permission(stop,status);status.assert_called_once()
            camera.requestAccessForMediaType_completionHandler_.side_effect=lambda media,cb:cb(False)
            with self.assertRaises(PermissionError):check_microphone_permission(stop,status)
            camera.requestAccessForMediaType_completionHandler_.side_effect=lambda media,cb:stop.set()
            with self.assertRaises(SpeechCancelled):check_microphone_permission(stop,status)


class AudioTests(unittest.TestCase):
    def setUp(self):
        # Hardware and OS permissions are simulated, including on CI macOS.
        permission=patch('speech_runtime.check_microphone_permission')
        self.permission=permission.start();self.addCleanup(permission.stop)

    def test_meter_for_selected_input_and_stale_audio(self):
        import numpy as np
        ring=AudioWindow(10)
        self.assertIsNone(ring.meter())
        ring.append(np.zeros(10,dtype=np.float32));self.assertEqual(ring.meter(),-60)
        ring.append(np.ones(10,dtype=np.float32)*.1);self.assertAlmostEqual(ring.meter(),-20,places=4)
        with patch('speech_runtime.time.monotonic',return_value=ring.updated_at+2):self.assertIsNone(ring.meter())

    def test_window_is_bounded_and_resampling_is_mono(self):
        import numpy as np
        ring=AudioWindow(10,seconds=9)
        ring.append(np.arange(45,dtype=np.float32))
        end,data=ring.snapshot(0);self.assertEqual(end,45);self.assertEqual(len(data),45)
        self.assertIsNone(ring.snapshot(end))
        ring.append(np.arange(45,180,dtype=np.float32))
        end,data=ring.snapshot(end)
        np.testing.assert_array_equal(data,np.arange(90,180,dtype=np.float32))
        ring.append(np.arange(10,dtype=np.float32),discontinuity=True)
        self.assertIsNone(ring.snapshot(end))
        signal=np.ones(48000,dtype=np.float32)*.2
        output=resample(signal,48000)
        self.assertEqual(output.shape,(16000,))
        self.assertEqual(output.dtype,np.float32)
        self.assertAlmostEqual(float(output[100]),.2)

    def test_bible_window_starts_earlier_and_reuses_only_needed_overlap(self):
        import numpy as np
        from speech_runtime import BIBLE_MIN_SECONDS,BIBLE_HOP_SECONDS,BIBLE_OVERLAP_SECONDS
        ring=AudioWindow(10)
        def snapshot(end):return ring.snapshot(end,BIBLE_MIN_SECONDS,BIBLE_HOP_SECONDS,BIBLE_OVERLAP_SECONDS)
        ring.append(np.arange(19,dtype=np.float32));self.assertIsNone(snapshot(0))
        ring.append(np.arange(19,20,dtype=np.float32));end,data=snapshot(0)
        self.assertEqual((end,len(data)),(20,20))
        ring.append(np.arange(20,100,dtype=np.float32));end,data=snapshot(end)
        self.assertEqual((end,len(data)),(100,90))  # lagged decode still bounded
        ring.append(np.arange(100,114,dtype=np.float32));self.assertIsNone(snapshot(end))
        ring.append(np.arange(114,115,dtype=np.float32));end,data=snapshot(end)
        self.assertEqual((end,len(data)),(115,60));np.testing.assert_array_equal(data,np.arange(55,115,dtype=np.float32))

    def make_audio_backend(self,closed,samples_count=64000):
        import numpy as np
        info={'name':'Test mic','hostapi':0,'max_input_channels':2,'default_samplerate':48000}
        class Stream:
            active=True
            def __init__(self,**kw):self.kw=kw
            def __enter__(self):
                samples=np.ones((samples_count,self.kw['channels']),dtype=np.float32)*.05
                self.kw['callback'](samples,len(samples),None,SimpleNamespace(input_overflow=False));return self
            def __exit__(self,*args):closed.set()
        return SimpleNamespace(query_devices=lambda *args:info,check_input_settings=lambda **kw:None,InputStream=Stream)

    def test_mock_audio_and_model_emit_transcript_and_references(self):
        closed=threading.Event();device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        model=Mock();model.transcribe.return_value=([SimpleNamespace(text='Johannes Kapitel drei Vers sechzehn')],None)
        session=SpeechSession('test',device,2,ReferenceDetector(BOOKS),model_factory=lambda path:model)
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed,32000)}):
            session.start()
            emitted=[];deadline=time.monotonic()+3
            try:
                while time.monotonic()<deadline:
                    kind,value=session.events.get(timeout=1);emitted.append((kind,value))
                    if kind=='reference':break
                self.assertIn(('reference','Johannes 3,16'),emitted)
                self.assertIn(('transcript','Johannes Kapitel drei Vers sechzehn'),emitted)
                self.assertTrue(any(k=='status' and 'geladen' in v for k,v in emitted))
                self.assertAlmostEqual(session.meter(),-26.02,places=1)
                self.assertEqual(model.transcribe.call_args.kwargs['language'],'de')
                self.assertTrue(model.transcribe.call_args.kwargs['vad_filter'])
                self.assertEqual(len(model.transcribe.call_args.args[0]),32000)
                self.assertEqual(model.transcribe.call_args.kwargs['vad_parameters']['min_silence_duration_ms'],400)
            finally:session.stop();session.thread.join(3)
        self.assertTrue(closed.is_set());self.assertFalse(session.thread.is_alive())

    def test_live_worker_retains_citation_context_across_three_windows(self):
        import numpy as np
        device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        model=Mock()
        texts=['Johanes','Kapitel drei','Vers sechzehn']
        model.transcribe.side_effect=[([SimpleNamespace(text=t)],None) for t in texts]
        session=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=lambda path:model)
        windows=iter([(48000*(i+2),np.ones(96000,dtype=np.float32)*.05) for i in range(3)])
        def capture():
            session.rate=48000
            session.buffer=SimpleNamespace(snapshot=lambda *args,**kw:next(windows,None))
            session.capture_ready.set()
        with patch.object(session,'_capture',side_effect=capture):
            session.start();events=[]
            try:
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    event=session.events.get(timeout=1);events.append(event)
                    if event==('reference','Johannes 3,16'):break
                self.assertIn(('reference','Johannes 3,16'),events)
                self.assertEqual([v for k,v in events if k=='transcript'],texts)
            finally:session.stop();session.thread.join(3)

    def test_song_runtime_emits_timestamped_observation_from_short_window(self):
        from song_follow import SongTranscriptDetector
        closed=threading.Event();device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        model=Mock();model.transcribe.return_value=([SimpleNamespace(text='alpha beta gamma',words=[
            SimpleNamespace(word='alpha',start=.2,end=.5),SimpleNamespace(word='beta',start=.6,end=.9),
            SimpleNamespace(word='gamma',start=1.0,end=1.3)])],None)
        session=SpeechSession('test',device,1,SongTranscriptDetector(),model_factory=lambda path:model)
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed,40000)}):
            session.start();events=[]
            try:
                while True:
                    kind,value=session.events.get(timeout=2);events.append((kind,value))
                    if kind=='song-observation':break
                self.assertEqual(value.text,'alpha beta gamma');self.assertEqual(len(value.timing),3)
                self.assertAlmostEqual(value.audio_end-value.timing[-1].end,1.2,places=4)
                self.assertTrue(model.transcribe.call_args.kwargs['word_timestamps'])
                self.assertEqual(len(model.transcribe.call_args.args[0]),40000)
                self.assertFalse(any(k=='reference' for k,v in events))
            finally:session.stop();session.thread.join(3)
        self.assertTrue(closed.is_set())

    def test_stopping_closes_input_even_during_slow_decode(self):
        closed=threading.Event();decoding=threading.Event();release=threading.Event()
        device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        model=Mock()
        def decode(*args,**kwargs):
            decoding.set();release.wait(3)
            return [SimpleNamespace(text='Johannes 3,16')],None
        model.transcribe.side_effect=decode
        session=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=lambda path:model)
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed)}):
            session.start()
            try:
                self.assertTrue(decoding.wait(2));session.stop()
                self.assertTrue(closed.wait(1.5))
            finally:session.stop();release.set();session.thread.join(3)
        events=[]
        while True:
            try:events.append(session.events.get_nowait())
            except queue.Empty:break
        self.assertFalse(any(k in ('reference','transcript') for k,v in events))
        self.assertIsNone(session.meter())

    def test_stop_during_model_load_and_restart(self):
        closed=threading.Event();loading=threading.Event();release=threading.Event()
        device=AudioDevice(0,'Test mic',0,'Test',2,48000);model=Mock()
        def load(path):loading.set();release.wait(3);return model
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed)}):
            session=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=load)
            session.start()
            try:
                self.assertTrue(loading.wait(2));self.assertIsNotNone(session.meter())
                session.stop();self.assertTrue(closed.wait(1.5))
            finally:session.stop();release.set();session.thread.join(3)
            model.transcribe.assert_not_called();self.assertFalse(session.thread.is_alive())
            new=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=lambda path:model)
            model.transcribe.return_value=([SimpleNamespace(text='Psalm 23')],None)
            new.start()
            try:
                while True:
                    kind,value=new.events.get(timeout=2)
                    if kind=='reference':break
                self.assertEqual(value,'Psalm 23')
            finally:new.stop();new.thread.join(3)

    def test_permission_error_does_not_load_model(self):
        self.permission.side_effect=PermissionError('Mikrofonzugriff verweigert')
        factory=Mock();device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        session=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=factory)
        session.start();session.thread.join(3)
        self.assertFalse(session.thread.is_alive());factory.assert_not_called()
        events=[]
        while not session.events.empty():events.append(session.events.get_nowait())
        self.assertIn(('error','Audioquelle nicht verfügbar: Mikrofonzugriff verweigert'),events)
        self.assertIn(('done',None),events)

    def test_model_error_closes_microphone(self):
        closed=threading.Event();device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        factory=Mock(side_effect=RuntimeError('test error'))
        session=SpeechSession('test',device,1,ReferenceDetector(BOOKS),model_factory=factory)
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed)}):
            session.start();session.thread.join(3)
        self.assertTrue(closed.is_set());self.assertFalse(session.thread.is_alive())
        events=[]
        while not session.events.empty():events.append(session.events.get_nowait())
        self.assertTrue(any(k=='error' and 'Whisper-Sprachmodell' in v and 'test error' in v for k,v in events))


class ModelTests(unittest.TestCase):
    class Response(io.BytesIO):
        def __init__(self,value,url):super().__init__(value);self.url=url;self.headers={'Content-Length':str(len(value))}
        def geturl(self):return self.url

    def test_download_is_atomic_bounded_and_verified(self):
        payloads={name:('data-'+name).encode() for name in MODEL_FILES}
        def opener(request,timeout):return self.Response(payloads[request.full_url.rsplit('/',1)[1]],request.full_url)
        api=Mock();api.open.side_effect=opener
        ready=lambda path:all((Path(path)/name).is_file() for name in MODEL_FILES)
        digest=hashlib.sha256(payloads['model.bin']).hexdigest()
        with tempfile.TemporaryDirectory() as d,patch('speech_runtime.model_ready',side_effect=ready),patch('speech_runtime.MODEL_SHA256',digest):
            destination=Path(d)/'model'
            download_model(destination,threading.Event(),Mock(),api)
            self.assertTrue(ready(destination));self.assertEqual(api.open.call_count,4)
            self.assertEqual((destination/'model.bin').read_bytes(),payloads['model.bin'])
            with patch('speech_runtime.MODEL_LIMIT',5):
                with self.assertRaises(ValueError):download_model(Path(d)/'too-big',threading.Event(),Mock(),api)
            self.assertFalse((Path(d)/'too-big').exists())
            with patch('speech_runtime.MODEL_SHA256','wrong'):
                with self.assertRaises(ValueError):download_model(Path(d)/'wrong',threading.Event(),Mock(),api)
            self.assertFalse((Path(d)/'wrong').exists())
            stop=threading.Event();stop.set();api.reset_mock()
            with self.assertRaises(SpeechCancelled):download_model(Path(d)/'cancelled',stop,Mock(),api)
            api.open.assert_not_called()
            self.assertEqual([x.name for x in Path(d).iterdir()],['model'])

    def test_reject_unapproved_model_host(self):
        api=Mock();api.open.return_value=self.Response(b'test','https://unrelated.example/model.bin')
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'Downloadziel'):
                download_model(Path(d)/'model',threading.Event(),Mock(),api)
            self.assertEqual(list(Path(d).iterdir()),[])


class DialogTests(unittest.TestCase):
    def test_poll_updates_text_and_suggestion_without_live_actions(self):
        from speech_bible_dialog import SpeechBibleDialog
        dialog=SpeechBibleDialog.__new__(SpeechBibleDialog)
        dialog.closed=False;dialog.events=queue.SimpleQueue();dialog.session_error=False
        dialog.recent_sentences=[];dialog.latest_reference='';dialog.lyrics=False
        dialog.session=SimpleNamespace(events=queue.SimpleQueue(),stop_event=threading.Event())
        dialog.status=Mock();dialog.set_transcript=Mock();dialog.add_reference=Mock()
        dialog.update_meter=Mock();dialog.update_controls=Mock();dialog.window=Mock();dialog.app=Mock();dialog.app.inline_speech_requested=False
        dialog.session.events.put(('transcript','Johannes Kapitel drei Vers sechzehn'))
        dialog.session.events.put(('reference','Johannes 3,16'))
        dialog.poll()
        dialog.set_transcript.assert_called_once_with('Johannes Kapitel drei Vers sechzehn')
        self.assertEqual(dialog.recent_sentences,['Johannes Kapitel drei Vers sechzehn'])
        dialog.add_reference.assert_called_once_with('Johannes 3,16')
        dialog.app.append.assert_not_called();dialog.app.go.assert_not_called()
        dialog.session.stop_event.set()
        dialog.session.events.put(('transcript','Stale text'))
        dialog.session.events.put(('reference','Psalm 23'))
        dialog.session.events.put(('error','Test microphone error'))
        dialog.session.events.put(('done',None))
        dialog.poll()
        dialog.status.set.assert_called_once_with('Test microphone error')
        dialog.set_transcript.assert_called_with('');dialog.add_reference.assert_called_once()


    def test_latest_valid_reference_refines_chapter_and_keeps_manual_input(self):
        from speech_bible_dialog import SpeechBibleDialog
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)', [('TEST',43,3,n,'Testtext') for n in (16,17)])
        try:
            dialog=SpeechBibleDialog.__new__(SpeechBibleDialog);dialog.app=Mock();dialog.app.db=db
            dialog.app.resolve_bible.side_effect=lambda ref:bible(db,ref,'TEST')
            dialog.version=Mock();dialog.version.get.return_value='TEST';dialog.status=Mock()
            dialog.reference=SimpleNamespace(value='');dialog.reference.get=lambda:dialog.reference.value
            dialog.reference.set=lambda value:setattr(dialog.reference,'value',value)
            dialog.tree=Mock();dialog.history={};dialog.counter=0;dialog.last_seen={};dialog.latest_reference=''
            dialog.add_reference('Johannes 3,98');self.assertEqual(dialog.reference.get(),'')
            self.assertIn('Johannes 3,98',dialog.history.values())
            dialog.add_reference('Johannes 3');self.assertEqual(dialog.reference.get(),'Johannes 3')
            dialog.add_reference('Johannes 3,16');self.assertEqual(dialog.latest_reference,'Johannes 3,16');self.assertEqual(dialog.reference.get(),'Johannes 3,16')
            dialog.add_reference('Johannes 3');self.assertEqual(dialog.latest_reference,'Johannes 3,16')
            dialog.add_reference('Johannes 3,99');self.assertEqual(dialog.latest_reference,'Johannes 3,16')
            self.assertIn('nicht verfügbar',dialog.status.set.call_args.args[0])
            self.assertIn('Johannes 3,99',dialog.history.values())
            self.assertIn('nicht verfügbar',dialog.tree.insert.call_args.kwargs['values'][0])
            dialog.reference.set('Manuelle Eingabe');dialog.add_reference('Johannes 3,17')
            self.assertEqual(dialog.latest_reference,'Johannes 3,17');self.assertEqual(dialog.reference.get(),'Manuelle Eingabe')
            dialog.app.go.assert_not_called();dialog.app.append.assert_not_called()
        finally:db.close()

    def test_native_suggestions_do_not_change_live_without_click(self):
        import tkinter as tk
        from workspace_style import palette
        from speech_bible_dialog import SpeechBibleDialog
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.execute('INSERT INTO verses VALUES(?,?,?,?,?)',('TEST',43,3,16,'Testvers'))
        try:
            with tempfile.TemporaryDirectory() as d,patch('speech_bible_dialog.audio_devices',return_value=([], -1)):
                a=Mock();a.r=root;a.data_home=Path(d);a.db=db;a.ui_palette=palette('light');a.bible_books=BOOKS
                a.version.get.return_value='TEST';a.dialog_window.side_effect=lambda *args:tk.Toplevel(root)
                a.resolve_bible.side_effect=lambda ref:bible(db,ref,'TEST')
                from tkinter import ttk
                host=ttk.Frame(root);host.pack(fill='both',expand=True)
                a.idx.return_value=None
                dialog=SpeechBibleDialog(a,parent=host)
                self.assertIs(dialog.window.winfo_toplevel(),root)
                a.dialog_window.assert_not_called()
                dialog.set_transcript('Johannes Kapitel drei Vers sechzehn')
                self.assertIn('Johannes Kapitel drei',dialog.transcript.get('1.0','end'))
                dialog.add_reference('Johannes 3,16')
                self.assertEqual(dialog.reference.get(),'Johannes 3,16')
                self.assertIn('Testvers',dialog.preview.get('1.0','end'))
                dialog.add_reference('Johannes 3,16');self.assertEqual(len(dialog.tree.get_children()),1)
                a.append.assert_not_called();a.go.assert_not_called()
                dialog.apply(False);a.append.assert_called_once();a.go.assert_not_called()
                dialog.close();self.assertTrue(dialog.closed)
        finally:db.close();root.destroy()
