"""Regression coverage for every presentation import route and mode."""
import json
import os
import sys
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock,patch
from PIL import Image
from presentation_import import choose_file_modes,import_with_mode,selected_presentation_importer,presentation_pages
from native_powerpoint import native_slides,PowerPointSession
from media_library import import_medium,media_row,poster
from file_drop import prepare_dropped_files
from churchtools_client import import_agenda_files
from output_profiles import selected_outputs,load_outputs

FIXTURE=Path(__file__).parent/'test_assets'/'animated-presentation.pptx'

class PresentationModeTests(unittest.TestCase):
    def test_native_preserves_animation_transition_embedded_video_and_session_copy(self):
        with tempfile.TemporaryDirectory() as folder,patch('native_powerpoint.build_native_previews',return_value={'preview_pages':[],'preview_error':'Kein Konverter'}):
            row=import_with_mode(FIXTURE,folder,'native',Mock(side_effect=AssertionError('No rasterization')))
            self.assertEqual(row['kind'],'native_presentation')
            self.assertEqual(row['slide_count'],2)
            self.assertEqual(row['presentation_mode'],'native')
            self.assertNotIn('pages',row)
            stored=Path(row['path'])
            self.assertEqual(stored.read_bytes(),FIXTURE.read_bytes())
            session=PowerPointSession(json.loads(json.dumps(row)),folder)
            session.prepare()
            self.assertEqual(session.path.suffix,'.ppsx')
            with zipfile.ZipFile(FIXTURE) as source,zipfile.ZipFile(session.path) as show:
                original_parts=set(source.namelist())-{'[Content_Types].xml','ppt/presProps.xml','ppt/slides/slide2.xml'}
                for name in original_parts:self.assertEqual(source.read(name),show.read(name),name)
                self.assertIn(b'presentationml.slideshow.main+xml',show.read('[Content_Types].xml'))
                self.assertIn(b'browse',show.read('ppt/presProps.xml'))
                self.assertEqual(source.read('ppt/slides/slide2.xml'),show.read('ppt/slides/slide2.xml'))
                self.assertTrue(session.terminal_needs_clicks)
            with zipfile.ZipFile(stored) as z:
                slide=z.read('ppt/slides/slide1.xml')
                self.assertIn(b'<p:transition',slide);self.assertIn(b'clickEffect',slide)
                self.assertTrue(any(x.endswith('.mp4') for x in z.namelist()))
                self.assertIn(b'<p:timing',z.read('ppt/slides/slide2.xml'))
            self.assertEqual(native_slides(row),[('','Folie 1'),('','Folie 2')])

    def test_choice_cancel_and_missing_confirmation(self):
        paths=['Beispiel.pptx','Beispiel.pdf','Weitere.ppt']
        with patch('presentation_import.choose_presentation_mode',side_effect=['native',None]) as choose:
            self.assertIsNone(choose_file_modes(Mock(),paths))
            self.assertEqual(choose.call_count,2)
        with patch('presentation_import.choose_presentation_mode',side_effect=['native','images']):
            modes=choose_file_modes(Mock(),paths)
        self.assertEqual(modes[str(Path(paths[0]).resolve())],'native')
        self.assertEqual(modes[str(Path(paths[2]).resolve())],'images')
        with self.assertRaisesRegex(ValueError,'nicht bestätigt'):
            selected_presentation_importer({})(FIXTURE,'unused')
        with self.assertRaises(ValueError):import_with_mode(FIXTURE,'unused',None)
        with self.assertRaises(ValueError):import_with_mode('legacy.ppt','unused','native')

    def test_catalog_and_drop_keep_native_original(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder);source=home/'Test.pptx';shutil.copyfile(FIXTURE,source)
            importer=selected_presentation_importer({str(source.resolve()):'native'})
            previews=[]
            for i in range(2):
                page=home/f'preview{i}.png';Image.new('RGB',(16,9)).save(page);previews.append(str(page))
            with patch('native_powerpoint.build_native_previews',return_value={'preview_pages':previews,'preview_error':''}):
                stored=import_medium(source,home,Mock(),importer)
                row=media_row(stored)
                self.assertEqual(row['kind'],'native_presentation')
                self.assertEqual(source.read_bytes(),Path(row['path']).read_bytes())
                self.assertEqual(poster(stored),Path(previews[0]))
                def catalog_import(path,home):
                    return media_row(import_medium(path,home,Mock(),importer))
                rows,warnings=prepare_dropped_files([source],Mock(),catalog_import,Mock(),home)
                self.assertEqual(warnings,[])
                self.assertEqual(rows[0]['kind'],'native_presentation')
                self.assertEqual(Path(rows[0]['path']).read_bytes(),FIXTURE.read_bytes())
                source.unlink()
                self.assertEqual(len(native_slides(media_row(stored))),2)

    def test_images_choice_uses_converter_and_marks_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            page=Path(folder)/'01.png';Image.new('RGB',(16,9)).save(page)
            static=Mock(return_value={'kind':'presentation','title':'Test','pages':[str(page)]})
            row=import_with_mode(FIXTURE,folder,'images',static)
            static.assert_called_once_with(FIXTURE,folder)
            self.assertEqual(row['presentation_mode'],'images')
            self.assertEqual(presentation_pages(row),[str(page)])

    def test_churchtools_attachment_modes_and_single_download_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            client=Mock()
            files=[{'filename':'Original.pptx','fileUrl':'/native'},
                   {'filename':'Bilder.pptx','fileUrl':'/images'}]
            def batch(requests):
                self.assertEqual(set(requests),{'/native','/images'})
                for url in requests:requests[url][1].write_bytes(FIXTURE.read_bytes())
                return {}
            client.download_batch.side_effect=batch
            page=Path(folder)/'page.png';Image.new('RGB',(20,10)).save(page)
            static=Mock(return_value={'kind':'presentation','pages':[str(page)]})
            with patch('native_powerpoint.build_native_previews',return_value={'preview_pages':[],'preview_error':'Kein Konverter'}):
                rows,warnings=import_agenda_files(client,[],1,True,folder,Mock(),static,
                    attachment_files=files,presentation_modes={'/native':'native','/images':'images'})
            self.assertEqual(warnings,[])
            self.assertEqual([x['kind'] for x in rows],['heading','native_presentation','presentation'])
            self.assertEqual(rows[1]['title'],'Original')
            self.assertEqual(Path(rows[1]['path']).read_bytes(),FIXTURE.read_bytes())
            self.assertEqual(rows[2]['presentation_mode'],'images')
            self.assertTrue(rows[1]['churchtools_attachment'])
            client.download_batch.assert_called_once();client.event_files.assert_not_called();static.assert_called_once()

    def test_native_timings_toggle_is_saved_for_next_start(self):
        from app import App
        a=Mock();row={'kind':'native_presentation','title':'Test'}
        App.toggle_native_timings(a,row)
        self.assertTrue(row['native_use_timings'])
        a.autosave.assert_called_once()
        App.toggle_native_timings(a,row)
        self.assertFalse(row['native_use_timings'])
        self.assertEqual(a.autosave.call_count,2)

    def test_native_default_one_output_but_explicit_choice_preserved(self):
        profiles=load_outputs({})
        row={'kind':'native_presentation'}
        self.assertEqual(selected_outputs(row,profiles),['Beamer'])
        self.assertEqual(selected_outputs(dict(row,outputs=['Stage']),profiles),['Stage'])
        self.assertEqual(selected_outputs({'kind':'presentation'},profiles),['Beamer','Stage','Zusatz'])

    def test_native_go_preserves_outputs_without_confirmation(self):
        from app import App
        row={'kind':'native_presentation','outputs':['Beamer','Stage']}
        a=Mock();a.close_pending=False
        a.idx.return_value=0;a.parts.curselection.return_value=(0,)
        a.rows=[row];a.slides=[('', 'Folie 1')];a.native_session=None
        a.colors.return_value=('black','white');a.monitor_output='Stage'
        screens={'Stage':Mock()};a.output_screens.return_value=screens
        for selected,expected in [(['Beamer','Stage'],'Stage'),(['Beamer'],'Beamer'),(['Beamer','Zusatz'],'Beamer')]:
            a.row_outputs.return_value=selected
            with patch('app.mb.askyesno') as yes,patch('app.mb.askokcancel') as ok:
                App.go(a)
            yes.assert_not_called();ok.assert_not_called()
            a.output_screens.assert_called_with(selected,allow_missing=True)
            a.start_native.assert_called_with(row,selected,screens)
            a.set_row_outputs.assert_not_called()
            self.assertEqual(row['outputs'],['Beamer','Stage'])

    def test_native_start_immediately_without_confirmation(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=Mock();a.data_home='unused';a.native_preview_jobs=set()
        window=Mock();a.windows={'Beamer':(window,Mock())}
        a.output_name.return_value='Beamer'
        row={'kind':'native_presentation','title':'Test'}
        with patch('native_powerpoint_ui.powerpoint_available',return_value=True), \
                patch('native_powerpoint_ui.PowerPointSession') as session, \
                patch('native_powerpoint_ui.mb') as dialogs:
            NativePowerPointUI.start_native(a,row,['Beamer'],{})
        self.assertEqual(dialogs.mock_calls,[])
        session.assert_called_once_with(row,'unused',bounds=None)
        window.withdraw.assert_not_called()
        window.attributes.assert_any_call('-topmost',True)
        a.native_submit.assert_called_once_with('start')
        a.status.set.assert_called_with('PowerPoint startet · Beamer')

    def test_native_start_opens_both_selected_screens(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=Mock();a.data_home='unused';a.native_preview_jobs=set();a.monitor_output='Beamer'
        a.windows={key:(Mock(),Mock()) for key in ('Beamer','Stage')}
        a.output_name.return_value='Beamer'
        row={'kind':'native_presentation','title':'Test'}
        with patch('native_powerpoint_ui.powerpoint_available',return_value=True),patch('native_powerpoint_ui.PowerPointSession'):
            NativePowerPointUI.start_native(a,row,['Beamer','Stage'],{})
        self.assertEqual(a.native_mirror_ids,('Stage',))
        a.window.assert_any_call('Beamer',None,checked=True)
        a.window.assert_any_call('Stage',None,checked=True)
        a.windows['Beamer'][0].withdraw.assert_not_called()
        self.assertTrue(a.native_curtain)
        a.windows['Stage'][0].withdraw.assert_not_called()

    def test_native_start_skips_disconnected_monitor_and_uses_connected_output(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=Mock();a.data_home='unused';a.native_preview_jobs=set();a.monitor_output='Beamer'
        a.windows={'Stage':(Mock(),Mock())};a.output_name.side_effect=lambda n:n
        row={'kind':'native_presentation','title':'Test'}
        screen={'id':'stage','x':0,'y':0,'width':1920,'height':1080}
        with patch('native_powerpoint_ui.powerpoint_available',return_value=True),patch('native_powerpoint_ui.PowerPointSession'):
            NativePowerPointUI.start_native(a,row,['Beamer','Stage'],{'Beamer':None,'Stage':screen})
        a.window.assert_called_once_with('Stage',screen,checked=True)
        self.assertEqual(a.native_target,'Stage')
        self.assertEqual(a.native_mirror_ids,())
        self.assertEqual(a._offline_live_ids,{'Beamer'})

    def test_native_start_still_reports_missing_powerpoint(self):
        from native_powerpoint_ui import NativePowerPointUI
        a=Mock()
        with patch('native_powerpoint_ui.powerpoint_available',return_value=False), \
                patch('native_powerpoint_ui.PowerPointSession') as session, \
                patch('native_powerpoint_ui.mb') as dialogs:
            NativePowerPointUI.start_native(a,{'kind':'native_presentation'},['Beamer'],{})
        dialogs.showerror.assert_called_once()
        session.assert_not_called()
        a.native_submit.assert_not_called()

    def test_native_preview_failure_does_not_change_playback_kind(self):
        from native_powerpoint import build_native_previews,native_preview_pages,import_native
        with tempfile.TemporaryDirectory() as folder:
            row=import_native(FIXTURE,folder)
            with patch('presentation_import.import_presentation',side_effect=ValueError('Keine Vorschau möglich')):
                row.update(build_native_previews(row,folder))
            self.assertEqual(row['kind'],'native_presentation')
            self.assertEqual(native_preview_pages(row),[])
            self.assertIn('Keine Vorschau',row['preview_error'])
            self.assertEqual(Path(row['path']).read_bytes(),FIXTURE.read_bytes())

    def test_dialog_buttons_native_images_and_cancel(self):
        import tkinter as tk
        from tkinter import ttk
        from presentation_import import choose_presentation_mode
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            def button(label):
                def click():
                    def walk(w):
                        for child in w.winfo_children():
                            yield child
                            yield from walk(child)
                    for child in walk(root):
                        if isinstance(child,ttk.Button) and child.cget('text')==label:
                            child.invoke();return
                    for child in root.winfo_children():
                        if isinstance(child,tk.Toplevel):child.destroy()
                root.after(100,click)
            for label,expected in [('Als echte PowerPoint importieren','native'),
                                   ('Als Folienbilder importieren','images'),('Abbrechen',None)]:
                button(label)
                self.assertEqual(choose_presentation_mode(root,'Test.pptx'),expected)
        finally:root.destroy()

    @unittest.skipUnless(sys.platform in ('darwin','win32') and os.environ.get('WORSHIP_TEST_POWERPOINT')=='1',
                         'Optionaler echter Office-Test auf einem Mac mit installiertem PowerPoint')
    def test_real_powerpoint_start_and_stop_opt_in(self):
        import time
        from native_powerpoint import import_native,powerpoint_available,PENDING
        self.assertTrue(powerpoint_available(),'Microsoft PowerPoint muss installiert sein.')
        with tempfile.TemporaryDirectory() as folder:
            # Make the final slide genuinely static for cross-platform end-hold.
            from xml.dom import minidom
            static=Path(folder)/'static-final.pptx'
            with zipfile.ZipFile(FIXTURE) as source,zipfile.ZipFile(static,'w') as dest:
                for name in source.namelist():
                    data=source.read(name)
                    if name=='ppt/slides/slide2.xml':
                        doc=minidom.parseString(data)
                        for node in list(doc.getElementsByTagName('p:timing')):node.parentNode.removeChild(node)
                        data=doc.toxml(encoding='UTF-8')
                    dest.writestr(name,data)
            row=import_native(static,folder)
            session=PowerPointSession(row,folder)
            try:
                position=session.command('start')
                deadline=time.monotonic()+30
                while position==PENDING and time.monotonic()<deadline:
                    time.sleep(1.5)
                    position=session.command('status')
                self.assertEqual(position,0)
                # Make sure the show survives several normal status cycles.
                for _ in range(3):
                    time.sleep(1.5)
                    self.assertEqual(session.command('status'),0)
                    self.assertTrue(session.path.exists())
                # Exercise the actual Office boundary, not just a mocked runner.
                for _ in range(session.count*4):
                    if position==session.count-1:break
                    position=session.command('next')
                    time.sleep(.5)
                self.assertEqual(position,session.count-1)
                for _ in range(3):
                    self.assertEqual(session.command('next'),session.count-1)
                    self.assertEqual(session.command('status'),session.count-1)
                self.assertTrue(session.path.exists())
                self.assertEqual(session.command('previous'),session.count-2)
            finally:session.command('stop')
