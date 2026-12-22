import unittest, tempfile, zipfile
from pathlib import Path
from importer import import_path, song, schedule, churchtools_headings, missing_songs, decode, normalize_text, property_value
class Tests(unittest.TestCase):
    def test_umlauts_and_encodings(self):
        title='Grüße, ÄÖÜ äöü ß'
        source='#Title='+title+'\n---\nVers 1\nSchön, größer, für alle.'
        for encoding in ('utf-8','utf-8-sig','cp1252','utf-16','utf-16-le','utf-16-be','utf-32'):
            item=song(source.encode(encoding))
            self.assertEqual(item['metadata']['Title'],title)
            self.assertEqual(item['sections'][0]['text'],'Schön, größer, für alle.')
        self.assertEqual(normalize_text('Gru\u0308ße'),'Grüße')
        self.assertEqual(normalize_text('GrÃ¼ÃŸe'),'Grüße')
        self.assertEqual(normalize_text('ÄÖÜ äöü ß – é'),'ÄÖÜ äöü ß – é')
        self.assertEqual(property_value("'Gr'#252#223'e'"),'Grüße')
        self.assertEqual(property_value("'F'#$FC'r'"),'Für')
        self.assertEqual(property_value("'Er sagt ''Hallo'''"),"Er sagt 'Hallo'")
        self.assertEqual(property_value('clBlue'),'clBlue')
        col="item\n Caption = 'Gr'#252#223'e'\n FileName = 'Gr'#252#223'e.sng'\n end>"
        rows=schedule(col.encode('ascii'),lambda filename:source.encode('utf-8') if filename=='Grüße.sng' else None)
        self.assertEqual(rows[0]['title'],'Grüße')
        self.assertEqual(rows[0]['song']['metadata']['Title'],title)
    def test_song(self):
        s=song(b'#Title=Test\n#VerseOrder=Chorus,Vers 1,Chorus\n---\nChorus\nRefrain:\nText\n---\nVers 1\nVers 1:\nWorte')
        self.assertEqual(s['sections'][0]['text'],'Text'); self.assertEqual(len(s['order']),3)
    def test_delphi_concatenated_properties(self):
        self.assertEqual(property_value("'A+B' +\n ' Gr'#252'ße.s' +\r\n 'ng'"),'A+B Grüße.sng')
        self.assertEqual(property_value("'A' ++ 'B'"),"'A' ++ 'B'")
        self.assertEqual(property_value("'A' +"),"'A' +")
        col="""item
 Caption =
   'Lied: T'#252'r' +
   ' zu T'#252'r'
 Color = clBlue
 Props = []
 FileName =
   'Songs\\Weihnachtsmusical_2026_S' +
   'ongBeamer_sichtbar\\T'#252'r.s' +
   'ng'
end
item
 Caption = 'Weiterer Punkt'
end>"""
        for line_end in ('\n','\r\n'):
            calls=[]
            rows=schedule(col.replace('\n',line_end).encode('ascii'),lambda name:calls.append(name))
            self.assertEqual(calls,['Songs\\Weihnachtsmusical_2026_SongBeamer_sichtbar\\Tür.sng'])
            self.assertEqual(rows[0]['title'],'Lied: Tür zu Tür')
            self.assertEqual(rows[0]['kind'],'song')
            self.assertIn('warning',rows[0])
            self.assertEqual(rows[0]['properties']['Color'],'clBlue')
            self.assertEqual(rows[1]['kind'],'note')
    def test_double_dash_named_sections(self):
        from importer import normalize_song_sections, section_pages
        raw=b'#Title=Test\n---\nVers 1\nZeile A\nZeile B\n--\nVers 2\nZeile C\n--\nRefrain\nZeile D\n--\nVers 3\nZeile E'
        result=song(raw)
        self.assertEqual(result['order'],['Vers 1','Vers 2','Refrain','Vers 3'])
        self.assertEqual([p['text'] for p in result['sections']],['Zeile A\nZeile B','Zeile C','Zeile D','Zeile E'])
        self.assertEqual(normalize_song_sections(result),result)
        self.assertEqual(song(raw.replace(b'---',b'--')),result)
        legacy={'metadata':{'Title':'Test'},'sections':[{'label':'Vers 1','text':'A\n--\nVers 2\nB'}],'order':['Vers 1']}
        self.assertEqual(normalize_song_sections(legacy)['order'],['Vers 1','Vers 2'])
        self.assertEqual(section_pages('A\n--\nB\nC'),['A\nB\nC'])
        self.assertEqual(section_pages('A\n--\nB\nC',2),['A\nB','C'])
        self.assertEqual(section_pages('A -- B'),['A -- B'])
    def test_double_dash_explicit_order(self):
        raw=b'#Title=Test\n#VerseOrder=Vers 1,Chorus,Vers 2,Chorus\n---\nVers 1\nA\n--\nVers 2\nB\n--\nChorus\nC'
        result=song(raw)
        self.assertEqual(result['order'],['Vers 1','Chorus','Vers 2','Chorus'])
        self.assertFalse(result['warnings'])
        self.assertEqual([p['label'] for p in result['sections']],['Vers 1','Vers 2','Chorus'])
    def test_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('Schedule.col',"object X\n items = <\n item\n Caption = 'Test'\n FileName = 'Test.sng'\n end\n item\n Caption = 'Bibel: Johannes 3,16'\n end>\nend")
                z.writestr('Songs/Test.sng','#Title=Test\n---\nVerse 1\nText')
            r=import_path(p); self.assertEqual(len(r),2); self.assertEqual(r[0]['song']['metadata']['Title'],'Test'); self.assertEqual(r[1]['kind'],'bible_reference')
    def test_churchtools_headings(self):
        rows=[{'kind':'note','title':'Einleitung','properties':{'Color':'clBlack'}},
              {'kind':'note','title':'Ansagen'},
              {'kind':'note','title':'  EINLEITUNG  ','properties':{'Color':'16711920'}},
              {'kind':'song','title':'Lied','warning':'fehlt'},
              {'kind':'note','title':'Einleitung'},
              {'kind':'bible_reference','title':'Bibel','reference':'Joh 3,16'},
              {'kind':'media','title':'Predigt'},
              {'kind':'note','title':'Predigt'},
              {'kind':'note','title':'Predigt und Gebet'},
              {'kind':'song','title':'Lied','warning':'fehlt'}]
        result=churchtools_headings(rows)
        self.assertEqual([r['title'] for r in result],['Einleitung','Ansagen','Lied','Einleitung','Bibel','Predigt','Predigt und Gebet','Lied'])
        self.assertEqual([r['kind'] for r in result],['heading','heading','song','heading','bible_reference','heading','heading','song'])
        self.assertFalse(result[0]['project'])
        self.assertEqual(result[0]['merged_properties'],[{'Color':'16711920'}])
        self.assertEqual(result[2]['warning'],'fehlt')
        self.assertEqual(rows[0]['kind'],'note')
    def test_detect_and_override(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            col="item\n Caption = 'Predigt'\n end\n item\n Caption = 'Predigt'\n end>"
            p=root/'Schedule.col';p.write_text(col,encoding='utf-8')
            self.assertEqual(len(import_path(p)),1)
            self.assertEqual(import_path(p)[0]['kind'],'heading')
            self.assertEqual(len(import_path(p,churchtools=False)),2)
            q=root/'Original.col';q.write_text(col,encoding='utf-8')
            self.assertEqual(import_path(q)[0]['kind'],'note')
            self.assertEqual(import_path(q,churchtools=True)[0]['kind'],'heading')
            z=root/'CT.zip'
            with zipfile.ZipFile(z,'w') as archive:archive.writestr('Service/Schedule.col',col)
            self.assertEqual(len(import_path(z)),1)
            self.assertEqual(import_path(z)[0]['kind'],'heading')
    def test_missing_arrangement_and_blue_song(self):
        col="item\n Caption = 'Lied A - Sonder-Arrangement'\n end\n item\n Caption = 'Lied B'\n Color = clBlue\n end\n item\n Caption = 'Predigt'\n Color = clBlack\n end\n item\n Caption = 'Bild'\n Color = clBlue\n FileName = 'bild.png'\n end\n item\n Caption = 'Lied C'\n FileName = 'bad.sng'\n end>"
        rows=churchtools_headings(schedule(col.encode(),lambda n:b'not a song',churchtools=True))
        self.assertEqual([r['kind'] for r in rows],['song','song','heading','heading','song'])
        self.assertEqual(len(missing_songs(rows)),3)
        self.assertTrue(all('warning' in r for r in missing_songs(rows)))
    def test_missing(self):
        r=schedule(b"item\n Caption = 'Test'\n FileName = 'missing.sng'\n end",lambda n:None); self.assertIn('warning',r[0])
if __name__=='__main__': unittest.main()
