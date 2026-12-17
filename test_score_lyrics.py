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

    def test_numbered_rows_without_group_heading(self):
        page=Mock()
        rows=[
            row(780,('Beispiellied',220)),
            row(770,('Text:',40),('Beispielautor',100)),
            row(735,('C',90),('G',300)),
            row(690,('1.',40),('Erste',75),('Zeile',130),('eins',180)),
            row(675,('2.',40),('Zweite',75),('Zeile',130),('zwei',180)),
            row(660,('3.',40),('Dritte',75),('Zeile',130),('drei',180)),
            row(550,('C',90),('F',300)),
            row(510,('Weitere',75),('Worte',130)),
            row(495,('Andere',75),('Worte',130)),
            row(480,('Letzte',75),('Worte',130)),
            row(80,('CCLI',40),('Song',65),('#',90),('123456',100)),
            row(70,('CCLI',40),('License',65),('#',100),('999999',110))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            song=extract_score([page])
        self.assertEqual(song['order'],['Vers 1','Vers 2','Vers 3'])
        self.assertEqual([s['text'] for s in song['sections']],[
            'Erste Zeile eins\nWeitere Worte','Zweite Zeile zwei\nAndere Worte','Dritte Zeile drei\nLetzte Worte'])
        self.assertEqual(song['metadata']['Title'],'Beispiellied')
        self.assertEqual(song['metadata']['CCLI'],'123456')
        self.assertEqual(song['metadata']['Author'],'Beispielautor')

    def test_numbered_score_continues_across_pages(self):
        first=[
            row(780,('Beispiellied',220)),row(735,('C',90),('G',300)),
            row(690,('1.',40),('Erste',75),('Zeile',130)),
            row(675,('2.',40),('Zweite',75),('Zeile',130))]
        second=[
            row(780,('Beispiellied',220)),row(735,('C',90),('G',300)),
            row(690,('Ende',75),('eins',130)),row(675,('Ende',75),('zwei',130))]
        with patch('score_lyrics.page_lines',side_effect=[(first,[]),(second,[])]):
            song=extract_score([Mock(),Mock()])
        self.assertEqual(song['sections'][1]['text'],'Zweite Zeile\nEnde zwei')

    def test_numbered_plain_text_not_a_score(self):
        rows=[row(700,('1.',40),('Eintrag',70)),row(685,('2.',40),('Anderer',70))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            self.assertIsNone(extract_score([Mock()]))

    def test_incomplete_numbered_system_not_guessed(self):
        rows=[row(735,('C',90),('G',300)),
            row(690,('1.',40),('Erste',75),('Zeile',130)),
            row(675,('2.',40),('Zweite',75),('Zeile',130)),
            row(500,('Weitere',75),('Zeile',130))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            with self.assertRaisesRegex(ValueError,'nicht eindeutig'):extract_score([Mock()])

    def test_fragmented_fallback_guard(self):
        from lyric_file_import import fragmented_score_text
        broken='1. Eins\n2. Zwei\n3. Drei\nC G\n'+'\n'.join(['Sil','be','Wort']*10)
        self.assertTrue(fragmented_score_text(broken))
        self.assertFalse(fragmented_score_text('Vers 1\nEin normaler Liedtext\nMit mehreren Worten pro Zeile'))
        self.assertFalse(fragmented_score_text('\n'.join(['Ja','Nein']*20)))
