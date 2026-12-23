import base64
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from native_powerpoint import import_native, PowerPointSession
from windows_powerpoint import command_arguments, SCRIPT
from presenter import global_action

FIXTURE=Path(__file__).parent/'test_assets'/'animated-presentation.pptx'

class WindowsPowerPointTests(unittest.TestCase):
    def test_command_isolated_and_unicode_safe(self):
        path=r'C:\Lieder & Präsentationen\Test.ppsx'
        args,kw=command_arguments(path,'next',4,0,(-1920,0,1920,1080))
        self.assertEqual(kw['env']['WORSHIP_PP_PATH'],path)
        self.assertEqual(kw['env']['WORSHIP_PP_BOUNDS'],'-1920,0,1920,1080')
        self.assertEqual(base64.b64decode(args[-1]).decode('utf-16-le'),SCRIPT)
        self.assertNotIn(path,' '.join(args))
        self.assertIn('-STA',args)
        with self.assertRaises(ValueError):command_arguments(path,'quit',4,0)

    def test_session_keeps_clicks_on_final_slide_until_held(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(FIXTURE,home)
            original=Path(row['path']).read_bytes()
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in
                                      ('1','2','2','held:2','held:2','2','1','ended')])
            session=PowerPointSession(row,home,runner,platform='win32')
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.command('next'),1)
            self.assertEqual(session.command('next'),1)
            self.assertFalse(session.held_at_end)
            for _ in range(2):
                self.assertEqual(session.command('next'),1)
                self.assertTrue(session.held_at_end)
            self.assertEqual(session.command('previous'),1)
            self.assertEqual(session.command('previous'),0)
            self.assertIsNone(session.command('stop'))
            self.assertFalse(session.path.exists())
            self.assertEqual(Path(row['path']).read_bytes(),original)
            self.assertEqual([c.kwargs['env']['WORSHIP_PP_ACTION'] for c in runner.call_args_list],
                             ['start','next','next','next','next','previous','previous','stop'])

    def test_window_handle_and_borderless_transport(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(FIXTURE,home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in
                                     ('window:12345:1','window:12345:held:2','ended')])
            session=PowerPointSession(row,home,runner,platform='win32')
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.window_handle,12345)
            self.assertEqual(session.command('next'),1)
            self.assertTrue(session.held_at_end)
            session.command('stop')
        self.assertIn('Borderless($handle)',SCRIPT)
        self.assertIn('0x30',SCRIPT)
        self.assertIn('GetWindowRect',SCRIPT)

    def test_placement_failure_retries_before_reveal(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(FIXTURE,home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in
                                     ('window:12345:placement-warning:1','window:12345:1','window:12345:1','ended')])
            bounds=dict(x=-1920,y=0,width=1920,height=1080)
            session=PowerPointSession(row,home,runner,platform='win32',bounds=bounds)
            self.assertEqual(session.command('start'),0)
            self.assertTrue(session.placement_warning)
            self.assertFalse(session.placement_attempted)
            self.assertEqual(session.command('status'),0)
            self.assertFalse(session.placement_warning)
            self.assertTrue(session.placement_attempted)
            session.command('status')
            self.assertEqual([x.kwargs['env']['WORSHIP_PP_BOUNDS'] for x in runner.call_args_list],
                             ['-1920,0,1920,1080','-1920,0,1920,1080',''])
            session.command('stop')

    def test_transport_has_click_guard_and_scoped_cleanup(self):
        self.assertIn('GetClickCount()',SCRIPT)
        self.assertIn('GetClickIndex()',SCRIPT)
        self.assertLess(SCRIPT.index('elseif ($clicks[0] -lt $clicks[1])'),SCRIPT.index('elseif ($last)'))
        self.assertIn('$p.FullName,$path',SCRIPT)
        self.assertIn('$w.Presentation.FullName,$path',SCRIPT)
        self.assertNotIn('.Quit(',SCRIPT)
        self.assertNotIn('SendKeys',SCRIPT)

    def test_presenter_mapping(self):
        mapping={((), 'Next'):'next_slide',((), 'Prior'):'previous_slide'}
        self.assertEqual(global_action(mapping,0x22,(),'win32'),'next_slide')
        self.assertEqual(global_action(mapping,0x21,(),'win32'),'previous_slide')
        self.assertIsNone(global_action(mapping,0x41,(),'win32'))

    @unittest.skipUnless(sys.platform=='win32','Windows PowerShell needed')
    def test_powershell_parser(self):
        args,kw=command_arguments('test.ppsx','start',1,0)
        env=dict(os.environ,WORSHIP_TEST_SCRIPT=args[-1])
        code="$s=[Text.Encoding]::Unicode.GetString([Convert]::FromBase64String($env:WORSHIP_TEST_SCRIPT)); $t=$null; $e=$null; [void][System.Management.Automation.Language.Parser]::ParseInput($s,[ref]$t,[ref]$e); if($e.Count){$e | Out-String; exit 1}"
        result=subprocess.run([args[0],'-NoProfile','-NonInteractive','-Command',code],env=env,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
