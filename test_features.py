import sqlite3, unittest
from app import paste,bible
class Features(unittest.TestCase):
    def test_paste(self):
        s=paste('Testlied\nVers 1\nTesttext\nChorus\nRefraintext\nCCLI: 123\nText: Testautor\nReihenfolge: Vers 1, Chorus, Vers 1')
        self.assertEqual(s['metadata']['CCLI'],'123')
        self.assertEqual(s['metadata']['Author'],'Testautor')
        self.assertEqual(len(s['sections']),2)
        self.assertEqual(len(s['order']),3)
    def test_bible(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[('TEST',43,3,16,'Test 16'),('TEST',43,3,17,'Test 17')])
        slides=bible(db,'Joh 3,16-17','TEST')
        self.assertEqual(slides,[('Johannes 3,16 · TEST','16  Test 16'),('Johannes 3,17 · TEST','17  Test 17')])
        self.assertEqual(bible(db,'Johannes 3,17 (TEST)','OTHER')[0][1],'17  Test 17')
        self.assertEqual(bible(db,'Johannes 3','TEST'),slides)
        self.assertEqual(db.execute('SELECT text FROM verses WHERE verse=16').fetchone()[0],'Test 16')
        with self.assertRaises(ValueError):bible(db,'Joh 3,16-18','TEST')
        db.close()
