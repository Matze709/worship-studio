import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace
from native_powerpoint import import_native, native_slides, slide_count, PowerPointSession, SCRIPT
from presenter import global_action
from shortcuts import DEFAULTS, shortcut_mapping
from studio_ui import check_plan

class NativePowerPointTests(unittest.TestCase):
    def deck(self, home, macro=False):
        path=Path(home)/'Test.pptx'
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('[Content_Types].xml','<Types/>')
            z.writestr('ppt/presentation.xml','<p:presentation xmlns:p="urn:p"><p:sldIdLst><p:sldId/><p:sldId/></p:sldIdLst></p:presentation>')
            z.writestr('ppt/media/video.mp4',b'video')
            if macro:z.writestr('ppt/vbaProject.bin',b'macro')
        return path

    def test_import_preserves_original_and_media(self):
        with tempfile.TemporaryDirectory() as home:
            source=self.deck(home)
            original=source.read_bytes()
            row=import_native(source,home)
            self.assertEqual(Path(row['path']).read_bytes(),original)
            source.unlink()
            self.assertEqual(native_slides(row),[('','Folie 1'),('','Folie 2')])
            with patch('native_powerpoint.powerpoint_available',return_value=True):
                self.assertEqual(check_plan([row],lambda x:[],lambda x:x),[])
            self.assertTrue(check_plan([row],lambda x:[],lambda x:x))

    def test_reject_macro_and_invalid(self):
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaisesRegex(ValueError,'Makro'):slide_count(self.deck(home,True))
            with self.assertRaises(ValueError):slide_count(Path(home)/'test.ppt')
            path=Path(home)/'bad.pptx';path.write_text('broken')
            with self.assertRaises(ValueError):slide_count(path)

    def test_session_commands_use_isolated_copy(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in ('1','2','1','ended')])
            session=PowerPointSession(row,home,runner)
            self.assertNotEqual(session.path,Path(row['path']))
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.command('next'),1)
            self.assertEqual(session.command('previous'),0)
            self.assertIsNone(session.command('stop'))
            self.assertFalse(session.path.exists())
            self.assertTrue(Path(row['path']).exists())
            self.assertEqual([x.args[0][-3] for x in runner.call_args_list],['start','next','previous','stop'])
            self.assertIn('close ownedDoc saving no',SCRIPT)

    def test_permission_error_preserves_session_for_retry(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(return_value=SimpleNamespace(returncode=1,stdout='',stderr='not authorized'))
            session=PowerPointSession(row,home,runner)
            with self.assertRaisesRegex(ValueError,'Automation'):session.command('start')
            self.assertTrue(session.path.exists())

    def test_document_lookup_uses_resolved_names_not_office_repeat_references(self):
        # Regression for osascript error -2763 when comparing name of p.
        self.assertIn('get name of every presentation', SCRIPT)
        self.assertIn('set candidateName to (contents of nameItem) as text', SCRIPT)
        self.assertIn('candidateName is docName or candidateName is docStem', SCRIPT)
        self.assertIn('set ownedDoc to a reference to presentation matchedName', SCRIPT)
        self.assertNotIn('repeat with p in presentations', SCRIPT)
        self.assertNotIn('active presentation', SCRIPT)
        self.assertIn('repeat lookupAttempts times', SCRIPT)
        self.assertIn('if not (exists slide show window of ownedDoc)', SCRIPT)

    def test_reported_2763_is_not_a_permission_failure(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            detail='484:491: execution error: Ein Teil dieses Ausdrucks lieferte kein Ergebnis. (-2763)'
            runner=Mock(return_value=SimpleNamespace(returncode=1,stdout='',stderr=detail))
            session=PowerPointSession(row,home,runner)
            with self.assertRaisesRegex(ValueError,'kein Ergebnis') as err:
                session.command('start')
            self.assertNotIn('Datenschutz',str(err.exception))
            self.assertIn(detail,str(err.exception))
            self.assertTrue(session.path.exists())

    def test_localized_permission_and_generic_errors(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[
                SimpleNamespace(returncode=1,stdout='',stderr='Nicht autorisiert. (-1743)'),
                SimpleNamespace(returncode=1,stdout='',stderr='Unerwarteter Fehler (-1708)'),
            ])
            session=PowerPointSession(row,home,runner)
            with self.assertRaisesRegex(ValueError,'Datenschutz'):
                session.command('start')
            with self.assertRaisesRegex(ValueError,'nicht weiterschalten') as err:
                session.command('next')
            self.assertNotIn('Datenschutz',str(err.exception))
            self.assertTrue(session.path.exists())

    def test_global_keys_ignore_typing_and_respect_custom_mapping(self):
        mapping=shortcut_mapping(DEFAULTS)
        self.assertEqual(global_action(mapping,121,()),'next')
        self.assertEqual(global_action(mapping,116,()),'previous')
        self.assertEqual(global_action(mapping,100,()),'black')
        self.assertIsNone(global_action(mapping,0,()))
        mapping=shortcut_mapping(dict(DEFAULTS,next='Cmd + F9',black='Bild ab'))
        self.assertEqual(global_action(mapping,101,('Cmd',)),'next')
        self.assertEqual(global_action(mapping,121,()),'black')

if __name__=='__main__':unittest.main()
