import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from song_folder import init_folder_index,scan_folder,library_entries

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
