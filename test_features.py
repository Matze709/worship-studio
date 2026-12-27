import sqlite3, unittest
from app import paste,bible,change_bible_version,bible_initial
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

    def test_verse_part_references_resolve_full_numbered_verses(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
            db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[('TEST',42,1,n,f'Test {n}') for n in (32,33)])
            for ref in ('Lukas 1,32a','Lukas 1,32B','Lukas 1,32a-32b'):
                self.assertEqual(bible(db,ref,'TEST'),[('Lukas 1,32 · TEST','32  Test 32')])
                self.assertEqual(bible_initial(ref,'TEST'),(42,1,32,32,'TEST'))
            for ref in ('Lukas 1,32b-33','Lukas 1,32–33a','Lukas 1,32A−33B (TEST)','Lukas 1,32 b—33 a (TEST)'):
                self.assertEqual(bible(db,ref,'TEST'),bible(db,'Lukas 1,32-33','TEST'))
                self.assertEqual(bible_initial(ref,'TEST'),(42,1,32,33,'TEST'))
            self.assertEqual(change_bible_version('Lukas 1,32b-33 (ALT)','TEST'),'Lukas 1,32b-33 (TEST)')
            with self.assertRaises(ValueError):bible(db,'Lukas 1,32b-34a','TEST')
            with self.assertRaises(ValueError):bible(db,'Lukas 1,33b-32a','TEST')

    def test_change_bible_version(self):
        self.assertEqual(change_bible_version('Johannes 3,16-18 (ALT)','NEU'),'Johannes 3,16-18 (NEU)')
        self.assertEqual(change_bible_version('Judas 1,1–7; Psalm 23 (ALT)','NEU'),'Judas 1,1–7 (NEU); Psalm 23 (NEU)')
        with self.assertRaises(ValueError):change_bible_version('Joh 3,16','')
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[('NEU',43,3,16,'Neu 16'),('NEU',43,3,17,'Neu 17')])
        self.assertEqual(bible(db,change_bible_version('Joh 3,16-17 (ALT)','NEU'),'ALT')[1][1],'17  Neu 17')
        with self.assertRaises(ValueError):bible(db,change_bible_version('Joh 3,16-18 (ALT)','NEU'),'ALT')
        db.close()

    def test_bible_initial(self):
        self.assertEqual(bible_initial('Joh 3,16–18 (TEST)','ALT'),(43,3,16,18,'TEST'))
        self.assertEqual(bible_initial('Psalm 23','ALT'),(19,23,1,999,'ALT'))
        self.assertIsNone(bible_initial('Unbekannt','ALT'))
