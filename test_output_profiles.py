import json
import unittest
from output_profiles import load_outputs, validate_outputs, new_output, selected_outputs, output_hint, save_selection

class OutputProfilesTests(unittest.TestCase):
    def test_legacy_and_rename(self):
        profiles=load_outputs({})
        self.assertEqual(selected_outputs({},profiles),['Beamer','Stage','Zusatz'])
        row={'kind':'bible_reference','outputs':['Beamer']}
        self.assertEqual(output_hint(row,profiles),'Nur Beamer')
        profiles[0]['name']='Hauptbeamer'
        profiles[2]['name']='Bildschirm'
        self.assertEqual(output_hint(row,profiles),'Nur Hauptbeamer')
        self.assertEqual(selected_outputs(row,profiles),['Beamer'])
        self.assertEqual(load_outputs(json.loads(json.dumps({'output_profiles':profiles}))),profiles)
    def test_default_and_explicit(self):
        profiles=load_outputs({})
        profiles[1]['default']=False
        extra=new_output('Foyer-TV')
        profiles.append(extra)
        self.assertEqual(selected_outputs({},profiles),['Beamer','Zusatz',extra['id']])
        row={'kind':'note'}
        save_selection(row,['Beamer',extra['id']],profiles)
        self.assertEqual(output_hint(row,profiles),'Nur Beamer + Foyer-TV')
        profiles.remove(extra)
        self.assertEqual(selected_outputs(row,profiles),['Beamer'])
        self.assertEqual(output_hint({'outputs':[extra['id']]},profiles),'Keine Ausgabe')
        self.assertEqual(output_hint({'outputs':[]},profiles),'Keine Ausgabe')
        self.assertEqual(output_hint({'kind':'heading','project':False,'outputs':[]},profiles),'')
        self.assertEqual(output_hint({'outputs':[p['id'] for p in profiles]},profiles),'')
    def test_validation(self):
        with self.assertRaises(ValueError):validate_outputs([])
        with self.assertRaises(ValueError):validate_outputs([new_output('Beamer'),new_output(' beamer ')])
        with self.assertRaises(ValueError):validate_outputs([new_output('')])
        self.assertEqual(validate_outputs([new_output(' Foyer   TV ')])[0]['name'],'Foyer TV')
