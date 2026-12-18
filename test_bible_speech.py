import hashlib
import io
from pathlib import Path
import queue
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
from speech_runtime import AudioDevice,AudioWindow,SpeechSession,SpeechCancelled,download_model,resample,MODEL_FILES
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


class AudioTests(unittest.TestCase):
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

    def make_audio_backend(self,closed):
        import numpy as np
        info={'name':'Test mic','hostapi':0,'max_input_channels':2,'default_samplerate':48000}
        class Stream:
            active=True
            def __init__(self,**kw):self.kw=kw
            def __enter__(self):
                samples=np.ones((64000,self.kw['channels']),dtype=np.float32)*.05
                self.kw['callback'](samples,len(samples),None,SimpleNamespace(input_overflow=False));return self
            def __exit__(self,*args):closed.set()
        return SimpleNamespace(query_devices=lambda *args:info,check_input_settings=lambda **kw:None,InputStream=Stream)

    def test_mock_audio_and_model_emit_only_references(self):
        closed=threading.Event();device=AudioDevice(0,'Test mic',0,'Test',2,48000)
        model=Mock();model.transcribe.return_value=([SimpleNamespace(text='Johannes Kapitel drei Vers sechzehn')],None)
        session=SpeechSession('test',device,2,ReferenceDetector(BOOKS),model_factory=lambda path:model)
        with patch.dict(sys.modules,{'sounddevice':self.make_audio_backend(closed)}):
            session.start()
            emitted=[];deadline=time.monotonic()+3
            try:
                while time.monotonic()<deadline:
                    kind,value=session.events.get(timeout=1);emitted.append((kind,value))
                    if kind=='reference':break
                self.assertIn(('reference','Johannes 3,16'),emitted)
                self.assertEqual(model.transcribe.call_args.kwargs['language'],'de')
                self.assertTrue(model.transcribe.call_args.kwargs['vad_filter'])
            finally:session.stop();session.thread.join(3)
        self.assertTrue(closed.is_set());self.assertFalse(session.thread.is_alive())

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
        self.assertFalse(any(k=='reference' for k,v in events))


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
                dialog=SpeechBibleDialog(a)
                dialog.add_reference('Johannes 3,16')
                self.assertEqual(dialog.reference.get(),'Johannes 3,16')
                self.assertIn('Testvers',dialog.preview.get('1.0','end'))
                dialog.add_reference('Johannes 3,16');self.assertEqual(len(dialog.tree.get_children()),1)
                a.append.assert_not_called();a.go.assert_not_called()
                dialog.apply(False);a.append.assert_called_once();a.go.assert_not_called()
                dialog.close();self.assertTrue(dialog.closed)
        finally:db.close();root.destroy()
