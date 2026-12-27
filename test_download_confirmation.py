"""Regression tests: no remote payload GET or destination write before consent."""
import io
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from urllib.error import HTTPError

from churchtools_client import ChurchTools, import_event_attachments
from download_confirmation import DownloadInfo, DownloadCancelled, DownloadApprovalBroker, metadata_size

BASE='https://example.church.tools'

class Response(io.BytesIO):
    def __init__(self,data=b'',**headers):
        super().__init__(data);self.headers=headers;self.read_calls=0
    def read(self,*args):
        self.read_calls+=1;return super().read(*args)

def methods(opener):return [call.args[0].get_method() for call in opener.open.call_args_list]

class ConfirmationTests(unittest.TestCase):
    def test_denial_and_default_no_callback_do_not_download(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'song.sng';path.write_bytes(b'old')
            confirm=Mock(return_value=False)
            client=ChurchTools(BASE,'token',confirm_download=confirm)
            head=Response(b'should never be read',**{'Content-Length':'1024','Content-Type':'application/octet-stream'})
            opener=Mock();opener.open.return_value=head
            with patch('urllib.request.build_opener',return_value=opener):
                with self.assertRaises(DownloadCancelled):
                    client.download_file('/file?secret=hidden',path,name='Lied.sng',purpose='Liedtext')
            self.assertEqual(methods(opener),['HEAD']);self.assertEqual(head.read_calls,0)
            self.assertEqual(path.read_bytes(),b'old')
            info=confirm.call_args.args[0]
            self.assertEqual(info.size,1024);self.assertEqual(info.name,'Lied.sng')
            self.assertIn('1,00 KiB (1.024 Bytes)',info.message())
            self.assertIn(BASE+'/file',info.message());self.assertNotIn('secret=',info.message())
            with patch('urllib.request.build_opener') as build:
                with self.assertRaises(DownloadCancelled):
                    ChurchTools(BASE,'token').download_file('/file',path)
                build.assert_not_called()

    def test_approval_is_per_file_and_precedes_get(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'file'
            opener=Mock()
            opener.open.side_effect=[
                Response(**{'Content-Length':'5'}),Response(b'hello',**{'Content-Length':'5'}),
                Response(**{'Content-Length':'8'})]
            seen=[]
            def confirm(info):
                # The GET is absent from the log when the dialog is first shown.
                self.assertEqual(methods(opener)[-1],'HEAD')
                seen.append(info)
                return len(seen)==1
            client=ChurchTools(BASE,'token',confirm_download=confirm)
            with patch('urllib.request.build_opener',return_value=opener):
                self.assertEqual(client.download_file('/a',path),5)
                with self.assertRaises(DownloadCancelled):client.download_file('/b',path)
            self.assertEqual(methods(opener),['HEAD','GET','HEAD'])
            self.assertEqual(path.read_bytes(),b'hello')
            self.assertEqual([x.size for x in seen],[5,8])

    def test_unknown_size_and_metadata_fallback(self):
        for hint,expected in ((None,None),(500,500)):
            with self.subTest(hint=hint):
                confirm=Mock(return_value=False);opener=Mock()
                opener.open.side_effect=HTTPError(BASE+'/f',405,'HEAD unsupported',{},None)
                client=ChurchTools(BASE,'token',confirm_download=confirm)
                with patch('urllib.request.build_opener',return_value=opener):
                    with self.assertRaises(DownloadCancelled):
                        client.download_file('/f','unused',limit=4096,size_hint=hint)
                info=confirm.call_args.args[0]
                self.assertEqual(info.size,expected);self.assertEqual(methods(opener),['HEAD'])
                self.assertIn('Unbekannt' if hint is None else 'Dateiliste',info.message())
                if hint is None:self.assertIn('4,00 KiB',info.message())
        self.assertEqual(metadata_size({'fileSize':'123'}),123)
        self.assertIsNone(metadata_size({'size':False}))

    def test_size_cap_and_change_preserve_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'existing';dest.write_bytes(b'old')
            for payload,headers in ((b'large',{'Content-Length':'5'}),(b'large',{})):
                opener=Mock();opener.open.side_effect=[Response(**{'Content-Length':'4'}),Response(payload,**headers)]
                client=ChurchTools(BASE,'token',confirm_download=lambda info:True)
                with patch('urllib.request.build_opener',return_value=opener):
                    with self.assertRaisesRegex(ValueError,'bestätigte Größe'):
                        client.download_file('/file',dest)
                self.assertEqual(dest.read_bytes(),b'old')
                self.assertEqual(list(Path(temp).iterdir()),[dest])
            confirm=Mock(return_value=True)
            opener=Mock();opener.open.return_value=Response(**{'Content-Length':'999'})
            with patch('urllib.request.build_opener',return_value=opener):
                with self.assertRaisesRegex(ValueError,'Downloadlimit'):
                    ChurchTools(BASE,'token',confirm_download=confirm).download_file('/file',dest,limit=20)
            confirm.assert_not_called();self.assertEqual(methods(opener),['HEAD'])

    def test_changed_redirect_not_transferred(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/'no-file';opener=Mock();body=Response(b'123')
            opener.open.side_effect=[Response(**{'Content-Length':'3'}),
                HTTPError(BASE+'/file',302,'Redirect',{'Location':'/other'},None),body]
            with patch('urllib.request.build_opener',return_value=opener):
                with self.assertRaisesRegex(ValueError,'Downloadziel'):
                    ChurchTools(BASE,'token',confirm_download=lambda info:True).download_file('/file',dest)
            self.assertFalse(dest.exists());self.assertEqual(body.read_calls,0)
            self.assertEqual(methods(opener),['HEAD','GET'])

    def test_agenda_import_is_confirmed_before_get(self):
        data=b'{"data":{"items":[]}}';opener=Mock();confirm=Mock(return_value=True)
        opener.open.side_effect=[Response(**{'Content-Length':str(len(data)),'Content-Type':'application/json'}),
                                 Response(data,**{'Content-Length':str(len(data)),'Content-Type':'application/json'})]
        client=ChurchTools(BASE,'token',confirm_download=confirm)
        with patch('urllib.request.build_opener',return_value=opener):
            self.assertEqual(client.agenda(123,'Gottesdienst'),{'items':[]})
        self.assertEqual(methods(opener),['HEAD','GET'])
        info=confirm.call_args.args[0]
        self.assertIn('Gottesdienst',info.name);self.assertIn('/events/123/agenda',info.source)
        self.assertEqual(info.size,len(data))

    def test_cancelled_event_attachment_skips_only_that_file(self):
        with tempfile.TemporaryDirectory() as temp:
            client=Mock()
            client.event_files.return_value=[{'filename':'A.png','fileUrl':'/a'},{'filename':'B.png','fileUrl':'/b'}]
            def transfer(url,path,**kwargs):
                if url=='/a':raise DownloadCancelled()
                path.write_bytes(b'B');return 1
            client.download_file.side_effect=transfer
            def image(src):
                p=Path(temp)/'stored.png';p.write_bytes(src.read_bytes());return p
            rows,warnings=import_event_attachments(client,1,temp,image,None)
            self.assertEqual([r['title'] for r in rows],['Event-Anhänge','B'])
            self.assertIn('Download abgebrochen',warnings[0])

    def test_native_broker_calls_popup_on_gui_thread_and_cancels_owner(self):
        import tkinter as tk
        from tkinter import messagebox as mb
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.withdraw();window=tk.Toplevel(root);window.withdraw()
            broker=DownloadApprovalBroker(root);confirm=broker.for_parent(window)
            info=DownloadInfo('Datei','Zweck',BASE+'/file',BASE+'/file',42,4096)
            result=queue.Queue();owner=threading.get_ident()
            def ask(*args,**kwargs):
                self.assertEqual(threading.get_ident(),owner)
                self.assertEqual(kwargs['default'],mb.NO)
                self.assertIn('42 Bytes',args[1])
                return True
            with patch('tkinter.messagebox.askyesno',side_effect=ask) as popup:
                thread=threading.Thread(target=lambda:result.put(confirm(info)),daemon=True);thread.start()
                deadline=time.monotonic()+3
                while result.empty() and time.monotonic()<deadline:root.update();time.sleep(.01)
                self.assertTrue(result.get(timeout=.5));thread.join(.5);popup.assert_called_once()
            # A request queued before the owner closes must be rejected without a popup.
            with patch('tkinter.messagebox.askyesno') as popup:
                thread=threading.Thread(target=lambda:result.put(confirm(info)),daemon=True);thread.start()
                window.destroy()
                self.assertFalse(result.get(timeout=1));thread.join(.5)
                root.update();popup.assert_not_called()
            self.assertFalse(confirm.available())
        finally:root.destroy()


    def test_batch_summary_known_and_unknown_sizes(self):
        from download_confirmation import selection_summary,download_type
        files=(DownloadInfo('A.sng','Lied',BASE+'/a',BASE+'/a',512,4096),
               DownloadInfo('B.png','Anhang',BASE+'/b',BASE+'/b',None,4096),
               DownloadInfo('C.pdf','Anhang',BASE+'/c',BASE+'/c',32,4096))
        self.assertEqual(selection_summary(files,(0,1)),(
            '2 von 3 Dateien ausgewählt','512 Bytes + 1 × unbekannte Größe'))
        self.assertEqual(selection_summary(files,(1,))[1],'1 × unbekannte Größe')
        self.assertEqual(selection_summary(files,(0,2))[1],'544 Bytes')
        self.assertEqual(selection_summary(files,()),('0 von 3 Dateien ausgewählt','0 Bytes'))
        self.assertEqual(download_type('Lobpreis.SNG'),('Lied','song'))
        self.assertEqual(download_type('Test.PPTX'),('Präsentation','presentation'))

    def test_song_download_display_uses_ct_title_not_storage_filename(self):
        from download_confirmation import DownloadBatch
        technical='2b3a7b7dbbdcdb6a8e255660c3c74547.sng'
        title='Beispiel: Größe & Freude (Arrangement)'
        song=DownloadInfo(technical,'Lied: '+title,BASE+'/a',BASE+'/a',42,4096,song_title=title)
        image=DownloadInfo('Bild.png','Veranstaltungsanhang: Bild.png',BASE+'/b',BASE+'/b',None,4096)
        fallback=DownloadInfo('Original.sng','Anhang',BASE+'/c',BASE+'/c',3,4096,song_title='  ')
        self.assertEqual(song.name,technical)
        self.assertEqual(song.display_name,title)
        self.assertEqual(song.display_purpose,'SNG-Datei')
        self.assertEqual(image.display_name,'Bild.png')
        self.assertEqual(fallback.display_name,'Original.sng')
        message=DownloadBatch((song,image)).message()
        self.assertIn(title,message);self.assertNotIn(technical,message)
        self.assertIn('Bild.png',message)

    def test_batch_dialog_selection_and_cancellation(self):
        import tkinter as tk
        from download_confirmation import DownloadBatch,ask_download_batch
        from workspace_style import Action,palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.withdraw()
            parent=tk.Toplevel(root);parent.geometry('600x450');parent.update()
            parent.grab_set()
            files=(DownloadInfo('2b3a7b7dbbdcdb6a8e255660c3c74547.sng','Lied: Beispiel',BASE+'/a?token=SECRET',BASE+'/a',42,4096,song_title='Beispiel'),
                   DownloadInfo('B.png','Anhang',BASE+'/b',BASE+'/b',None,4096))
            batch=DownloadBatch(files)
            for mode,expected in [('partial',(1,)),('empty',()),('all',(0,1)),('cancel',False)]:
                errors=[]
                def inspect():
                    dialog=next((x for x in parent.winfo_children() if isinstance(x,tk.Toplevel)),None)
                    try:
                        self.assertIsNotNone(dialog)
                        def widgets(w):
                            for child in w.winfo_children():
                                yield child
                                yield from widgets(child)
                        descendants=list(widgets(dialog))
                        boxes=[w for w in descendants if isinstance(w,tk.Checkbutton)]
                        buttons=[w for w in descendants if isinstance(w,Action)]
                        def button(label):
                            return next(w for w in buttons if w.text==label)
                        self.assertEqual(len(boxes),2)
                        self.assertEqual([w.cget('text') for w in boxes],['Beispiel','B.png'])
                        self.assertTrue(all(int(w.getvar(w.cget('variable')))==1 for w in boxes))
                        self.assertFalse(any('SECRET' in str(w.cget('text')) for w in descendants if isinstance(w,tk.Label)))
                        if mode=='cancel':
                            button('Abbrechen').invoke()
                        else:
                            if mode=='partial':
                                boxes[0].invoke()
                                button('1 Datei herunterladen').invoke()
                            else:
                                button('Alle abwählen').invoke()
                                if mode=='all':
                                    button('Alle auswählen').invoke()
                                    button('2 Dateien herunterladen').invoke()
                                else:
                                    button('Ohne Downloads fortfahren').invoke()
                    except Exception as exc:
                        errors.append(exc)
                        if dialog is not None:dialog.destroy()
                root.after(100,inspect)
                result=ask_download_batch(parent,batch,palette('dark' if mode=='partial' else 'light'))
                if errors:raise errors[0]
                self.assertEqual(result,expected)
                self.assertEqual(parent.grab_current(),parent)
        finally:root.destroy()

    def test_batch_preflight_consent_and_no_get_on_cancel(self):
        from download_confirmation import DownloadBatch
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            for approved in (False,True):
                opener=Mock()
                responses=[Response(**{'Content-Length':'1'}),Response(**{'Content-Length':'1'})]
                if approved:responses.extend([Response(b'A',**{'Content-Length':'1'}),Response(b'B',**{'Content-Length':'1'})])
                opener.open.side_effect=responses
                def confirm(info):
                    self.assertIsInstance(info,DownloadBatch)
                    self.assertEqual([x.name for x in info.files],['A.sng','B.pdf'])
                    self.assertEqual([x.display_name for x in info.files],['Liedtitel aus CT','B.pdf'])
                    self.assertEqual(methods(opener),['HEAD','HEAD'])
                    return approved
                client=ChurchTools(BASE,'token',confirm_download=Mock(side_effect=confirm))
                a,b=Path(temp)/'a',Path(temp)/'b'
                requests={'a':('/a',a,{'name':'A.sng','song_title':'Liedtitel aus CT'}),'b':('/b',b,{'name':'B.pdf'})}
                with patch('urllib.request.build_opener',return_value=opener):
                    if approved:
                        self.assertEqual(client.download_batch(requests),{})
                        self.assertEqual((a.read_bytes(),b.read_bytes()),(b'A',b'B'))
                    else:
                        with self.assertRaises(DownloadCancelled):client.download_batch(requests)
                        self.assertFalse(a.exists());self.assertFalse(b.exists())
                client.confirm_download.assert_called_once()

if __name__=='__main__':unittest.main()
