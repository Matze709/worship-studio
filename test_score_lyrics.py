import unittest
from unittest.mock import Mock,patch
from score_lyrics import extract_score,line_text

def row(y,*tokens):
    return y,[(word,x,x+len(word)*3,y) for word,x in tokens]

class ScoreLyricsTests(unittest.TestCase):
    def test_graphical_hyphens(self):
        words=[('Kin',10,20,100),('der',28,38,100),('lein',46,58,100),('singt',75,90,100)]
        self.assertEqual(line_text(words,[(23,98,25,99),(41,98,43,99)]),'Kinderlein singt')

    def test_grouped_verse_rows_and_metadata(self):
        page=Mock()
        rows=[
            row(780,('Beispiellied',220)),
            row(770,('Text:',40),('Musik:',480)),
            row(763,('Autor',40),('Komponist',440)),
            row(740,('VERS',100),('1,',130),('2,',140),('3',150)),
            row(720,('D',90),('A7',300)),
            row(670,('1.',50),('Erste',75),('Zeile',130),('im',180),('Lied',200)),
            row(655,('(2.',50),('Zweite)',75),('Zeile',130),('im',180),('Lied',200)),
            row(640,('(3.',50),('Dritte)',75),('Zeile',130),('im',180),('Lied',200)),
            row(500,('Weitere',75),('Zeile',130),('für',180),('eins',200)),
            row(485,('Weitere',75),('Zeile',130),('für',180),('zwei',200)),
            row(470,('Weitere',75),('Zeile',130),('für',180),('drei',200)),
            row(80,('CCLI',40),('Song',65),('#',90),('123456',100)),
            row(70,('CCLI',40),('License',65),('#',100),('999999',110))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            song=extract_score([page])
        self.assertEqual(song['metadata'],{'Title':'Beispiellied','Author':'Autor','Composer':'Komponist','CCLI':'123456'})
        self.assertEqual(song['order'],['Vers 1','Vers 2','Vers 3'])
        self.assertEqual(song['sections'][1]['text'],'Zweite Zeile im Lied\nWeitere Zeile für zwei')
        page.close.assert_called_once()

    def test_plain_pdf_and_incomplete_score(self):
        page=Mock()
        with patch('score_lyrics.page_lines',return_value=([row(700,('Normaler',50),('Text',100))],[])):
            self.assertIsNone(extract_score([page]))
        rows=[row(740,('VERS',100),('1,',130),('2,',140),('3',150)),
              row(670,('Erste',75),('Zeile',130),('im',180),('Lied',200))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            with self.assertRaisesRegex(ValueError,'nicht vollständig'):extract_score([page])
