import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace
from native_powerpoint import import_native, native_slides, slide_count, PowerPointSession, SCRIPT, PENDING, APP_CLOSED, IDLE_DOCUMENT, SHOW_ENDED
from presenter import global_action
from shortcuts import DEFAULTS, shortcut_mapping
from studio_ui import check_plan

class NativePowerPointTests(unittest.TestCase):
    def deck(self, home, macro=False):
        path=Path(home)/'Test.pptx'
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/></Types>')
            z.writestr('ppt/presentation.xml','<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldIdLst><p:sldId/><p:sldId/></p:sldIdLst></p:presentation>')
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
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in ('','1','2','1','ended')])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertNotEqual(session.path,Path(row['path']))
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.command('next'),1)
            self.assertEqual(session.command('previous'),0)
            self.assertIsNone(session.command('stop'))
            self.assertFalse(session.path.exists())
            self.assertTrue(Path(row['path']).exists())
            self.assertEqual(runner.call_args_list[0].args[0],['/usr/bin/open','-a','Microsoft PowerPoint',str(session.path)])
            self.assertEqual([x.args[0][3] for x in runner.call_args_list[1:]],['start','next','previous','stop'])
            self.assertIn('close ownedDoc saving no',SCRIPT)

    def test_session_initialization_never_reads_or_copies_files(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            with patch('native_powerpoint.slide_count') as count,patch('native_powerpoint.shutil.copyfile') as copy:
                session=PowerPointSession(row,home,Mock())
                count.assert_not_called();copy.assert_not_called()
            self.assertFalse(session.path.exists())
            self.assertEqual(session.path.parent,Path(home)/'native-presentations'/'sessions')
            session.prepare()
            self.assertEqual(session.path.suffix,'.ppsx')
            with zipfile.ZipFile(session.path) as show,zipfile.ZipFile(row['path']) as original:
                self.assertEqual(show.read('ppt/presentation.xml'),original.read('ppt/presentation.xml'))
                self.assertEqual(show.read('ppt/media/video.mp4'),original.read('ppt/media/video.mp4'))

    def test_last_slide_repeated_next_is_held_and_previous_still_works(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in
                                    ('','1','2','held:2','held:2','2','1','2','ended')])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.command('next'),1)
            for _ in range(2):
                self.assertEqual(session.command('next'),1)
                self.assertTrue(session.held_at_end)
                self.assertTrue(session.path.exists())
            self.assertEqual(session.command('status'),1)
            self.assertEqual(session.command('previous'),0)
            self.assertFalse(session.held_at_end)
            self.assertEqual(session.command('next'),1)
            self.assertIsNone(session.command('stop'))
            for call in runner.call_args_list[1:]:
                self.assertEqual(call.args[0][5:7],['2','0'])
            self.assertIn('set indexBefore to slide index of slide of showView',SCRIPT)
            self.assertIn('if actionName is "next" and not heldAtEnd then go to next slide showView',SCRIPT)
            self.assertIn('go to previous slide showView',SCRIPT)

    def test_editor_after_native_end_is_detected_only_after_live_playback(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            responses=('',PENDING,IDLE_DOCUMENT,IDLE_DOCUMENT,'2',IDLE_DOCUMENT,IDLE_DOCUMENT,'ended')
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in responses])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),PENDING)
            self.assertEqual(session.command('status'),PENDING)
            self.assertEqual(session.command('status'),PENDING)
            self.assertEqual(session.command('status'),1)
            self.assertEqual(session.command('status'),PENDING)
            self.assertEqual(session.command('status'),SHOW_ENDED)
            self.assertTrue(session.path.exists())
            self.assertIsNone(session.command('stop'))
            self.assertFalse(session.path.exists())

    def test_external_end_covers_projector_before_stop(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();session=a.native_session
        session.terminal_index=2;session.command.side_effect=[SHOW_ENDED,None]
        a.native_last_index=1;a.r=Mock();a.status=Mock();a.native_queue=[]
        a.native_cover_output=Mock(return_value=True);a.native_finished=Mock()
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))):
            a.native_submit('status');a.r.after.call_args.args[1]()
            a.native_cover_output.assert_called_once_with(True)
            self.assertTrue(a.native_end_hold)
            a.r.after.call_args.args[1]()
        self.assertEqual([x.args[0] for x in session.command.call_args_list],['status','stop'])
        a.native_finished.assert_called_once()

    def test_failed_preparation_does_not_open_office_or_block_stop(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock()
            session=PowerPointSession(row,home,runner,platform="darwin")
            with patch('native_powerpoint.make_powerpoint_show',side_effect=PermissionError('denied')):
                with self.assertRaisesRegex(ValueError,'Arbeitsordner'):
                    session.command('start')
            self.assertIsNone(session.command('stop'))
            runner.assert_not_called()
            self.assertTrue(Path(row['path']).exists())

    def test_open_timeout_has_actionable_error(self):
        import subprocess
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=subprocess.TimeoutExpired('open',15))
            session=PowerPointSession(row,home,runner,platform="darwin")
            with self.assertRaisesRegex(ValueError,'Dialoge'):
                session.command('start')
            self.assertTrue(session.path.exists())
            runner.assert_called_once()

    def test_stop_is_dispatched_to_worker_even_without_callback(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();a.status=Mock()
        a.native_submit=Mock()
        self.assertFalse(a.stop_native())
        a.native_submit.assert_called_once_with('stop')
        a.native_session.command.assert_not_called()

    def test_permission_error_preserves_session_for_retry(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout='',stderr=''),SimpleNamespace(returncode=1,stdout='',stderr='not authorized')])
            session=PowerPointSession(row,home,runner,platform="darwin")
            with self.assertRaisesRegex(ValueError,'Automation'):session.command('start')
            self.assertTrue(session.path.exists())

    def test_native_show_uses_unique_window_without_running_slide_show(self):
        self.assertIn('count slide show windows',SCRIPT)
        self.assertIn('get name of presentation of slide show window windowNumber',SCRIPT)
        self.assertIn('get name of every presentation',SCRIPT)
        self.assertIn('set candidateName to (contents of nameItem) as text',SCRIPT)
        self.assertIn('candidateName is docName or candidateName is docStem',SCRIPT)
        self.assertIn('set ownedDoc to a reference to presentation candidateName',SCRIPT)
        self.assertNotIn('active presentation',SCRIPT)
        self.assertNotIn('run slide show',SCRIPT)
        self.assertIn('repeat lookupAttempts times',SCRIPT)
        self.assertEqual(SCRIPT.count('close ownedDoc saving no'),1)
        self.assertIn('if actionName is "stop" then',SCRIPT)

    def test_reported_2763_is_not_a_permission_failure(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            detail='484:491: execution error: Ein Teil dieses Ausdrucks lieferte kein Ergebnis. (-2763)'
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout='',stderr=''),SimpleNamespace(returncode=1,stdout='',stderr=detail)])
            session=PowerPointSession(row,home,runner,platform="darwin")
            with self.assertRaisesRegex(ValueError,'kein Ergebnis') as err:
                session.command('start')
            self.assertNotIn('Datenschutz',str(err.exception))
            self.assertIn(detail,str(err.exception))
            self.assertTrue(session.path.exists())

    def test_localized_permission_and_generic_errors(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[
                SimpleNamespace(returncode=0,stdout='',stderr=''),
                SimpleNamespace(returncode=1,stdout='',stderr='Nicht autorisiert. (-1743)'),
                SimpleNamespace(returncode=1,stdout='',stderr='Unerwarteter Fehler (-1708)'),
            ])
            session=PowerPointSession(row,home,runner,platform="darwin")
            with self.assertRaisesRegex(ValueError,'Datenschutz'):
                session.command('start')
            with self.assertRaisesRegex(ValueError,'nicht weiterschalten') as err:
                session.command('next')
            self.assertNotIn('Datenschutz',str(err.exception))
            self.assertTrue(session.path.exists())

    def test_start_error_is_non_modal_and_keeps_open_document(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();session=a.native_session
        session.command.side_effect=ValueError('Keine Berechtigung')
        session.open_requested=True
        a.r=Mock();a.status=Mock();a.live=Mock();a.native_queue=['next']
        a.r.after.return_value='result'
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))),patch('native_powerpoint_ui.mb') as dialogs:
            a.native_submit('start')
            a.r.after.call_args.args[1]()
            self.assertEqual([x.args[0] for x in session.command.call_args_list],['start'])
            self.assertEqual(a.native_error,'Keine Berechtigung')
            self.assertEqual(a.native_queue,[])
            self.assertIs(a.native_session,session)
            self.assertEqual(a.r.after.call_args.args,(1500,a.native_poll))
            dialogs.showerror.assert_not_called();dialogs.showwarning.assert_not_called()

    def test_transient_status_does_not_close_or_delete_native_presentation(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            responses=('',PENDING,'missing','1',PENDING,'2','ended')
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in responses])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),PENDING)
            self.assertEqual(session.command('status'),PENDING)
            self.assertEqual(session.command('status'),0)
            self.assertEqual(session.command('status'),PENDING)
            self.assertEqual(session.command('status'),1)
            self.assertTrue(session.path.exists())
            self.assertIsNone(session.command('stop'))
            self.assertFalse(session.path.exists())
            self.assertEqual([x.args[0][3] for x in runner.call_args_list[1:]],['start','status','status','status','status','stop'])

    def test_document_closure_requires_three_consecutive_missing_statuses(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            responses=('','1','missing','missing','1','missing','missing','missing')
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in responses])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),0)
            for expected in (PENDING,PENDING,0,PENDING,PENDING):
                self.assertEqual(session.command('status'),expected)
                self.assertTrue(session.path.exists())
            self.assertIsNone(session.command('status'))
            self.assertFalse(session.path.exists())
            self.assertTrue(Path(row['path']).exists())

    def test_retry_uses_open_session_without_second_launch(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in ('',PENDING,'1')])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),PENDING)
            self.assertEqual(session.command('start'),0)
            self.assertEqual([x.args[0][0] for x in runner.call_args_list],['/usr/bin/open','/usr/bin/osascript','/usr/bin/osascript'])

    def test_pending_start_recovers_without_stealing_focus(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();session=a.native_session
        session.row={'kind':'native_presentation','title':'Test'}
        session.count=2;session.command.side_effect=[PENDING,0,PENDING,1]
        a.r=Mock();a.status=Mock();a.live=Mock();a.native_queue=[]
        a.r.after.return_value='result';a.live_monitor_title=Mock();a.live_name=Mock()
        a.parts=Mock();a.native_target='Beamer';a.output_name=lambda target:target
        a.native_restore_focus=Mock();a.native_finished=Mock()
        # Exercise the Windows path on every CI host without registering real
        # system hotkeys or starting a long-lived presenter worker.
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))), \
             patch('native_powerpoint_ui.sys',new=SimpleNamespace(platform='win32')), \
             patch('presenter.NativePresenter') as presenter:
            a.native_submit('start')
            a.r.after.call_args.args[1]()
            a.parts.mark_live.assert_not_called()
            for index in (0,None,1):
                a.native_poll()
                a.r.after.call_args.args[1]()
                if index is not None:a.parts.mark_live.assert_called_with(session.row,index)
            self.assertEqual(a.native_last_index,1)
            self.assertIsNone(a.native_error)
            presenter.assert_called_once_with()
            a.native_stop_io()
            presenter.return_value.stop.assert_called_once_with()
        self.assertIs(a.native_session,session)
        a.native_restore_focus.assert_not_called();a.native_finished.assert_not_called()
        self.assertEqual([x.args[0] for x in session.command.call_args_list],['start','status','status','status'])

    def test_preparation_failure_restores_output_without_closing_office(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock()
        a.native_session.open_requested=False
        a.native_session.command.side_effect=ValueError('Datei fehlt')
        a.r=Mock();a.status=Mock();a.live=Mock();a.native_queue=[]
        a.native_finished=Mock()
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))):
            a.native_submit('start');a.r.after.call_args.args[1]()
        a.native_finished.assert_called_once()
        a.native_session.command.assert_called_once_with('start')

    def test_retry_only_when_start_or_status_was_not_confirmed(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();a.status=Mock();a.native_submit=Mock()
        a.native_retry_start();a.native_submit.assert_not_called()
        a.native_error='Noch nicht bereit';a.native_pending=True
        a.native_retry_start();a.native_submit.assert_not_called()
        a.native_pending=False;a.native_retry_start()
        a.native_submit.assert_called_once_with('start')

    def test_native_display_watcher_uses_physical_monitor_presence(self):
        from app import App
        from native_powerpoint_ui import NativePowerPointUI
        a=Mock();a.close_pending=False;a.cfg={}
        a.native_session=Mock();a.native_target='Beamer';a.native_missing_screen_polls=0
        a.native_started_at=0;a.native_stop_reason=None
        a.native_display_disconnected=lambda *args:NativePowerPointUI.native_display_disconnected(a,*args)
        a.native_display_lost=lambda:NativePowerPointUI.native_display_lost(a)
        w=Mock();w.assigned_screen=dict(id='mac:test',name='Beamer',x=0,y=0,width=1920,height=1080,primary=True)
        a.windows={'Beamer':(w,Mock())};a.output_name.return_value='Beamer'
        changed=dict(w.assigned_screen,y=-10,primary=False)
        with patch('app.list_displays',return_value=[changed]):
            App.watch_displays(a)
        other=dict(changed,id='mac:another')
        with patch('app.list_displays',return_value=[other]),patch('app.mac_online_display_ids',return_value={'mac:test','mac:another'}):
            for _ in range(10):App.watch_displays(a)
        with patch('app.list_displays',return_value=[]),patch('app.mac_online_display_ids',return_value=None):
            for _ in range(8):App.watch_displays(a)
        a.native_submit.assert_not_called();a.close_output.assert_not_called()
        with patch('app.list_displays',return_value=[other]),patch('app.mac_online_display_ids',return_value={'mac:another'}):
            for _ in range(5):App.watch_displays(a)
            a.native_submit.assert_not_called()
            App.watch_displays(a)
        a.native_submit.assert_called_once_with('stop');a.close_output.assert_called_once_with('Beamer')
        a.native_session.record_event.assert_called_once()
        self.assertIn('CoreGraphics',a.native_stop_reason)
        a.r.lift.assert_not_called()

    def test_app_exit_is_distinguished_from_normal_stop_and_logged(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in ('','1',APP_CLOSED)])
            session=PowerPointSession(row,home,runner,platform="darwin")
            self.assertEqual(session.command('start'),0)
            self.assertEqual(session.command('status'),APP_CLOSED)
            self.assertFalse(session.path.exists())
            log=session.log_path.read_text(encoding='utf-8')
            self.assertIn('LaunchServices öffnet native PPSX',log)
            self.assertIn('app-closed',log)
            self.assertNotIn(str(row['path']),log)
            self.assertIn('Ergebnis status',log)

    def test_app_exit_ui_reports_diagnosis_without_sending_stop(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();a.native_session.log_path=Path('/tmp/powerpoint-live.log')
        a.native_session.command.return_value=APP_CLOSED
        a.r=Mock();a.status=Mock();a.live=Mock();a.native_queue=[];a.native_finished=Mock()
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))):
            a.native_submit('status');a.r.after.call_args.args[1]()
        a.native_session.command.assert_called_once_with('status')
        a.native_finished.assert_called_once()
        self.assertIn('PowerPoint-Anwendung hat sich beendet',a.native_error)
        self.assertIn('powerpoint-live.log',a.native_error)

    def test_target_bounds_are_passed_until_first_live_position(self):
        with tempfile.TemporaryDirectory() as home:
            row=import_native(self.deck(home),home)
            runner=Mock(side_effect=[SimpleNamespace(returncode=0,stdout=x,stderr='') for x in ('',PENDING,'placement-warning:1','2')])
            session=PowerPointSession(row,home,runner,bounds=dict(x=-1920,y=0,width=1920,height=1080),platform="darwin")
            self.assertEqual(session.command('start'),PENDING)
            self.assertEqual(session.command('status'),0)
            self.assertTrue(session.placement_warning)
            self.assertEqual(session.command('next'),1)
            for i in (1,2):self.assertEqual(runner.call_args_list[i].args[0][-4:],['-1920','0','1920','1080'])
            self.assertEqual(len(runner.call_args_list[3].args[0]),8)

    def test_queued_stop_survives_status_failure(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();session=a.native_session
        session.command.side_effect=[ValueError('Office beschäftigt'),None]
        a.r=Mock();a.status=Mock();a.live=Mock();a.native_queue=[]
        a.r.after.return_value='result'
        a.native_finished=Mock()
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))):
            a.native_submit('status')
            result=a.r.after.call_args.args[1]
            a.stop_native()
            result()
            a.r.after.call_args.args[1]()
        self.assertEqual([x.args[0] for x in session.command.call_args_list],['status','stop'])
        a.native_finished.assert_called_once()

    def test_shutdown_callback_after_stop_failure_and_inflight_status(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI()
        a.native_session=Mock();session=a.native_session
        session.command.side_effect=[ValueError('status failed'),ValueError('stop failed')]
        a.native_queue=[];a.r=Mock();a.status=Mock()
        a.r.after.side_effect=['status-result','deadline','stop-result']
        callback=Mock()
        def immediate_thread(*args,**kwargs):
            return SimpleNamespace(start=kwargs['target'])
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=immediate_thread)),patch('native_powerpoint_ui.mb') as dialogs:
            a.native_submit('status')
            initial_poll=a.r.after.call_args.args[1]
            a.shutdown_native(callback)
            self.assertEqual(a.native_queue,['stop'])
            callback.assert_not_called()
            initial_poll()
            self.assertEqual(session.command.call_args.args,('stop',))
            a.r.after.call_args.args[1]()
            callback.assert_called_once_with('stop failed')
            dialogs.showerror.assert_not_called();dialogs.showwarning.assert_not_called()
            self.assertIsNone(a.native_session)
            a.native_shutdown_done('late timeout')
            callback.assert_called_once()

    def test_shutdown_timeout_detaches_unresponsive_session_once(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();a.native_pending=True
        a.native_queue=['next'];a.r=Mock();a.status=Mock()
        a.r.after.return_value='deadline'
        callback=Mock()
        a.shutdown_native(callback)
        a.r.after.assert_called_once()
        self.assertEqual(a.r.after.call_args.args[0],10000)
        self.assertEqual(a.native_queue,['stop'])
        a.r.after.call_args.args[1]()
        callback.assert_called_once_with('PowerPoint antwortet nicht rechtzeitig.')
        self.assertIsNone(a.native_session)
        a.native_shutdown_done()
        callback.assert_called_once()

    def test_shutdown_stops_idle_session_without_restoring_windows(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=NativePowerPointUI();a.native_session=Mock();a.native_session.command.return_value=None
        a.native_queue=[];a.r=Mock();a.status=Mock();a.r.after.side_effect=['deadline','stop-result']
        callback=Mock()
        with patch('native_powerpoint_ui.threading',new=SimpleNamespace(Thread=lambda *args,**kw:SimpleNamespace(start=kw['target']))):
            a.shutdown_native(callback)
            a.r.after.call_args.args[1]()
        callback.assert_called_once_with(None)
        self.assertIsNone(a.native_session)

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
