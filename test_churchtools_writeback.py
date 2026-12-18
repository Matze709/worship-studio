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
