"""Embedded recognition workspace lifecycle, with fake widgets and audio."""
import queue
import sqlite3
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from app import BOOKS,bible
from speech_bible_dialog import SpeechBibleDialog,SpeechBibleTools
from speech_runtime import AudioDevice
from workspace_style import palette


class BibleWorkspaceTests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack();self.addCleanup(stack.close)
        owner=self;self.jobs={}
        class Variable:
            def __init__(self,master=None,value=''):self.value=value;self.traces=[]
            def get(self):return self.value
            def set(self,value):
                self.value=value
                for fn in self.traces:fn()
            def trace_add(self,mode,fn):self.traces.append(fn)
        class Widget:
            def __init__(self,master=None,**kw):
                self.master=master;self.kw=kw;self.children=[];self.callbacks={}
                self.manager='';self.alive=True;self.text='';self.items={};self.selected=();self.index=-1
                if master is not None:master.children.append(self)
            def __getattr__(self,name):return lambda *args,**kwargs:None
            def configure(self,**kw):self.kw.update(kw)
            def cget(self,key):return self.kw.get(key,'')
            def pack(self,**kw):self.manager='pack'
            def grid(self,**kw):self.manager='grid'
            def pack_forget(self):self.manager=''
            grid_remove=pack_forget
            def winfo_manager(self):return self.manager
            def winfo_children(self):return list(self.children)
            def winfo_exists(self):return self.alive
            def winfo_toplevel(self):return self.master.winfo_toplevel() if self.master else self
            def bind(self,event,fn,**kw):self.callbacks[event]=fn
            def current(self,index=None):
                if index is None:return self.index
                self.index=index
            def set(self,value):
                self.kw['textvariable'].set(value)
            def insert(self,*args,**kw):
                if 'iid' in kw:self.items[kw['iid']]=kw['values']
                else:self.text+=args[1]
            def delete(self,*args):
                for key in args:self.items.pop(key,None)
                self.text=''
            def get_children(self):return list(self.items)
            def selection_set(self,key):self.selected=(key,)
            def selection(self):return self.selected
            def after(self,delay,fn):
                key=object();owner.jobs[key]=fn;return key
            def after_cancel(self,key):owner.jobs.pop(key,None)
            def destroy(self):
                for child in list(self.children):child.destroy()
                self.alive=False
                if self.master:self.master.children.remove(self)
                if '<Destroy>' in self.callbacks:self.callbacks['<Destroy>'](SimpleNamespace(widget=self))
        classes={name:type(name,(Widget,),{}) for name in ('Frame','Button','Label','Combobox','Treeview','Progressbar','Scrollbar','Entry')}
        stack.enter_context(patch.multiple('tkinter.ttk',**classes))
        stack.enter_context(patch.multiple('tkinter',StringVar=Variable,BooleanVar=Variable,Text=Widget))
        stack.enter_context(patch('speech_bible_dialog.model_ready',return_value=True))
        def scan(dialog):
            dialog.devices=[AudioDevice(1,'Test-Mikrofon',0,'Test',1,16000)]
            dialog.device_box.current(0)
        stack.enter_context(patch.object(SpeechBibleDialog,'scan_devices',scan))
        class Session:
            def __init__(self,*args):
                self.events=queue.SimpleQueue();self.stop_event=threading.Event()
                self.active=False;self.thread=SimpleNamespace(is_alive=lambda:self.active)
            def start(self):self.active=True
            def stop(self):self.stop_event.set();self.active=False
            def meter(self):return -20
        self.sessions=stack.enter_context(patch('speech_bible_dialog.SpeechSession',side_effect=Session))
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        self.db.execute('INSERT INTO verses VALUES(?,?,?,?,?)',('TEST',43,3,16,'Testtext'))
        directory=stack.enter_context(tempfile.TemporaryDirectory())
        class App(SpeechBibleTools):pass
        a=self.app=App()
        a.data_home=Path(directory);a.db=self.db;a.cfg={'developer_features':{'bible_live':True}};a.ui_palette=palette('light');a.bible_books=BOOKS
        a.r=Widget();a.presentation_workspace=Widget(a.r);a.bible_speech_workspace=Widget(a.r)
        a.close_pending=False;a.rows=[];a.idx=Mock(return_value=None);a.version=Variable(value='TEST')
        a.resolve_bible=lambda ref:bible(self.db,ref,'TEST')
        a.dialog_window=Mock(side_effect=AssertionError('No additional window'))
        a.append=Mock();a.go=Mock();a.prefs=Mock();a.replace_bible_passage=Mock()
        class Notebook:
            def __init__(self):
                self.selected=str(a.presentation_workspace);self.title='Bibel-Live-Erkennung'
            def select(self,widget=None):
                if widget is None:return self.selected
                self.selected=str(widget)
            def tab(self,widget,option=None,**kw):
                if option=='text':return self.title
                self.title=kw['text']
        a.workspace_tabs=Notebook()
        self.a=a

    def open(self):
        self.a.speech_bible_dialog()
        return self.a.speech_bible_controller

    def test_single_embedded_controller_continues_across_tab_switches(self):
        c=self.open()
        self.assertIs(c.window.master,self.a.bible_speech_workspace)
        self.a.dialog_window.assert_not_called()
        c.start();self.sessions.assert_called_once()
        self.assertIn('Hört zu',self.a.workspace_tabs.title)
        self.a.show_presentation_workspace();self.a.bible_workspace_changed()
        self.assertFalse(c.session.stop_event.is_set())
        c.session.events.put(('reference','Johannes 3,16'))
        c.session.events.put(('transcript','Johannes Kapitel drei Vers sechzehn'))
        # Simulate the scheduled poll while the presentation tab is selected.
        self.jobs.pop(c.job)()
        self.a.append.assert_not_called();self.a.go.assert_not_called()
        self.assertEqual(c.reference.get(),'Johannes 3,16')
        self.assertIn('Testtext',c.preview.text)
        self.assertIs(self.open(),c)
        self.a.bible_workspace_changed();self.sessions.assert_called_once()
        self.assertIn('Johannes Kapitel drei',c.transcript.text)
        self.assertEqual(c.add_button.cget('state'),'normal')
        c.apply(False)
        self.a.append.assert_called_once();self.a.go.assert_not_called()
        self.assertEqual(self.a.workspace_tabs.select(),str(self.a.presentation_workspace))
        self.assertFalse(c.session.stop_event.is_set())
        c.close();self.assertTrue(c.session.stop_event.is_set())
        self.assertFalse(self.jobs);self.assertEqual(self.a.workspace_tabs.title,'Bibel-Live-Erkennung')

    def test_no_second_controller_if_lyrics_or_retiring_worker_active(self):
        for closed,lyrics,busy in ((False,True,True),(True,False,True)):
            with self.subTest(closed=closed,lyrics=lyrics,busy=busy):
                c=Mock(closed=closed,lyrics=lyrics);c.busy.return_value=busy
                self.a.speech_bible_controller=c
                self.assertIs(self.open(),c)
                self.a.dialog_window.assert_not_called();self.sessions.assert_not_called()
        c.busy.return_value=False
        new=self.open();self.assertIsNot(new,c);new.close()

    def test_replace_selected_bible_position_only_on_click(self):
        c=self.open()
        row={'kind':'bible_reference','reference':'Johannes 3,1 (TEST)'}
        self.a.rows=[row];self.a.idx.return_value=0
        c.add_reference('Johannes 3,16')
        self.assertEqual(c.replace_button.cget('state'),'normal')
        self.a.replace_bible_passage.assert_not_called()
        c.replace_selected_reference()
        self.a.replace_bible_passage.assert_called_once_with(row,'Johannes 3,16 (TEST)')
        self.a.go.assert_not_called()
        self.a.idx.return_value=None;c.update_replace_button()
        self.assertFalse(c.replace_button.winfo_manager())
        c.close()

    def test_live_confirmation_and_explicit_stop(self):
        c=self.open();c.add_reference('Johannes 3,16');c.start()
        self.assertEqual(c.stop_button.cget('state'),'normal')
        with patch('speech_bible_dialog.mb.askyesno',return_value=False):
            c.apply(True)
        self.a.append.assert_not_called();self.a.go.assert_not_called()
        c.stop();self.assertTrue(c.session.stop_event.is_set())
        self.assertEqual(self.a.workspace_tabs.title,'Bibel-Live-Erkennung')
        c.close()
