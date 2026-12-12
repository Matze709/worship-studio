import unittest, tempfile, zipfile
from pathlib import Path
from importer import import_path, song, schedule
class Tests(unittest.TestCase):
    def test_song(self):
        s=song(b'#Title=Test\n#VerseOrder=Chorus,Vers 1,Chorus\n---\nChorus\nRefrain:\nText\n---\nVers 1\nVers 1:\nWorte')
        self.assertEqual(s['sections'][0]['text'],'Text'); self.assertEqual(len(s['order']),3)
    def test_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('Schedule.col',"object X\n items = <\n item\n Caption = 'Test'\n FileName = 'Test.sng'\n end\n item\n Caption = 'Bibel: Johannes 3,16'\n end>\nend")
                z.writestr('Songs/Test.sng','#Title=Test\n---\nVerse 1\nText')
            r=import_path(p); self.assertEqual(len(r),2); self.assertEqual(r[0]['song']['metadata']['Title'],'Test'); self.assertEqual(r[1]['kind'],'bible_reference')
    def test_missing(self):
        r=schedule(b"item\n Caption = 'Test'\n FileName = 'missing.sng'\n end",lambda n:None); self.assertIn('warning',r[0])
if __name__=='__main__': unittest.main()
