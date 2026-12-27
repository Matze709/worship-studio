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
            self.assertEqual([r['kind'] for r in rows],['heading','image','presentation','media'])
            self.assertEqual([r['title'] for r in rows],['Event-Anhänge','Bild','Predigt','Audio'])
            self.assertEqual(len(warnings),1)
            self.assertTrue(Path(rows[1]['path']).exists())
            self.assertEqual(rows[3]['media_type'],'audio')
            self.assertEqual(Path(rows[3]['path']).read_bytes(),b'example')
        client.event_files.side_effect=OSError('unavailable')
        rows,warnings=import_event_attachments(client,42,'unused',None,None)
        self.assertEqual(rows,[])
        self.assertEqual(len(warnings),1)

    def test_attachment_registry_matches_every_local_media_type(self):
        from churchtools_client import ATTACHMENT_EXTENSIONS, attachment_limit, attachment_download_name
        from media_library import TYPES,AUDIO_TYPES,VIDEO_TYPES
        from download_confirmation import download_type
        self.assertEqual(ATTACHMENT_EXTENSIONS,TYPES|{'.sng'})
        for suffix in ATTACHMENT_EXTENSIONS:
            with self.subTest(suffix=suffix):
                self.assertEqual(attachment_metadata({'filename':'Datei'+suffix.upper(),'name':'Anhang','fileUrl':'/f'}),('Anhang',suffix,'/f'))
                self.assertNotEqual(download_type('Datei'+suffix.upper())[0],'Datei')
                if suffix in AUDIO_TYPES|VIDEO_TYPES:
                    self.assertGreater(attachment_limit(suffix),50*1024*1024)
        self.assertEqual(attachment_metadata({'filename':'Datei','fileName':'Playback.MP3','name':'Playback','url':'/f'}),('Playback','.mp3','/f'))
        self.assertEqual(attachment_download_name({'filename':'Datei','fileName':'Playback.MP3'},'Playback','.mp3'),'Playback.MP3')
        self.assertEqual(attachment_limit('.sng'),4*1024*1024)

    def test_agenda_all_media_formats_in_one_batch_and_persistent_files(self):
        import io,tempfile,zipfile
        from pathlib import Path
        from unittest.mock import Mock,patch
        from churchtools_client import import_agenda_files, ATTACHMENT_EXTENSIONS, attachment_limit
        from media_library import AUDIO_TYPES, VIDEO_TYPES, IMAGE_TYPES, catalog, media_row, validate_av
        from download_confirmation import DownloadSkipped
        client=ChurchTools('https://example.church.tools','token')
        formats=sorted(ATTACHMENT_EXTENSIONS)
        attachments=[{'filename':'Datei'+s.upper(),'fileUrl':'/file/'+s[1:]} for s in formats]
        attachments.extend([{'filename':'Nicht gewünscht.MP3','fileUrl':'/skip'},
                            {'filename':'Programm.exe','fileUrl':'/bad'}])
        pptx=io.BytesIO()
        with zipfile.ZipFile(pptx,'w') as archive:archive.writestr('ppt/presentation.xml','<presentation/>')
        payloads={s:(b'#Title=Testlied\n---\nVers 1\nSynthetischer Testtext' if s=='.sng' else
                     pptx.getvalue() if s=='.pptx' else ('Testbytes '+s).encode()) for s in formats}
        def batch(requests):
            self.assertEqual(set(requests),{'/file/'+s[1:] for s in formats}|{'/skip'})
            for suffix in formats:
                url='/file/'+suffix[1:];_,dest,options=requests[url]
                self.assertEqual(options['limit'],attachment_limit(suffix))
                dest.write_bytes(payloads[suffix])
            return {'/skip':DownloadSkipped()}
        with tempfile.TemporaryDirectory() as temp,patch.object(client,'download_batch',side_effect=batch) as download,patch('media_library.video_thumbnail',return_value=None):
            home=Path(temp)
            def image(src):
                dest=home/('bild'+src.suffix);dest.write_bytes(src.read_bytes());return dest
            presentation=Mock(return_value={'kind':'presentation','pages':['example.png']})
            # Return distinct dictionaries for each conversion.
            presentation.side_effect=lambda *a:{'kind':'presentation','pages':['example.png']}
            rows,warnings=import_agenda_files(client,[],42,True,home,image,presentation,attachment_files=attachments)
            download.assert_called_once()
            self.assertEqual(len(rows),len(formats)+1)
            self.assertEqual(warnings,['Programm.exe: Dateiformat nicht unterstützt.'])
            self.assertEqual(rows[0]['title'],'Event-Anhänge')
            for suffix,row in zip(formats,rows[1:]):
                with self.subTest(suffix=suffix):
                    self.assertTrue(row['churchtools_attachment'])
                    if suffix in AUDIO_TYPES|VIDEO_TYPES:
                        self.assertEqual(row['kind'],'media')
                        self.assertEqual(row['media_type'],'audio' if suffix in AUDIO_TYPES else 'video')
                        path=validate_av(row)
                        self.assertTrue(path.is_relative_to(home/'media'))
                        self.assertEqual(path.suffix,suffix)
                        self.assertEqual(path.read_bytes(),payloads[suffix])
                        self.assertEqual(media_row(path)['title'],'Datei')
                    elif suffix in IMAGE_TYPES:self.assertEqual(row['kind'],'image')
                    elif suffix=='.sng':
                        self.assertEqual(row['kind'],'song')
                        self.assertEqual(row['song']['sections'][0]['text'],'Synthetischer Testtext')
                    else:self.assertEqual(row['kind'],'presentation')
            self.assertEqual(len(catalog(home)),len(AUDIO_TYPES|VIDEO_TYPES))

    def test_mp3_wav_and_video_download_confirmation_and_selection(self):
        import io,tempfile,wave
        from pathlib import Path
        from unittest.mock import Mock,patch
        from churchtools_client import import_agenda_files
        from download_confirmation import DownloadBatch
        from audio_output import audio_duration
        wav=io.BytesIO()
        with wave.open(wav,'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(8000);audio.writeframes(b'\0\0'*400)
        payloads={'/mp3':b'Example MP3 bytes','/wav':wav.getvalue(),'/video':b'Example video bytes'}
        requested=[];approved=[]
        def confirm(info):
            self.assertIsInstance(info,DownloadBatch)
            self.assertEqual([f.name for f in info.files],['Ehre sei Gott - Playback.mp3','Test.WAV','Film.M4V'])
            self.assertEqual([m for m,p in requested],['HEAD']*3)
            approved.append(True)
            return (0,1)
        client=ChurchTools('https://example.church.tools','token',confirm_download=confirm)
        def request(req,timeout):
            path=req.full_url.removeprefix('https://example.church.tools')
            method=req.get_method();requested.append((method,path))
            if method=='GET':self.assertTrue(approved)
            response=io.BytesIO(payloads[path] if method=='GET' else b'')
            response.headers={'Content-Type':'application/octet-stream','Content-Length':str(len(payloads[path]))}
            return response
        opener=Mock();opener.open.side_effect=request
        files=[{'filename':name,'fileUrl':path} for name,path in zip(
            ('Ehre sei Gott - Playback.mp3','Test.WAV','Film.M4V'),payloads)]
        with tempfile.TemporaryDirectory() as temp,patch('urllib.request.build_opener',return_value=opener):
            rows,warnings=import_agenda_files(client,[],42,True,temp,Mock(),Mock(),attachment_files=files)
            self.assertEqual(warnings,[])
            self.assertEqual([r['title'] for r in rows],['Event-Anhänge','Ehre sei Gott - Playback','Test'])
            self.assertEqual([r['media_type'] for r in rows[1:]],['audio','audio'])
            self.assertEqual(Path(rows[1]['path']).read_bytes(),payloads['/mp3'])
            self.assertAlmostEqual(audio_duration(rows[2]),.05)
            self.assertEqual(requested,[('HEAD','/mp3'),('HEAD','/wav'),('HEAD','/video'),('GET','/mp3'),('GET','/wav')])
            # A subsequent portable-plan export must retain the downloaded
            # audio independent of the original media library.
            from plan_transfer import save_package,load_plan
            archive=Path(temp)/'Ablauf.zip'
            save_package(archive,rows)
            for row in rows[1:]:Path(row['path']).unlink()
            restored=load_plan(archive,Path(temp)/'other-computer')
            self.assertEqual(Path(restored[1]['path']).read_bytes(),payloads['/mp3'])
            self.assertAlmostEqual(audio_duration(restored[2]),.05)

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

    def test_import_default_is_only_applied_to_unqualified_references(self):
        from app import ALIASES
        from churchtools_client import sermon_references,reference_with_import_default
        versions=['Schlachter 2000','Luther 1912']
        default='Luther 1912'
        refs,warnings=sermon_references(
            'Johannes 14,27\nLukas 2:10-14 (SCH2000)\nRömerbrief 1:18-20\nAus Schlachter 2000\n'
            'Offenbarung 6:16-17\nRömerbrief 3:23 (Unbekannt)\nJohannes 3:16-17\n1. Johannes 1:8-9',
            ALIASES,versions,default_translation=default)
        self.assertEqual(refs,['Johannes 14,27 (Schlachter 2000)','Lukas 2:10-14 (Schlachter 2000)',
            'Römerbrief 1:18-20 (Schlachter 2000)','Offenbarung 6:16-17 (Luther 1912)',
            'Römerbrief 3:23 (Unbekannt)','Johannes 3:16-17 (Luther 1912)','1. Johannes 1:8-9 (Luther 1912)'])
        self.assertIn('Bibelübersetzung nicht installiert: Unbekannt',warnings)
        for note in ['Johannes 3,16 SCH2000','Johannes 3,16 Aus Schlachter 2000']:
            refs,warnings=sermon_references(note,ALIASES,versions,default_translation=default)
            self.assertEqual(refs,['Johannes 3,16 (Schlachter 2000)'])
            self.assertFalse(warnings)
        for note in ['Johannes 3,16 (Unbekannt)','Johannes 3,16\nAus Unbekannt','Johannes 3,16 Aus Unbekannt']:
            refs,warnings=sermon_references(note,ALIASES,versions,default_translation=default)
            self.assertEqual(refs,['Johannes 3,16 (Unbekannt)'])
            self.assertTrue(warnings)
        self.assertEqual(reference_with_import_default('Johannes 3,16 Unbekannt 2000',default),'Johannes 3,16 Unbekannt 2000')
        self.assertEqual(reference_with_import_default('Johannes 3,16',''),'Johannes 3,16')
        self.assertEqual(reference_with_import_default('1. Johannes 1:8-9; Lukas 2,10 (Schlachter 2000)',default),
                         '1. Johannes 1:8-9 (Luther 1912); Lukas 2,10 (Schlachter 2000)')

    def test_sermon_translation_aliases_with_actual_module_names(self):
        from app import ALIASES,bible
        from bible_import import translation_catalog,save_translation
        from churchtools_client import sermon_references
        import sqlite3
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            save_translation(db,'Meine Schlachter Bibel',{'title':'German SCH2000 Schlachter 2000','copyright':'','source':''},
                             [(66,1,7,'Testvers 7'),(66,1,8,'Testvers 8')])
            db.execute('INSERT INTO verses VALUES(?,?,?,?,?)',('Luther 1912',66,1,7,'Nicht gewählte Übersetzung'))
            versions=translation_catalog(db)
            for note in ('Offenbarung 1:7-8 SCH2000','Offb. 1:7–8 [SLT 2000]','Offenbarung 1:7−8 (Schlachter-2000)',
                         '<p>Offenbarung&nbsp;1:7–8 <strong>SCH</strong>&nbsp;2000</p>','Offenbarung 1:7-8\nSCH2000',
                         'Offenbarung 1:7-8 Aus SCHL2000','Offb.1:7-8 - SCH2000','Offb. 1:7-8, SCH2000'):
                with self.subTest(note=note):
                    agenda={'_sermon_group_ids':['7'],'items':[{'type':'text','title':'Einleitung','serviceGroupNotes':[{'serviceGroupId':7,'note':note}]}]}
                    warnings=[]
                    rows=agenda_rows(agenda,book_aliases=ALIASES,versions=versions,default_translation='Luther 1912',sermon_warnings=warnings)
                    self.assertEqual(len(rows),2)
                    self.assertEqual(rows[1]['reference'],'Offenbarung 1:7-8 (Meine Schlachter Bibel)')
                    self.assertEqual([body for _,body in bible(db,rows[1]['reference'],'Luther 1912')],['7  Testvers 7','8  Testvers 8'])
                    self.assertEqual(warnings,[])
        finally:db.close()

    def test_sermon_translation_aliases_no_silent_fallback(self):
        from app import ALIASES
        from churchtools_client import sermon_references
        versions=['Schlachter 1951','Schlachter 2000','Luther 1912','Luther 2017',
                  'Elberfelder 1905 Darby Unrevidierte Elberfelder','Neue Genfer Übersetzung','Hoffnung für alle','NeÜ Bibel.heute','Einheitsübersetzung 2016']
        for alias,expected in [('SLT2000','Schlachter 2000'),('SCH51','Schlachter 1951'),('LU17','Luther 2017'),
                               ('LUT1912','Luther 1912'),('ELB05',versions[4]),('NGÜ',versions[5]),('HFA',versions[6]),
                               ('NEÜ',versions[7]),('EÜ 2016',versions[8])]:
            with self.subTest(alias=alias):
                refs,warnings=sermon_references('1Joh 1:8-9 '+alias,ALIASES,versions,default_translation='Luther 1912')
                self.assertEqual(refs,['1. Johannes 1:8-9 ('+expected+')'])
                self.assertEqual(warnings,[])
        for alias in ('LUT','SCH','ELB2006','LUT1984','XYZ2020'):
            refs,warnings=sermon_references('Offenbarung 1:7-8 '+alias,ALIASES,versions,default_translation='Luther 1912')
            self.assertEqual(refs,['Offenbarung 1:7-8 ('+alias+')'])
            self.assertTrue(warnings)
        refs,warnings=sermon_references('Offenbarung 1:7-8\nBitte aus Luther lesen',ALIASES,versions,default_translation='Luther 1912')
        self.assertEqual(refs,['Offenbarung 1:7-8 (Luther 1912)'])
        self.assertFalse(warnings)
        self.assertEqual(sermon_references('Offenbarung 1:7-8 bitte Mikrofon vorbereiten',ALIASES,versions)[0],[])

    def test_sermon_verse_parts_keep_entire_list_and_trailing_translation(self):
        from app import ALIASES,bible
        from churchtools_client import sermon_references,reference_with_import_default
        import sqlite3
        versions=['Schlachter 2000','Luther 1912']
        # The reference which used to break the pending list is in the
        # middle, before the translation for the entire sermon note.
        note=('Lukas 21,25-33\nLukas 21, 25-26\nLukas 21, 27\nDaniel 7, 13-14\n'
              'Lukas 21, 28\nLukas 21, 29-31\nLukas 1, 26-38\nLukas 1, 32b-33\nLukas 1, 38\n\nSchlachter 2000')
        agenda={'_sermon_group_ids':['7'],'items':[{'type':'text','title':'Predigt',
            'serviceGroupNotes':[{'serviceGroupId':7,'note':note}]}]}
        warnings=[]
        rows=agenda_rows(agenda,book_aliases=ALIASES,versions=versions,default_translation='Luther 1912',sermon_warnings=warnings)
        self.assertEqual(len(rows),10)
        self.assertTrue(all(r['reference'].endswith('(Schlachter 2000)') for r in rows[1:]))
        self.assertEqual(rows[-2]['reference'],'Lukas 1,32b-33 (Schlachter 2000)')
        self.assertIn('32b-33',rows[-2]['title'])
        self.assertEqual(len(warnings),1)
        self.assertIn('vollständige Verse',warnings[0])
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(versions[0],42,1,n,f'Testvers {n}') for n in (32,33)])
            self.assertEqual(bible(db,rows[-2]['reference'],versions[1]),[
                ('Lukas 1,32 · Schlachter 2000','32  Testvers 32'),('Lukas 1,33 · Schlachter 2000','33  Testvers 33')])
        for raw in ('Lukas 1,32a','Lukas 1,32B','Lukas 1,32-33b','Lukas 1,32a–33b','Lukas 1,32 b-33 A'):
            with self.subTest(reference=raw):
                refs,warnings=sermon_references(raw+' SCH2000',ALIASES,versions,default_translation=versions[1])
                self.assertEqual(refs,[raw.replace('–','-')+' (Schlachter 2000)'])
                self.assertTrue(warnings)
                self.assertEqual(reference_with_import_default(raw,versions[1]),raw+' (Luther 1912)')
        refs,warnings=sermon_references('Lukas 1,32c-33',ALIASES,versions)
        self.assertEqual(refs,[])

    def test_ct_agenda_uses_selected_version_and_pins_it_for_later(self):
        from app import ALIASES,bible
        import sqlite3
        versions=['Schlachter 2000','Luther 1912']
        agenda={'_sermon_group_ids':['7'],'items':[
            {'type':'text','title':'Einleitung','serviceGroupNotes':[{'serviceGroupId':7,'note':'Johannes 14,27'}]},
            {'type':'text','title':'Predigt','serviceGroupNotes':[{'serviceGroupId':7,'note':'Lukas 2:10-14\nRömerbrief 1:18-20\nOffenbarung 6:16-17\nRömerbrief 3:23\nJohannes 3:16-17\n1. Johannes 1:8-9'}]},
            {'type':'text','title':'Bibel: Johannes 3,16 (SCH2000)'},
            {'type':'text','title':'Bibel: Johannes 3,16'}]}
        rows=agenda_rows(agenda,book_aliases=ALIASES,versions=versions,default_translation='Luther 1912')
        refs=[r['reference'] for r in rows if r['kind']=='bible_reference']
        self.assertEqual(len(refs),9)
        self.assertTrue(all(r.endswith('(Luther 1912)') for r in refs[:7]))
        self.assertEqual(refs[-2:],['Johannes 3,16 (Schlachter 2000)','Johannes 3,16 (Luther 1912)'])
        self.assertEqual(len(agenda_rows(agenda,book_aliases=ALIASES,versions=versions,default_translation='Luther 1912',include_sermon=False)),4)
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(v,43,3,16,v) for v in versions])
            self.assertEqual(bible(db,refs[-1],'Schlachter 2000')[0][1],'16  Luther 1912')
            self.assertEqual(bible(db,refs[-2],'Luther 1912')[0][1],'16  Schlachter 2000')
        finally:db.close()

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
            self.assertEqual(requests['/neu'][2]['name'],'Abweichender Dateiname.SNG')
            self.assertEqual(requests['/neu'][2]['song_title'],'Lokaler Titel')
            self.assertEqual(requests['/bild'][2]['name'],'Bild.png')
            self.assertEqual(requests['/bild'][2]['song_title'],'')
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
            self.assertEqual(rows[0]['churchtools_origin']['filename'],'Abweichender Dateiname.SNG')
            self.assertIsNone(rows[2]['song'])
            self.assertTrue(warnings)
            self.assertEqual(extra[1]['title'],'Bild')
