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

class PdfSongImportTests(unittest.TestCase):
    def test_text_pdf_title_numbered_verses_metadata_and_order(self):
        from lyric_file_import import parse_pdf_text
        from app import parse_new_song
        from churchtools_writeback import sng_bytes,signature
        from importer import song
        item=parse_pdf_text('Testtitel\nText: Beispielautor\nCCLI Song # 12345\nAblauf: Vers 1 – Ref – Vers 2 – Ref\n1. Erste Beispielzeile\nWeitere Worte\nRefrain:\nGemeinsame Zeile\n2) Zweite Beispielzeile\n© Beispielverlag\nSeite 1', 'download-123')
        self.assertEqual(item['metadata']['Title'],'Testtitel')
        self.assertEqual(item['metadata']['Author'],'Beispielautor')
        self.assertEqual(item['metadata']['CCLI'],'12345')
        self.assertEqual(item['metadata']['Copyright'],'© Beispielverlag')
        self.assertEqual(item['order'],['Vers 1','Refrain','Vers 2','Refrain'])
        self.assertEqual([p['text'] for p in item['sections']],['Erste Beispielzeile\nWeitere Worte','Gemeinsame Zeile','Zweite Beispielzeile'])
        edited=parse_new_song(item['metadata'],'\n\n'.join(p['label']+'\n'+p['text'] for p in item['sections']))
        from editing_tools import validate_song
        from importer import section_key
        edited=validate_song(item,edited['metadata'],edited['sections'],item['order'],section_key)
        self.assertEqual(signature(song(sng_bytes(edited))),signature(item))

    def test_plain_pdf_without_title_keeps_first_line(self):
        from lyric_file_import import parse_pdf_text
        item=parse_pdf_text('Eine erste Zeile\nUnd weitere Worte','dateiname')
        self.assertEqual(item['metadata']['Title'],'dateiname')
        self.assertEqual(item['sections'][0]['text'],'Eine erste Zeile\nUnd weitere Worte')

    def test_actual_pdf_to_sng(self):
        from pathlib import Path
        import tempfile
        from lyric_file_import import read_pdf_song,save_local_sng
        from importer import song
        # A tiny text PDF assembled without a PDF writer dependency.
        rows=['Testtitel','Vers 1','Erste Beispielzeile','Refrain','Gemeinsame Zeile','Vers 2','Zweite Beispielzeile']
        stream=('BT /F1 14 Tf 50 750 Td '+' '.join(('0 -25 Td ' if i else '')+'('+row+') Tj' for i,row in enumerate(rows))+' ET').encode()
        entries=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
        data=bytearray(b'%PDF-1.4\n');offsets=[]
        for i,entry in enumerate(entries,1):
            offsets.append(len(data));data.extend(str(i).encode()+b' 0 obj\n'+entry+b'\nendobj\n')
        xref=len(data);data.extend(b'xref\n0 6\n0000000000 65535 f \n'+b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets)+f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
        with tempfile.TemporaryDirectory() as tmp:
            pdf=Path(tmp)/'download.pdf';pdf.write_bytes(data)
            item=read_pdf_song(pdf)
            out=save_local_sng(Path(tmp)/'example.sng',item)
            restored=song(out.read_bytes())
            self.assertEqual(restored['metadata']['Title'],'Testtitel')
            self.assertEqual(restored['sections'],item['sections'])
            self.assertEqual(restored['order'],['Vers 1','Refrain','Vers 2'])
            before=out.read_bytes()
            with self.assertRaises(ValueError):save_local_sng(out,dict(item,metadata={'Title':'bad\nname'}))
            self.assertEqual(out.read_bytes(),before)

    def test_grouped_score_short_lyric_rows(self):
        rows=[row(780,('Testtitel',200)),row(740,('VERS',100),('1,',130),('2',140)),
              row(690,('Kurze',75),('Zeile',130)),row(675,('Andere',75),('Zeile',130)),
              row(550,('Ende',75)),row(535,('Schlusswort',75)),row(80,('Seite',40),('1',65))]
        with patch('score_lyrics.page_lines',return_value=(rows,[])):
            item=extract_score([Mock()])
        self.assertEqual([p['text'] for p in item['sections']],['Kurze Zeile\nEnde','Andere Zeile\nSchlusswort'])
