import tempfile
import unittest
from pathlib import Path
from file_drop import drop_boundary,prepare_dropped_files

class FileDropTests(unittest.TestCase):
    def test_insertion_boundaries(self):
        self.assertEqual(drop_boundary([0],40),0)
        self.assertEqual([drop_boundary([0,56,112],y) for y in (-1,10,28,55,60,90,120)],[0,0,1,1,1,2,2])
    def test_mixed_files_keep_order_and_skip_unsupported(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            paths=[root/name for name in ('Bild mit Leerzeichen.JPG','Lied.sng','Unbekannt.txt','Folien.PPTX','Text.pdf')]
            for p in paths:p.write_bytes(b'example')
            def image(path):return root/'stored.jpg'
            def presentation(path,home):return {'kind':'presentation','title':path.stem,'pages':['slide.png']}
            def song(raw):return {'metadata':{'Title':'Mein Lied'},'sections':[{'label':'Vers 1','text':'Beispiel'}],'order':['Vers 1']}
            rows,warnings=prepare_dropped_files(paths,image,presentation,song,root)
            self.assertEqual([r['kind'] for r in rows],['image','song','presentation','presentation'])
            self.assertEqual([r['title'] for r in rows],['Bild mit Leerzeichen','Mein Lied','Folien','Text'])
            self.assertEqual(len(warnings),1)
            self.assertIn('Unbekannt.txt',warnings[0])
