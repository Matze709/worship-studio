"""Regression tests for matching section names with different lyrics."""
import copy
import unittest
from unittest.mock import Mock, patch
from importer import section_key, section_pages, song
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
        self.assertEqual(result['order'],['Vers 4 - Alle','Vers 4 - Alle (Teil 2)','Refrain'])
        self.assertEqual(result['metadata']['Unknown'],'retain')
        self.assertEqual(result['sections'][0]['custom'],'keep')
        parts={section_key(p['label']):p['text'] for p in result['sections']}
        self.assertEqual([page for label in result['order'] for page in section_pages(parts[section_key(label)])],
                         [p['text'] for p in before['sections']])
        exported=song(sng_bytes(result))
        self.assertEqual(signature(exported),signature(result))
        # Future saves do not require another confirmation.
        again=Mock(return_value=False)
        self.assertEqual(validate_song(result,result['metadata'],result['sections'],result['order'],
                                       section_key,confirm_duplicates=again),result)
        again.assert_not_called()
    def test_single_reference_expands_all_parts(self):
        result=self.save(order=['Refrain','Vers 4 - Alle'],confirm=lambda _:True)
        self.assertEqual(result['order'],['Refrain','Vers 4 - Alle','Vers 4 - Alle (Teil 2)'])
    def test_repeated_reference_cycles_without_dropping_lyrics(self):
        label='Vers 4 - Alle'
        result=self.save(order=[label,label,'Refrain',label,label],confirm=lambda _:True)
        self.assertEqual(result['order'],[label,label+' (Teil 2)','Refrain',label,label+' (Teil 2)'])
    def test_generated_name_avoids_existing_label(self):
        parts=self.original['sections']+[{'label':'Vers 4 - Alle (Teil 2)','text':'Andere Zeile'}]
        result=self.save(sections=parts,confirm=lambda _:True)
        self.assertEqual(result['sections'][1]['label'],'Vers 4 - Alle (Teil 3)')
        self.assertEqual(result['sections'][-1],parts[-1])
    def test_decline_preserves_draft_and_no_assignment(self):
        previous=copy.deepcopy(self.original)
        consent=Mock(return_value=False)
        self.assertIsNone(self.save(confirm=consent))
        self.assertEqual(self.original,previous)
        row={'kind':'song','title':'Test'}
        app=Mock();app.rows=[row];done=Mock()
        with patch('editing_tools.mb.askyesno',return_value=False) as prompt:
            EditingTools.save_assigned_choice(app,row,self.original,None,done)
        prompt.assert_called_once()
        app.store.assert_not_called();app.replace_assigned_song.assert_not_called();done.assert_not_called()
    def test_bad_order_still_rejected_before_confirmation(self):
        consent=Mock(return_value=True)
        with self.assertRaisesRegex(ValueError,'unbekannten Abschnitt'):
            self.save(order=['unbekannt'],confirm=consent)
        consent.assert_not_called()
    def test_annotated_sections_recognized_by_text_editor(self):
        item=parse_new_song({'Title':'Test'},'Vers 4 - Alle\nA\n\nVers 4 - Alle\nB')
        self.assertEqual([p['label'] for p in item['sections']],['Vers 4 - Alle','Vers 4 - Alle'])
        result=validate_song(item,item['metadata'],item['sections'],item['order'],section_key,
                             confirm_duplicates=lambda _:True)
        reparse=parse_new_song({'Title':'Test'},'\n\n'.join(p['label']+'\n'+p['text'] for p in result['sections']))
        self.assertEqual([p['label'] for p in reparse['sections']],result['order'])
    def test_dialog_defaults_to_no(self):
        with patch('editing_tools.mb.askyesno',return_value=True) as prompt:
            self.assertTrue(confirm_duplicate_sections(None,[('Vers 4 - Alle',2)]))
        self.assertIn('Vers 4 - Alle',prompt.call_args.args[1])
        self.assertEqual(prompt.call_args.kwargs['default'],'no')


if __name__=='__main__':unittest.main()
