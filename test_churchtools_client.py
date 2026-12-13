import unittest
from churchtools_client import ChurchTools, agenda_rows

class ChurchToolsTests(unittest.TestCase):
    def test_https(self):
        self.assertEqual(ChurchTools('https://example.church.tools/api','token').base,'https://example.church.tools/api')
        for url in ('http://example.church.tools','https://user@example.church.tools','https://example.church.tools/other'):
            with self.assertRaises(ValueError):ChurchTools(url,'token')
    def test_agenda(self):
        song={'metadata':{'Title':'Lied'},'sections':[],'order':[]}
        rows=agenda_rows({'items':[{'type':'header','title':'Beginn'},{'type':'song','song':{'name':'Lied'}},{'type':'song','title':'Fehlt'},{'type':'text','title':'Bibel: Joh 3,16'}]},lambda t:song if t=='Lied' else None)
        self.assertEqual([r['kind'] for r in rows],['heading','song','song','bible_reference'])
        self.assertEqual(rows[1]['song'],song)
        self.assertIn('warning',rows[2])
    def test_empty(self):
        with self.assertRaises(ValueError):agenda_rows({'items':[]})
