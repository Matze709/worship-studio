import unittest
from churchtools_client import ChurchTools, agenda_rows, attachment_metadata, import_event_attachments

class ChurchToolsTests(unittest.TestCase):
    def test_https(self):
        self.assertEqual(ChurchTools('https://example.church.tools/api','token').base,'https://example.church.tools/api')
        for url in ('http://example.church.tools','https://user@example.church.tools','https://example.church.tools/other'):
            with self.assertRaises(ValueError):ChurchTools(url,'token')
    def test_agenda(self):
        song={'metadata':{'Title':'Lied'},'sections':[],'order':[]}
        rows=agenda_rows({'items':[{'type':'header','title':'Beginn'},{'type':'song','song':{'name':'Lied'}},{'type':'song','title':'Fehlt'},{'type':'text','title':'Bibel: Joh 3,16'}]},lambda t:song if t=='Lied' else None)
        self.assertEqual([r['kind'] for r in rows],['heading','song','song','bible_reference'])
        self.assertEqual(rows[1]['song'],song)
        self.assertIn('warning',rows[2])
    def test_empty(self):
        with self.assertRaises(ValueError):agenda_rows({'items':[]})

    def test_attachment_listing(self):
        from unittest.mock import patch
        client=ChurchTools('https://example.church.tools','token')
        with patch.object(client,'get',return_value=[]) as get:
            self.assertEqual(client.event_files(42),[])
            get.assert_called_once_with('/files/service/42')
    def test_attachment_metadata_and_security(self):
        self.assertEqual(attachment_metadata({'filename':'Bild.JPG','name':'Bild','fileUrl':'/download/1'}),('Bild','.jpg','/download/1'))
        self.assertIsNone(attachment_metadata({'filename':'https://external.test/a.png','fileUrl':'https://external.test/a.png'}))
        client=ChurchTools('https://example.church.tools','token')
        for url in ('https://external.test/a.png','http://example.church.tools/a.png','https://user@example.church.tools/a.png','//external.test/a.png'):
            with self.assertRaises(ValueError):client.download_file(url,'unused')
    def test_attachment_import_order_and_partial_failure(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        client=Mock()
        client.event_files.return_value=[
            {'filename':'Bild.png','fileUrl':'/a'},
            {'filename':'Predigt.pdf','fileUrl':'/b'},
            {'filename':'Audio.mp3','fileUrl':'/c'},
            {'filename':'Defekt.jpg','fileUrl':'/d'}]
        def download(url,path,limit,**kwargs):
            if url=='/d':raise OSError('download failed')
            path.write_bytes(b'example')
            return 7
        client.download_file.side_effect=download
        with tempfile.TemporaryDirectory() as temp:
            def image(path):
                target=Path(temp)/'stored.png';target.write_bytes(path.read_bytes());return target
            def presentation(path,home):
                return {'kind':'presentation','pages':['stored-page.png']}
            rows,warnings=import_event_attachments(client,42,temp,image,presentation)
            self.assertEqual([r['kind'] for r in rows],['heading','image','presentation'])
            self.assertEqual([r['title'] for r in rows],['Event-Anhänge','Bild','Predigt'])
            self.assertEqual(len(warnings),2)
            self.assertTrue(Path(rows[1]['path']).exists())
        client.event_files.side_effect=OSError('unavailable')
        rows,warnings=import_event_attachments(client,42,'unused',None,None)
        self.assertEqual(rows,[])
        self.assertEqual(len(warnings),1)

    def test_attachment_session_retry_and_redirect(self):
        import io,tempfile
        from pathlib import Path
        from unittest.mock import patch,Mock
        from urllib.error import HTTPError
        confirm=Mock(return_value=True)
        client=ChurchTools('https://example.church.tools','token',confirm_download=confirm)
        def response(data,kind,size=None):
            obj=io.BytesIO(data);obj.headers={'Content-Type':kind}
            if size is not None:obj.headers['Content-Length']=str(size)
            return obj
        opener=Mock()
        opener.open.side_effect=[
            HTTPError('https://example.church.tools/file',403,'Forbidden',{},None),
            response(b'{}','application/json'),
            HTTPError('https://example.church.tools/file',302,'Redirect',{'Location':'/download/1'},None),
            response(b'','image/jpeg',5),
            HTTPError('https://example.church.tools/file',302,'Redirect',{'Location':'/download/1'},None),
            response(b'image','image/jpeg',5)]
        with tempfile.TemporaryDirectory() as temp,patch('urllib.request.build_opener',return_value=opener):
            dest=Path(temp)/'image.jpg'
            self.assertEqual(client.download_file('file',dest),5)
            self.assertEqual(dest.read_bytes(),b'image')
            requests=[(call.args[0].get_method(),call.args[0].full_url) for call in opener.open.call_args_list]
            self.assertEqual(requests,[('HEAD','https://example.church.tools/file'),('GET','https://example.church.tools/api/whoami?with_session=true'),
                ('HEAD','https://example.church.tools/file'),('HEAD','https://example.church.tools/download/1'),
                ('GET','https://example.church.tools/file'),('GET','https://example.church.tools/download/1')])
            confirm.assert_called_once()
            self.assertEqual(confirm.call_args.args[0].size,5)
            self.assertEqual(confirm.call_args.args[0].resolved_source,'https://example.church.tools/download/1')
        opener.reset_mock();confirm.reset_mock()
        opener.open.side_effect=HTTPError('https://example.church.tools/file',302,'Redirect',{'Location':'https://external.test/file'},None)
        with patch('urllib.request.build_opener',return_value=opener):
            with self.assertRaises(ValueError):client.download_file('/file','unused')
        self.assertEqual(opener.open.call_count,1);confirm.assert_not_called()

    def test_paginated_songs_and_arrangement_files(self):
        from unittest.mock import patch
        client=ChurchTools('https://example.church.tools','token')
        with patch.object(client,'get_response',side_effect=[
            {'data':[{'id':1,'name':'A'}],'meta':{'pagination':{'lastPage':2}}},
            {'data':[{'id':2,'name':'B'}],'meta':{'pagination':{'lastPage':2}}}
        ]) as get:
            self.assertEqual([x['id'] for x in client.songs()],[1,2])
            self.assertEqual(get.call_count,2)
        from urllib.error import HTTPError
        with patch.object(client,'get',return_value=[{'id':3,'name':'Standard','files':[{'filename':'Text.sng','fileUrl':'/b'}]}]) as get:
            self.assertEqual(client.song_files({'id':1}),[('Standard · Text.sng','/b')])
            get.assert_called_once_with('/songs/1/arrangements')
        with patch.object(client,'get',side_effect=[
            [{'id':3,'name':'Standard'}],
            {'id':3,'files':[]},
            [{'filename':'Chords.pdf','fileUrl':'/a'},{'filename':'Text.SNG','fileUrl':'/b'}]
        ]) as get:
            self.assertEqual(client.song_files({'id':1}),[('Standard · Text.SNG','/b')])
            self.assertEqual(get.call_args.args[0],'/files/song_arrangement/3')
        with patch.object(client,'get',return_value=[{'id':3,'name':'Standard','links':[{'filename':'Text.sng','fileUrl':'/b'},{'filename':'Extern.sng','fileUrl':'https://external.test/a.sng'}]}]):
            self.assertEqual(client.song_files({'id':1}),[('Standard · Text.sng','/b')])
        def forbidden(path):
            raise HTTPError('https://example.church.tools/api'+path,403,'Forbidden',{},None)
        with patch.object(client,'get',side_effect=forbidden):
            with self.assertRaisesRegex(ValueError,'HTTP 403'):client.song_files({'id':1})

    def test_sermon_column_references(self):
        from churchtools_client import sermon_references
        aliases={'lukas':42,'johannes':43}
        versions=['Schlachter 2000','Luther 1912']
        refs,warnings=sermon_references('<p>Lukas 1,13<br>Aus SCHLACHTER2000</p>',aliases,versions)
        self.assertEqual(refs,['Lukas 1,13 (Schlachter 2000)'])
        self.assertEqual(warnings,[])
        refs,warnings=sermon_references('Lukas 1,13; Johannes 3,16-18\nAus Luther 1912\nBitte Mikrofon vorbereiten',aliases,versions)
        self.assertEqual(refs,['Lukas 1,13 (Luther 1912)','Johannes 3,16-18 (Luther 1912)'])
        self.assertEqual(warnings,[])
        refs,warnings=sermon_references('Lukas 1,13\nAus Unbekannt',aliases,versions)
        self.assertEqual(refs,['Lukas 1,13 (Unbekannt)'])
        self.assertTrue(warnings)
        agenda={'_sermon_group_ids':['7'],'items':[{'type':'text','title':'Einleitung','serviceGroupNotes':[{'serviceGroupId':7,'note':'Lukas 1,13\nAus SCHLACHTER2000'},{'serviceGroupId':8,'note':'Johannes 3,16'}]}]}
        rows=agenda_rows(agenda,book_aliases=aliases,versions=versions)
        self.assertEqual([r['kind'] for r in rows],['heading','bible_reference'])
        self.assertEqual(rows[1]['reference'],'Lukas 1,13 (Schlachter 2000)')
        self.assertEqual(len(agenda_rows(agenda)),1)

    def test_sermon_group_resolution(self):
        from unittest.mock import patch
        client=ChurchTools('https://example.church.tools','token')
        with patch.object(client,'agenda',return_value={'items':[]}),patch.object(client,'get',return_value=[{'id':7,'name':'Predigt'},{'id':8,'name':'Technik'}]) as get:
            self.assertEqual(client.agenda_with_sermon(42)['_sermon_group_ids'],['7'])
            get.assert_called_once_with('/servicegroups')

    def test_import_uses_selected_arrangement_and_one_batch(self):
        from unittest.mock import Mock,patch
        from churchtools_client import import_agenda_files
        from pathlib import Path
        import tempfile
        client=ChurchTools('https://example.church.tools','token')
        rows=agenda_rows({'items':[
            {'type':'song','song':{'songId':7,'name':'Lokaler Titel','arrangementId':9}},
            {'type':'song','song':{'songId':7,'name':'Lokaler Titel','arrangementId':9}},
            {'type':'song','song':{'songId':8,'name':'Fehlt','arrangementId':11}}]})
        rows[0]['song']={'metadata':{'Title':'Veraltete lokale Kopie'}}
        def get(path):
            if path=='/songs/7/arrangements':
                return [{'id':8,'files':[{'filename':'Alt.sng','fileUrl':'/alt'}]},
                        {'id':9,'files':[{'filename':'Abweichender Dateiname.SNG','fileUrl':'/neu'}]}]
            return []
        def batch(requests):
            self.assertEqual(set(requests),{'/neu','/bild'})
            requests['/neu'][1].write_bytes(b'#Title=CT\n---\nVers 1\nAktueller Text')
            requests['/bild'][1].write_bytes(b'image')
            return {}
        with tempfile.TemporaryDirectory() as tmp,patch.object(client,'get',side_effect=get),patch.object(client,'event_files',return_value=[{'filename':'Bild.png','fileUrl':'/bild'}]),patch.object(client,'download_batch',side_effect=batch) as download:
            def image(src):
                target=Path(tmp)/'bild.png';target.write_bytes(src.read_bytes());return target
            extra,warnings=import_agenda_files(client,rows,1,True,tmp,image,None)
            download.assert_called_once()
            self.assertEqual(rows[0]['song']['sections'][0]['text'],'Aktueller Text')
            self.assertEqual(rows[1]['song'],rows[0]['song'])
            self.assertEqual(rows[0]['churchtools_origin']['arrangement_id'],9)
            self.assertIsNone(rows[2]['song'])
            self.assertTrue(warnings)
            self.assertEqual(extra[1]['title'],'Bild')
