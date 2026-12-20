import tempfile
import unittest
from unittest.mock import Mock,patch
from churchtools_writeback import sng_bytes,replace_song_file,digest,signature
from importer import song

class ChurchToolsWritebackTests(unittest.TestCase):
    def setUp(self):
        self.original={'metadata':{'Title':'Test','CCLI':'123'},'sections':[{'label':'Teil 1','text':'Alt'},{'label':'Teil 2','text':'Zweite Zeile'}],'order':['Teil 1','Teil 2','Teil 1']}
        self.edited=dict(self.original,sections=[{'label':'Teil 1','text':'Neu'},{'label':'Teil 2','text':'Zweite Zeile'}])
        self.old=sng_bytes(self.original);self.new=sng_bytes(self.edited)
        self.origin={'base':'https://example.church.tools/api','song_id':7,'arrangement_id':9,'file_id':10,'sha256':digest(self.old)}
        self.client=Mock(base=self.origin['base'])
        self.client.get.return_value=[{'id':9}]
    def test_sng_roundtrip(self):
        self.assertEqual(signature(song(self.new)),signature(self.edited))
        self.assertEqual(song(self.new)['metadata']['CCLI'],'123')
    def test_sng_roundtrip_preserves_punctuated_metadata(self):
        source=('#Title=Test\r\n#(c)=2026\r\n#CCLI-Lizenz=123\r\n'
                '#Eigene Notiz=Änderung = erlaubt\r\n#VerseOrder=Vers 1,Refrain,Vers 1\r\n'
                '---\r\nVers 1\r\nVerszeile\r\n---\r\nRefrain\r\nRefrainzeile\r\n').encode('utf-8-sig')
        parsed=song(source)
        exported=song(sng_bytes(parsed))
        self.assertEqual(exported['metadata'],parsed['metadata'])
        self.assertEqual(signature(exported),signature(parsed))
    def test_export_rejects_header_injection_without_discarding_metadata(self):
        for key,value in [('Custom=Key','value'),('Custom\nKey','value'),
                          ('Notiz','erste\n#Title=zweite'),('Notiz','erste\u2028zweite')]:
            with self.subTest(key=key,value=value):
                item=dict(self.original,metadata={**self.original['metadata'],key:value})
                with self.assertRaisesRegex(ValueError,'Lokal speichern'):
                    sng_bytes(item)
                self.assertEqual(item['metadata'][key],value)
    def test_replace_only_after_verified_upload(self):
        old=(10,'Test.sng','/old');new=(11,'Test.sng','/new')
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',side_effect=[[old],[old,new],[new]]),patch('churchtools_writeback.download',side_effect=lambda c,u,*args:self.old if u=='/old' else self.new),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            result=replace_song_file(self.client,self.origin,self.original,self.edited,temp)
            self.assertEqual(result['file_id'],11)
            self.assertEqual(result['sha256'],digest(self.new))
            upload.assert_called_once_with(self.client,9,'Test.sng',self.new)
            request.assert_called_once_with(self.client,'/files/10','DELETE')
            from pathlib import Path
            self.assertEqual(next(Path(temp).glob('*.sng')).read_bytes(),self.old)
    def test_conflict_blocks_write(self):
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',return_value=[(10,'Test.sng','/old')]),patch('churchtools_writeback.download',return_value=b'changed'),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            with self.assertRaisesRegex(ValueError,'inzwischen'):replace_song_file(self.client,self.origin,self.original,self.edited,temp)
            upload.assert_not_called();request.assert_not_called()
    def test_upload_failure_never_deletes(self):
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',return_value=[(10,'Test.sng','/old')]),patch('churchtools_writeback.download',return_value=self.old),patch('churchtools_writeback.upload',side_effect=OSError('failure')),patch('churchtools_writeback.request') as request:
            with self.assertRaises(OSError):replace_song_file(self.client,self.origin,self.original,self.edited,temp)
            request.assert_not_called()
    def test_download_denial_never_deletes_original(self):
        from download_confirmation import DownloadCancelled
        old=(10,'Test.sng','/old');new=(11,'Test.sng','/new')
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',return_value=[old]),patch('churchtools_writeback.download',side_effect=DownloadCancelled()),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            with self.assertRaises(DownloadCancelled):replace_song_file(self.client,self.origin,self.original,self.edited,temp)
            upload.assert_not_called();request.assert_not_called()
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',side_effect=[[old],[old,new]]),patch('churchtools_writeback.download',side_effect=[self.old,DownloadCancelled()]),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            with self.assertRaises(DownloadCancelled):replace_song_file(self.client,self.origin,self.original,self.edited,temp)
            upload.assert_called_once();request.assert_not_called()

    def test_wrong_instance_blocks_write(self):
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.upload') as upload:
            with self.assertRaisesRegex(ValueError,'Instanz'):replace_song_file(self.client,dict(self.origin,base='https://other.church.tools/api'),self.original,self.edited,temp)
            upload.assert_not_called()

    def test_create_missing_sng_and_verify_without_delete(self):
        from churchtools_writeback import save_song_file
        origin={'base':self.origin['base'],'song_id':7,'arrangement_id':9}
        new=(11,'Test.sng','/new')
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',side_effect=[[],[new],[new]]),patch('churchtools_writeback.download',return_value=self.new),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            result=save_song_file(self.client,origin,self.edited,temp,assignment=True)
            self.assertEqual(result['file_id'],11);self.assertEqual(result['sha256'],digest(self.new))
            upload.assert_called_once_with(self.client,9,'Test.sng',self.new)
            request.assert_not_called()

    def test_assign_replaces_invalid_sng_after_backup(self):
        from churchtools_writeback import save_song_file
        from pathlib import Path
        origin={'base':self.origin['base'],'song_id':7,'arrangement_id':9}
        old=(10,'Test.sng','/old');new=(11,'Test.sng','/new')
        with tempfile.TemporaryDirectory() as temp,patch('churchtools_writeback.file_entries',side_effect=[[old],[old,new],[new]]),patch('churchtools_writeback.download',side_effect=lambda c,u,*a:b'invalid' if u=='/old' else self.new),patch('churchtools_writeback.upload') as upload,patch('churchtools_writeback.request') as request:
            result=save_song_file(self.client,origin,self.edited,temp,assignment=True)
            self.assertEqual(result['file_id'],11)
            self.assertEqual(next(Path(temp).glob('*.sng')).read_bytes(),b'invalid')
            request.assert_called_once_with(self.client,'/files/10','DELETE')

    def test_write_request_establishes_session_before_multipart_post(self):
        import io
        from churchtools_writeback import upload
        self.client.token='test-token'
        opener=Mock();opener.open.side_effect=[io.BytesIO(b'{}'),io.BytesIO(b'{"data":"test-csrf"}'),io.BytesIO(b'{}')]
        with patch('urllib.request.build_opener',return_value=opener) as factory:
            upload(self.client,9,'Test.sng',self.new)
        requests=[c.args[0] for c in opener.open.call_args_list]
        self.assertEqual([r.get_method() for r in requests],['GET','GET','POST'])
        self.assertTrue(requests[0].full_url.endswith('/whoami?with_session=true'))
        self.assertTrue(requests[1].full_url.endswith('/csrftoken'))
        self.assertTrue(requests[2].full_url.endswith('/files/song_arrangement/9'))
        self.assertEqual(requests[2].get_header('Csrf-token'),'test-csrf')
        self.assertIn(b'name="files[]"',requests[2].data)
        from urllib.request import HTTPCookieProcessor
        self.assertTrue(any(isinstance(h,HTTPCookieProcessor) for h in factory.call_args.args))

    def test_legacy_csrf_fallback_is_read_only(self):
        import io
        from urllib.error import HTTPError
        from churchtools_writeback import upload
        self.client.token='test-token'
        opener=Mock()
        missing=HTTPError(self.client.base+'/csrftoken',404,'Not found',{},io.BytesIO(b'{}'))
        opener.open.side_effect=[io.BytesIO(b'{}'),missing,io.BytesIO(b'{"data":"legacy-token"}'),io.BytesIO(b'{}')]
        with patch('urllib.request.build_opener',return_value=opener):
            upload(self.client,9,'Test.sng',self.new)
        requests=[c.args[0] for c in opener.open.call_args_list]
        self.assertEqual([r.get_method() for r in requests],['GET','GET','GET','POST'])
        self.assertTrue(requests[2].full_url.endswith('/csrf'))
        self.assertEqual(requests[3].get_header('Csrf-token'),'legacy-token')

    def test_csrf_404_reports_preflight_and_never_uploads(self):
        import io
        from urllib.error import HTTPError
        from churchtools_writeback import upload
        self.client.token='test-token'
        opener=Mock()
        def missing(route):
            return HTTPError(self.client.base+route,404,'Not found',{},io.BytesIO(b'{"message":"Not found."}'))
        opener.open.side_effect=[io.BytesIO(b'{}'),missing('/csrftoken'),missing('/csrf')]
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaisesRegex(ValueError,r'CSRF-Token abrufen.*HTTP 404.*GET /api/csrf'):
                upload(self.client,9,'Test.sng',self.new)
        self.assertEqual([c.args[0].get_method() for c in opener.open.call_args_list],['GET','GET','GET'])

    def test_missing_csrf_token_does_not_send_write(self):
        import io
        from churchtools_writeback import upload
        self.client.token='test-token'
        opener=Mock()
        opener.open.side_effect=[io.BytesIO(b'{}'),io.BytesIO(b'{"data":null}')]
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaisesRegex(ValueError,'CSRF-Token fehlt'):
                upload(self.client,9,'Test.sng',self.new)
        self.assertEqual(opener.open.call_count,2)

    def test_upload_404_is_distinguished_and_never_retried(self):
        import io
        from urllib.error import HTTPError
        from churchtools_writeback import upload
        self.client.token='test-token'
        opener=Mock()
        missing=HTTPError(self.client.base+'/files/song_arrangement/9',404,'Not found',{},io.BytesIO(b'{"message":"Not found."}'))
        opener.open.side_effect=[io.BytesIO(b'{}'),io.BytesIO(b'{"data":"test-csrf"}'),missing]
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaisesRegex(ValueError,r'SNG-Datei hochladen.*HTTP 404.*POST /api/files/song_arrangement/9'):
                upload(self.client,9,'Test.sng',self.new)
        self.assertEqual([c.args[0].get_method() for c in opener.open.call_args_list],['GET','GET','POST'])

    def test_read_404_names_the_arrangement_lookup(self):
        import io
        from urllib.error import HTTPError
        from churchtools_writeback import arrangement_target
        self.client.get.side_effect=HTTPError(self.client.base+'/songs/7/arrangements',404,'Not found',{},io.BytesIO(b'{}'))
        with self.assertRaisesRegex(ValueError,r'Song-Arrangement prüfen.*HTTP 404.*GET /api/songs/7/arrangements'):
            arrangement_target(self.client,self.origin)

    def test_delete_uses_same_authenticated_csrf_session(self):
        import io
        from churchtools_writeback import request
        self.client.token='test-token'
        opener=Mock()
        opener.open.side_effect=[io.BytesIO(b'{}'),io.BytesIO(b'{"data":"test-csrf"}'),io.BytesIO(b'')]
        with patch('urllib.request.build_opener',return_value=opener):
            request(self.client,'/files/10','DELETE')
        req=opener.open.call_args_list[-1].args[0]
        self.assertEqual(req.get_method(),'DELETE')
        self.assertTrue(req.full_url.endswith('/files/10'))
        self.assertEqual(req.get_header('Csrf-token'),'test-csrf')
