"""Regression tests for matching section names with different lyrics."""
import copy
import unittest
from unittest.mock import Mock, patch
from importer import section_key, section_pages, song, normalize_song_sections
from editing_tools import EditingTools, validate_song, confirm_duplicate_sections
from churchtools_writeback import sng_bytes, signature
from app import parse_new_song


class DuplicateSongSectionsTests(unittest.TestCase):
    def setUp(self):
        self.original={
            'metadata':{'Title':'Test','Unknown':'retain'},
            'sections':[{'label':'Vers 4 - Alle','text':'Erste Zeile\nZweite Zeile','custom':'keep'},
                        {'label':'Vers 4 - Alle','text':'Dritte Zeile\nVierte Zeile'},
                        {'label':'Refrain','text':'Refraintext'}],
            'order':['Vers 4 - Alle','Vers 4 - Alle','Refrain']}
    def save(self,order=None,confirm=None,sections=None):
        return validate_song(self.original,self.original['metadata'],
            self.original['sections'] if sections is None else sections,
            self.original['order'] if order is None else order,section_key,
            confirm_duplicates=confirm)
    def test_confirm_separate_parts_and_roundtrip(self):
        before=copy.deepcopy(self.original)
        consent=Mock(return_value=True)
        result=self.save(confirm=consent)
        consent.assert_called_once_with([('Vers 4 - Alle',2)])
        self.assertEqual(self.original,before)
        self.assertEqual(result['order'],['Vers 4 - Alle','Refrain'])
        self.assertEqual(result['metadata']['Unknown'],'retain')
        self.assertEqual(result['sections'][0]['custom'],'keep')
        parts={section_key(p['label']):p['text'] for p in result['sections']}
        self.assertEqual([page for label in result['order'] for page in section_pages(parts[section_key(label)])],
                         ['Erste Zeile\nZweite Zeile\nDritte Zeile\nVierte Zeile','Refraintext'])
        exported=song(sng_bytes(result))
        self.assertEqual(signature(exported),signature(result))
        # Future saves do not require another confirmation.
        again=Mock(return_value=False)
        self.assertEqual(validate_song(result,result['metadata'],result['sections'],result['order'],
                                       section_key,confirm_duplicates=again),result)
        again.assert_not_called()
    def test_single_reference_expands_all_parts(self):
        result=self.save(order=['Refrain','Vers 4 - Alle'],confirm=lambda _:True)
        self.assertEqual(result['order'],['Refrain','Vers 4 - Alle'])
    def test_repeated_reference_cycles_without_dropping_lyrics(self):
        label='Vers 4 - Alle'
        result=self.save(order=[label,label,'Refrain',label,label],confirm=lambda _:True)
        self.assertEqual(result['order'],[label,label,'Refrain',label,label])
    def test_generated_name_avoids_existing_label(self):
        parts=self.original['sections']+[{'label':'Vers 4 - Alle (Teil 2)','text':'Andere Zeile'}]
        result=self.save(sections=parts,confirm=lambda _:True)
        self.assertEqual(result['sections'][1]['label'],'Refrain')
        self.assertEqual(result['sections'][-1],parts[-1])
    def test_decline_preserves_draft_and_no_assignment(self):
        previous=copy.deepcopy(self.original)
        consent=Mock(return_value=False)
        self.assertIsNone(self.save(confirm=consent))
        self.assertEqual(self.original,previous)
    def test_bad_order_still_rejected_before_confirmation(self):
        consent=Mock(return_value=True)
        with self.assertRaisesRegex(ValueError,'unbekannten Abschnitt'):
            self.save(order=['unbekannt'],confirm=consent)
        consent.assert_not_called()
    def test_annotated_sections_recognized_by_text_editor(self):
        item=parse_new_song({'Title':'Test'},'Vers 4 - Alle\nA\n\nVers 4 - Alle\nB')
        self.assertEqual([p['label'] for p in item['sections']],['Vers 4 - Alle'])
        result=validate_song(item,item['metadata'],item['sections'],item['order'],section_key,
                             confirm_duplicates=lambda _:True)
        reparse=parse_new_song({'Title':'Test'},'\n\n'.join(p['label']+'\n'+p['text'] for p in result['sections']))
        self.assertEqual([p['label'] for p in reparse['sections']],result['order'])
    def test_flattened_musical_song(self):
        names=['Refrain – Alle','Vers 1 – Solo','Vers 2 – Solo','Vers 3 – Solo']
        blocks=[(names[0],'R1\nR2'),(names[1],'A1\nA2'),(names[1],'A3\nA4'),
                (names[0],'R1\nR2'),(names[2],'B1\nB2'),(names[2],'B3\nB4'),
                (names[0],'R1\nR2'),(names[3],'C1\nC2'),(names[3],'C3\nC4'),(names[0],'R1\nR2')]
        flat=[name for name,_ in blocks]
        order=[names[0],names[1],names[0],names[2],names[0],names[3],names[0]]
        for declared in (flat,order,None):
            raw='#Title=Test\n'+('#VerseOrder='+','.join(declared)+'\n' if declared else '')+'\n'.join('---\n'+name+'\n'+body for name,body in blocks)
            result=song(raw.encode('utf-8'))
            self.assertEqual([p['label'] for p in result['sections']],names)
            self.assertEqual(result['order'],order)
            parts={p['label']:p['text'] for p in result['sections']}
            self.assertEqual([page for label in order for page in section_pages(parts[label])],
                             ['R1\nR2','A1\nA2\nA3\nA4','R1\nR2','B1\nB2\nB3\nB4','R1\nR2','C1\nC2\nC3\nC4','R1\nR2'])
            self.assertEqual(section_pages(parts[names[1]],2),['A1\nA2','A3\nA4'])
            self.assertEqual(normalize_song_sections(result),result)
            self.assertEqual(signature(song(sng_bytes(result))),signature(result))
            # The editor can add the same complete section more than once.
            twice=validate_song(result,result['metadata'],result['sections'],[names[1],names[1]],section_key)
            self.assertEqual(twice['order'],[names[1],names[1]])
    def test_identical_adjacent_occurrences(self):
        result=song(b'#Title=Test\n---\nRefrain\nA\n---\nRefrain\nA')
        self.assertEqual(len(result['sections']),1)
        self.assertEqual(result['order'],['Refrain','Refrain'])
    def test_different_nonadjacent_variants_not_lost(self):
        result=song(b'#Title=Test\n---\nRefrain\nA\n---\nVers 1\nB\n---\nRefrain\nC')
        self.assertEqual([p['text'] for p in result['sections']],['A','B','C'])
        self.assertEqual(result['order'],['Refrain','Vers 1','Refrain (Variante 2)'])
        self.assertEqual(normalize_song_sections(result),result)
    def test_dialog_defaults_to_no(self):
        with patch('editing_tools.mb.askyesno',return_value=True) as prompt:
            self.assertTrue(confirm_duplicate_sections(None,[('Vers 4 - Alle',2)]))
        self.assertIn('Vers 4 - Alle',prompt.call_args.args[1])
        self.assertEqual(prompt.call_args.kwargs['default'],'no')


if __name__=='__main__':unittest.main()
