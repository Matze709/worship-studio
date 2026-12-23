import unittest
from importer import song, normalize_song, song_slides, section_key
from editing_tools import validate_song

class SongSections(unittest.TestCase):
    def test_legacy_repeated_labels(self):
        item=song(('#Title=Test\n---\nRefrain – Alle\nA\nB\n'
                   '---\nVers 1 – Solo\nC\nD\nE\n---\nVers 1 – Solo\nF\nG\nH\n'
                   '---\nRefrain – Alle\nA\nB\n'
                   '---\nVers 2 – Duett\nI\n---\nRefrain – Alle\nA\nB\n').encode())
        self.assertEqual([x['label'] for x in item['sections']],['Refrain – Alle','Vers 1 – Solo','Vers 2 – Duett'])
        self.assertEqual(item['order'],['Refrain – Alle','Vers 1 – Solo','Refrain – Alle','Vers 2 – Duett','Refrain – Alle'])
        self.assertEqual(song_slides(item),[('Refrain – Alle','A\nB'),('Vers 1 – Solo','C\nD\nE'),('Vers 1 – Solo','F\nG\nH'),('Refrain – Alle','A\nB'),('Vers 2 – Duett','I'),('Refrain – Alle','A\nB')])
        self.assertEqual(normalize_song(item),item)
        edited=validate_song(item,{'Title':'Test'},item['sections'],['Vers 1 – Solo']*2,section_key)
        self.assertEqual([t for _,t in song_slides(edited)],['C\nD\nE','F\nG\nH']*2)

    def test_existing_saved_song_and_variants(self):
        parts=[{'label':label,'text':body} for label,body in [('Refrain','A\nB'),('Vers 1','C'),('Refrain','A'),('Refrain','A')]]
        old={'metadata':{'Title':'Test'},'sections':parts,'order':[p['label'] for p in parts]}
        normalized=normalize_song(old)
        self.assertEqual(len(normalized['sections']),3)
        self.assertEqual([text for _,text in song_slides(old)],['A\nB','C','A','A'])
        self.assertEqual(normalized['order'][-2:],['Refrain (Variante 2)']*2)
        self.assertEqual(len(old['sections']),4)

    def test_explicit_order_unmarked_page_and_instrumental(self):
        item=song(('#Title=Test\n#VerseOrder=Vers 1 – Solo,Refrain,Zwischenspiel,Refrain\n'
                   '---\nVers 1 – Solo\nC\n---\nD\nE\n---\nRefrain\nA\nB\n---\nZwischenspiel\n').encode())
        self.assertEqual(len(item['sections']),3)
        self.assertEqual(song_slides(item),[('Vers 1 – Solo','C'),('Vers 1 – Solo','D\nE'),('Refrain','A\nB'),('Zwischenspiel',''),('Refrain','A\nB')])
        validate_song(item,{'Title':'Test'},item['sections'],item['order'],section_key)

if __name__=='__main__':unittest.main()
