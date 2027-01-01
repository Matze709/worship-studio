"""Regression tests for the automatic, read-only CT song preview."""
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from churchtools_client import ChurchTools
from churchtools_song_preview import PREVIEW_LIMIT,PreviewRequests,preferred_file,read_song_preview
from download_confirmation import DownloadCancelled
from churchtools_writeback import digest

BASE='https://example.church.tools'
SNG=b'#Title=Testlied\n---\nVers 1\nSynthetischer Testtext A\n---\nRefrain\nSynthetischer Testtext B\n'


class Response(io.BytesIO):
    def __init__(self,data=b'',**headers):
        super().__init__(data);self.headers=headers;self.read_calls=0
    def read(self,*args):
        self.read_calls+=1;return super().read(*args)


class PreviewTests(unittest.TestCase):
    def client(self):
        client=ChurchTools(BASE,'token',confirm_download=Mock(return_value=False))
        client.file_download_metadata['/text']={'name':'Text.SNG','size':len(SNG)}
        client.song_file_origins={(7,'/text'):{'base':client.base,'song_id':7,'arrangement_id':8,'file_id':9,'filename':'Text.SNG'}}
        return client

    def test_selected_file_preview_reuses_safe_download_and_preserves_origin(self):
        client=self.client();original_confirmation=client.confirm_download
        opener=Mock();opener.open.side_effect=[
            Response(**{'Content-Length':str(len(SNG))}),
            Response(SNG,**{'Content-Length':str(len(SNG))})]
        with tempfile.TemporaryDirectory() as root:
            make_temp=tempfile.TemporaryDirectory
            with patch('churchtools_song_preview.TemporaryDirectory',side_effect=lambda **opts:make_temp(dir=root,**opts)),patch('urllib.request.build_opener',return_value=opener):
                parsed=read_song_preview(client,{'id':7},('Standard · Text.SNG','/text'),'Testlied',threading.Event())
            self.assertEqual(list(Path(root).iterdir()),[])
        self.assertEqual([x['text'] for x in parsed['sections']],['Synthetischer Testtext A','Synthetischer Testtext B'])
        self.assertEqual(parsed['churchtools_origin']['arrangement_id'],8)
        self.assertEqual(parsed['churchtools_origin']['sha256'],digest(SNG))
        self.assertEqual([x.args[0].get_method() for x in opener.open.call_args_list],['HEAD','GET'])
        self.assertIs(client.confirm_download,original_confirmation)
        original_confirmation.assert_not_called()
        # A normal download still asks for consent after the preview.
        opener.reset_mock();opener.open.side_effect=None;opener.open.return_value=Response(**{'Content-Length':str(len(SNG))})
        with patch('urllib.request.build_opener',return_value=opener),self.assertRaises(DownloadCancelled):
            client.download_file('/text','unused')
        original_confirmation.assert_called_once()
        self.assertEqual(opener.open.call_count,1)

    def test_preview_rejects_non_sng_and_external_urls(self):
        client=self.client();event=threading.Event()
        client.file_download_metadata['/pdf']={'name':'Notes.pdf'}
        client.file_download_metadata['https://external.test/a.sng']={'name':'a.sng'}
        with patch('urllib.request.build_opener') as opener:
            for url in ('/pdf','/unknown','https://external.test/a.sng'):
                with self.subTest(url=url),self.assertRaises(ValueError):
                    read_song_preview(client,{'id':7},('Datei',url),'Test',event)
            opener.assert_not_called()

    def test_preview_respects_size_limit_and_cancelled_selection(self):
        client=self.client();event=threading.Event();event.set()
        with patch('urllib.request.build_opener') as opener,self.assertRaises(DownloadCancelled):
            read_song_preview(client,{'id':7},('Text','/text'),'Test',event)
        opener.assert_not_called()
        event.clear();opener=Mock();opener.open.return_value=Response(**{'Content-Length':str(PREVIEW_LIMIT+1)})
        with patch('urllib.request.build_opener',return_value=opener),self.assertRaisesRegex(ValueError,'Downloadlimit'):
            read_song_preview(client,{'id':7},('Text','/text'),'Test',event)
        self.assertEqual(opener.open.call_count,1)

    def test_switch_during_header_probe_does_not_get_old_song(self):
        client=self.client();event=threading.Event();opener=Mock()
        def header(*args,**kwargs):
            event.set();return Response(**{'Content-Length':str(len(SNG))})
        opener.open.side_effect=header
        with patch('urllib.request.build_opener',return_value=opener),self.assertRaises(DownloadCancelled):
            read_song_preview(client,{'id':7},('Text','/text'),'Test',event)
        self.assertEqual(opener.open.call_count,1)

    def test_empty_lyrics_reported(self):
        client=self.client();raw=b'#Title=Testlied\n---\nVers 1\n'
        opener=Mock();opener.open.side_effect=[Response(**{'Content-Length':str(len(raw))}),Response(raw)]
        with patch('urllib.request.build_opener',return_value=opener),self.assertRaisesRegex(ValueError,'Kein Liedtext'):
            read_song_preview(client,{'id':7},('Text','/text'),'Test',threading.Event())

    def test_default_arrangement_then_first_available(self):
        client=self.client();client.song_file_origins[(7,'/other')]={'arrangement_id':11}
        files=[('Andere','/other'),('Standard','/text')]
        self.assertEqual(preferred_file(client,{'id':7,'defaultArrangementId':8},files),1)
        self.assertEqual(preferred_file(client,{'id':7,'defaultArrangement':{'id':8}},files),1)
        self.assertEqual(preferred_file(client,{'id':7},files),0)

    def test_request_switch_close_and_pending_action(self):
        state=PreviewRequests();old_action=Mock();new_action=Mock()
        state.select('1');first=state.begin('1')
        state.defer('1',old_action,False);self.assertIsNone(state.take_pending())
        state.select('2');self.assertTrue(first.is_set())
        state.defer('2',new_action,False)
        state.finish(first)
        self.assertEqual(state.take_pending(),('2',new_action,False))
        second=state.begin('2')
        state.select('2');self.assertFalse(second.is_set())
        state.finish(first);self.assertIs(state.active,second)
        state.defer('2',new_action,True);state.close()
        self.assertTrue(second.is_set());self.assertIsNone(state.take_pending())
        old_action.assert_not_called();new_action.assert_not_called()

    def test_library_selection_automatically_loads_preview_without_gui(self):
        # Exercise the actual App.library callbacks with a deterministic
        # widget/event-loop substitute (the native Tk test below is separate).
        from app import App
        from types import SimpleNamespace
        from workspace_style import palette
        from contextlib import ExitStack
        widgets=[];jobs={};counter=[0]
        class Variable:
            def __init__(self,master=None,value=''):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
            def trace_add(self,*args):pass
        class Widget:
            def __init__(self,master=None,**kw):
                self.master=master;self.kw=kw;self.callbacks={};self.rows={};self.sel=();self.value='';self.destroyed=False;self.placed=False;self.angles=[]
                widgets.append(self)
            def __getattr__(self,name):return lambda *args,**kwargs:None
            def bind(self,event,callback,**kw):self.callbacks[event]=callback
            def place(self,**kw):self.placed=True
            def place_forget(self):self.placed=False
            def create_arc(self,*args,**kw):return 1
            def itemconfigure(self,item,**kw):self.angles.append(kw.get('start'))
            def after(self,delay,callback):
                counter[0]+=1;jobs[counter[0]]=callback;return counter[0]
            def after_cancel(self,job):jobs.pop(job,None)
            def get_children(self):return tuple(self.rows)
            def selection(self):return self.sel
            def selection_set(self,key):
                self.sel=(key,)
                if '<<TreeviewSelect>>' in self.callbacks:self.callbacks['<<TreeviewSelect>>']()
            def insert(self,*args,**kw):
                if 'iid' in kw:self.rows[kw['iid']]=kw['values']
                else:self.value=args[-1]
            def delete(self,*args):
                self.rows.clear();self.sel=();self.value=''
            def destroy(self):
                self.destroyed=True
                if '<Destroy>' in self.callbacks:self.callbacks['<Destroy>'](SimpleNamespace(widget=self))
        class Table(Widget):pass
        class Text(Widget):pass
        class Button(Widget):pass
        class ImmediateThread:
            def __init__(self,target,**kwargs):self.target=target
            def start(self):self.target()
        def pump():
            for _ in range(50):
                if not jobs:return
                job=min(jobs);jobs.pop(job)()
            self.fail('Vorschau-Ereignisschleife läuft unerwartet weiter')
        a=Mock();a.cfg={};a.ui_palette=palette('light');a.churchtools_url=BASE;a.churchtools_token='token'
        w=Widget();a.dialog_window.return_value=w;a.guarded.side_effect=lambda fn:fn()
        client=self.client()
        client.songs=Mock(return_value=[{'id':1,'name':'A'},{'id':2,'name':'B'},{'id':3,'name':'Fehlt'}])
        client.song_files=Mock(side_effect=lambda item:[] if item['id']==3 else [('Standard','/text')])
        def read(connection,item,entry,title,request):
            self.assertFalse(request.is_set())
            return {'metadata':{'Title':title},'sections':[{'label':'Vers 1','text':'Text '+title}],'order':['Vers 1']}
        with ExitStack() as stack:
            stack.enter_context(patch.multiple('app.ttk',Frame=Widget,Button=Button,Label=Widget,Entry=Widget,Panedwindow=Widget,Treeview=Table,Scrollbar=Widget))
            stack.enter_context(patch.multiple('app.tk',StringVar=Variable,Text=Text,Frame=Widget,Canvas=Widget,Label=Widget))
            def source_switch(parent,variable,options,command,palette):
                widget=Widget(parent)
                def choose(index):
                    variable.set(options[index]);command()
                widget.choose=choose
                widget.kw['source_switch']=True
                return widget
            stack.enter_context(patch('workspace_style.SourceSwitch',side_effect=source_switch))
            stack.enter_context(patch('app.library_entries',return_value=[]))
            stack.enter_context(patch('app.bind_context'))
            stack.enter_context(patch('churchtools_client.ChurchTools',return_value=client))
            preview=stack.enter_context(patch('churchtools_song_preview.read_song_preview',side_effect=read))
            warning=stack.enter_context(patch('app.mb.showwarning'))
            stack.enter_context(patch('threading.Thread',ImmediateThread))
            App.library(a)
            indicator=next(x for x in widgets if x.kw.get('name')=='catalog_loading')
            circle=next(x for x in widgets if x.master is indicator and x.kw.get('width')==44)
            self.assertTrue(indicator.placed)
            self.assertEqual(len(circle.angles),1)
            job=min(jobs);jobs.pop(job)()
            self.assertGreater(len(circle.angles),1)
            pump()
            self.assertFalse(indicator.placed)
            # Reloads retain the existing catalog without an overlay, including errors.
            refresh=next(x for x in widgets if isinstance(x,Button) and x.kw.get('text')=='Aktualisieren')
            client.songs.side_effect=TimeoutError()
            refresh.kw['command']()
            self.assertFalse(indicator.placed)
            pump()
            self.assertFalse(indicator.placed)
            warning.assert_called_once();warning.reset_mock()
            client.songs.side_effect=None
            refresh.kw['command']()
            self.assertFalse(indicator.placed)
            # A still-running remote query must not cover the local library.
            source=next(x for x in widgets if x.kw.get('source_switch'))
            source.choose(1)
            self.assertFalse(indicator.placed)
            source.choose(0)
            self.assertFalse(indicator.placed)
            pump()
            self.assertFalse(indicator.placed)
            calls=client.songs.call_count
            source.choose(1);source.choose(0);pump()
            self.assertEqual(client.songs.call_count,calls)
            table=next(x for x in widgets if isinstance(x,Table))
            pane=next(x for x in widgets if isinstance(x,Text))
            self.assertEqual(len(table.rows),3)
            preview.assert_not_called()
            # Debouncing: only the last rapid selection starts a lookup.
            table.selection_set('0');table.selection_set('1');pump()
            self.assertFalse(indicator.placed)
            self.assertIn('Text B',pane.value)
            self.assertEqual(client.song_files.call_args.args[0]['id'],2)
            self.assertEqual(preview.call_count,1)
            table.selection_set('2');pump()
            self.assertIn('Keine SongBeamer-Datei',pane.value)
            warning.assert_not_called()
            table.selection_set('1');pump()
            self.assertIn('Text B',pane.value);self.assertEqual(preview.call_count,1)
            # Add while the first preview is in progress; wait for its result.
            table.selection_set('0')
            job=min(jobs);jobs.pop(job)()
            add=next(x for x in widgets if isinstance(x,Button) and x.kw.get('text')=='Zum Ablauf hinzufügen')
            add.kw['command']()
            a.append.assert_not_called()
            pump()
            self.assertEqual(a.append.call_args.args[0]['song']['sections'][0]['text'],'Text A')
            a.store.assert_not_called();self.assertTrue(w.destroyed)
            # Reopening uses the completed session cache, not a new query.
            calls=client.songs.call_count
            w2=Widget();a.dialog_window.return_value=w2
            App.library(a)
            indicator2=next(x for x in reversed(widgets) if x.kw.get('name')=='catalog_loading')
            table2=next(x for x in reversed(widgets) if isinstance(x,Table))
            self.assertFalse(indicator2.placed)
            self.assertEqual(len(table2.rows),3)
            self.assertEqual(client.songs.call_count,calls)
            self.assertFalse(jobs)
            a.append.reset_mock()
            close=next(x for x in reversed(widgets) if isinstance(x,Button) and x.kw.get('text')=='Schließen')
            close.kw['command']()
            self.assertTrue(w2.destroyed)
            a.append.assert_not_called()
            # A changed account must never reuse the previous list.
            a.churchtools_token='different-token'
            w3=Widget();a.dialog_window.return_value=w3
            App.library(a)
            indicator3=next(x for x in reversed(widgets) if x.kw.get('name')=='catalog_loading')
            self.assertTrue(indicator3.placed)
            self.assertTrue(jobs)
            # Closing mid-load cancels both scheduled callbacks.
            indicator3.destroy();w3.destroy()
            self.assertFalse(jobs)

    def test_native_library_selection_loads_latest_and_uses_cache(self):
        import tkinter as tk
        from tkinter import ttk
        from app import App
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        a=Mock();a.r=root;a.cfg={};a.ui_palette=palette('light');a.churchtools_url=BASE;a.churchtools_token='token'
        a.dialog_window.side_effect=lambda *args,**kwargs:tk.Toplevel(kwargs.get('parent',root))
        a.guarded.side_effect=lambda fn:fn()
        client=self.client()
        release=threading.Event();started=threading.Event();catalog_release=threading.Event()
        self.addCleanup(catalog_release.set)
        def songs():
            catalog_release.wait(3)
            return [{'id':1,'name':'A'},{'id':2,'name':'B'},{'id':3,'name':'Ohne SNG'}]
        client.songs=Mock(side_effect=songs)
        def files(item):
            if item['id']==1:started.set();release.wait(3)
            return [] if item['id']==3 else [('Standard','/text')]
        client.song_files=Mock(side_effect=files)
        def read(connection,item,entry,title,request):
            self.assertFalse(request.is_set())
            return {'metadata':{'Title':title},'sections':[{'label':'Vers 1','text':'Text '+title}],'order':['Vers 1']}
        def walk(w):
            for child in w.winfo_children():
                yield child;yield from walk(child)
        def wait_until(condition):
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                root.update()
                if condition():return
                time.sleep(.01)
            self.fail('Vorschau nicht rechtzeitig aktualisiert')
        with patch('churchtools_client.ChurchTools',return_value=client),patch('churchtools_song_preview.read_song_preview',side_effect=read) as preview,patch('tkinter.messagebox.showwarning') as warning,patch('tkinter.messagebox.askyesno') as confirm:
            App.library(a)
            w=root.winfo_children()[-1];items=list(walk(w))
            listing=next(x for x in items if isinstance(x,ttk.Treeview))
            pane=next(x for x in items if isinstance(x,tk.Text))
            indicator=next(x for x in items if x.winfo_name()=='catalog_loading')
            root.update()
            self.assertTrue(indicator.winfo_ismapped())
            catalog_release.set()
            wait_until(lambda:len(listing.get_children())==3 and not indicator.winfo_ismapped())
            listing.selection_set('0');wait_until(started.is_set)
            self.assertFalse(indicator.winfo_ismapped())
            listing.selection_set('1');root.update();release.set()
            wait_until(lambda:'Text B' in pane.get('1.0','end'))
            self.assertEqual(preview.call_count,1)
            listing.selection_set('2')
            wait_until(lambda:'Keine SongBeamer-Datei' in pane.get('1.0','end'))
            listing.selection_set('1')
            wait_until(lambda:'Text B' in pane.get('1.0','end'))
            self.assertEqual(preview.call_count,1)
            next(x for x in items if isinstance(x,ttk.Button) and x.cget('text')=='Zum Ablauf hinzufügen').invoke()
            self.assertEqual(a.append.call_args.args[0]['song']['sections'][0]['text'],'Text B')
            a.store.assert_not_called();warning.assert_not_called();confirm.assert_not_called()
            self.assertFalse(w.winfo_exists())
            a.append.reset_mock()
            App.library(a)
            w=root.winfo_children()[-1];items=list(walk(w));root.update()
            close=next(x for x in items if isinstance(x,ttk.Button) and x.cget('text')=='Schließen')
            add=next(x for x in items if isinstance(x,ttk.Button) and x.cget('text')=='Zum Ablauf hinzufügen')
            self.assertGreater(close.winfo_x(),add.winfo_x())
            close.invoke()
            self.assertFalse(w.winfo_exists());a.append.assert_not_called()


if __name__=='__main__':unittest.main()
