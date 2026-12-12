import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from song_folder import init_folder_index,scan_folder,library_entries,recover_missing_songs

class FolderTests(unittest.TestCase):
    def test_persistent_folder(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/'Lieder';root.mkdir();sub=root/'Unterordner';sub.mkdir()
            p=sub/'A.SNG';p.write_text('#Title=Testlied\n---\nVers 1\nTesttext',encoding='utf-8')
            (root/'ignored.txt').write_text('Text')
            db=sqlite3.connect(base/'library.sqlite')
            db.execute('CREATE TABLE songs(title TEXT PRIMARY KEY,data TEXT)')
            init_folder_index(db)
            count,errors=scan_folder(db,str(root));self.assertEqual((count,errors),(1,[]))
            self.assertEqual(len(library_entries(db,str(root),'testtext')),1)
            db.close()
            db=sqlite3.connect(base/'library.sqlite')
            self.assertEqual(len(library_entries(db,str(root))),1)
            self.assertEqual(library_entries(db,str(root))[0][0],'Testlied')
            with db:db.execute('INSERT INTO songs VALUES(?,?)',('Testlied',json.dumps({'edited':True})))
            self.assertEqual(library_entries(db,str(root))[0][2],'Intern')
            with db:db.execute('DELETE FROM songs')
            root.rename(base/'Offline')
            with self.assertRaises(OSError):scan_folder(db,str(root))
            self.assertEqual(len(library_entries(db,str(root))),1)
            (base/'Offline').rename(root);p.unlink()
            self.assertEqual(scan_folder(db,str(root)),(0,[]))
            self.assertEqual(library_entries(db,str(root)),[])
            db.close()

    def test_recover_missing_songs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'Lieder';root.mkdir()
            for rel,title in [('Unterordner/Datei A.SNG','Lied A'),('B.sng','Lied B'),('Alt/C.sng','Lied C'),('Neu/C.sng','Lied C')]:
                p=root/rel;p.parent.mkdir(exist_ok=True)
                p.write_text('#Title='+title+'\n---\nVers 1\nTesttext',encoding='utf-8')
            db=sqlite3.connect(':memory:');init_folder_index(db)
            self.assertEqual(scan_folder(db,str(root)),(4,[]))
            def missing(title,filename=''):
                return {'kind':'song','title':title,'properties':{'FileName':filename},'warning':'Fehlt'}
            rows=[missing('Unterschiedlicher Titel','Songs\\Datei A.sng'),
                  missing('Lied B - Standard-Arrangement'),
                  missing('Lied C','C.sng'),
                  missing('Unbekannt'),
                  missing('Lied B - Sonder-Arrangement'),
                  missing('Lied C','Neu/C.sng'),
                  {'kind':'heading','title':'Lied B'},
                  {'kind':'song','title':'Schon geladen','song':{'existing':True}}]
            self.assertEqual(recover_missing_songs(db,str(root),rows),3)
            self.assertEqual(rows[0]['song']['metadata']['Title'],'Lied A')
            self.assertEqual(rows[1]['song']['metadata']['Title'],'Lied B')
            self.assertNotIn('warning',rows[1])
            self.assertIn('Mehrere',rows[2]['warning'])
            self.assertNotIn('song',rows[2])
            self.assertNotIn('song',rows[3])
            self.assertNotIn('song',rows[4])
            self.assertTrue(rows[5]['resolved_file'].endswith(str(Path('Neu/C.sng'))))
            self.assertEqual(rows[6]['kind'],'heading')
            self.assertEqual(rows[7]['song'],{'existing':True})
            self.assertEqual(recover_missing_songs(db,str(root),rows),0)
            self.assertEqual(recover_missing_songs(db,'',[missing('Lied B')]),0)
            db.close()
