import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import tkinter as tk
import zipfile

from PIL import Image
from presentation_import import import_presentation, presentation_pages, render_pdf

class PresentationImportTests(unittest.TestCase):
    def make_pdf(self,path):
        first=Image.new('RGB',(320,180),(230,30,30))
        second=Image.new('RGB',(320,180),(20,50,220))
        first.save(path,format='PDF',save_all=True,append_images=[second])

    def test_pdf_import_preserves_order_and_source_independence(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'Gottesdienst.pdf'
            self.make_pdf(source)
            row=import_presentation(source,base/'data')
            self.assertEqual(row['kind'],'presentation')
            self.assertEqual(row['title'],'Gottesdienst')
            source.unlink()
            restored=json.loads(json.dumps(row))
            pages=presentation_pages(restored)
            self.assertEqual(len(pages),2)
            for i,path in enumerate(pages):
                with Image.open(path) as im:
                    self.assertEqual(im.size,(1920,1080))
                    r,g,b=im.getpixel((960,540))
                    self.assertGreater(r if i==0 else b,180)
                    self.assertLess(b if i==0 else r,80)
            from studio_ui import check_plan
            self.assertEqual(check_plan([restored],lambda r:[],str),[])
            Path(pages[0]).unlink()
            with self.assertRaises(ValueError):presentation_pages(restored)
            self.assertTrue(check_plan([restored],lambda r:[],str))

    def test_powerpoint_conversion_contract(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            for suffix in ('.pptx','.ppt'):
                source=base/('Präsentation'+suffix);source.write_bytes(b'fake Office fixture')
                def converter(original,work):
                    self.assertEqual(original,source.resolve())
                    pdf=work/'converted.pdf';self.make_pdf(pdf);return pdf
                row=import_presentation(source,base/'data',converter=converter)
                self.assertEqual(row['source_name'],source.name)
                self.assertEqual(len(presentation_pages(row)),2)
                self.assertEqual(source.read_bytes(),b'fake Office fixture')

    def test_macos_conversion_uses_own_workdir_and_normal_document_open(self):
        from presentation_import import convert_powerpoint
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'Original.pptx';work=base/'studio-work';work.mkdir()
            with zipfile.ZipFile(source,'w') as z:z.writestr('[Content_Types].xml','<Types/>')
            original=source.read_bytes()
            def convert(args,timeout):
                self.assertEqual(timeout,45)
                self.assertEqual(args[0],'/usr/bin/osascript')
                self.assertNotIn('active presentation',args[2])
                self.assertIn('get name of every presentation',args[2])
                pdf=Path(args[-2])
                self.assertEqual(pdf.parent,work)
                self.make_pdf(pdf)
            with patch('presentation_import.sys.platform','darwin'), \
                    patch('presentation_import.libreoffice_path',return_value=None), \
                    patch('presentation_import.Path.is_dir',return_value=True), \
                    patch('presentation_import.open_powerpoint_document') as launch, \
                    patch('presentation_import.run_conversion',side_effect=convert):
                pdf=convert_powerpoint(source,work)
            launch.assert_called_once()
            opened=launch.call_args.args[0]
            self.assertEqual(opened.parent,work)
            self.assertTrue(launch.call_args.kwargs['background'])
            self.assertEqual(opened.read_bytes(),original)
            self.assertEqual(source.read_bytes(),original)
            self.assertTrue(pdf.is_file())

    def test_launchservices_uses_argument_list_and_background_flag(self):
        from presentation_import import open_powerpoint_document
        runner=Mock(return_value=Mock(returncode=0))
        path=Path('/tmp/Test & Präsentation.pptx')
        open_powerpoint_document(path,runner=runner,background=True)
        self.assertEqual(runner.call_args.args[0],['/usr/bin/open','-g','-a','Microsoft PowerPoint',str(path.absolute())])
        self.assertEqual(runner.call_args.kwargs['timeout'],15)

    def test_failed_import_leaves_no_partial_deck(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'broken.pdf';source.write_bytes(b'invalid')
            with self.assertRaises(Exception):import_presentation(source,base/'data')
            self.assertEqual(list((base/'data'/'presentations').iterdir()),[])
            with self.assertRaises(ValueError):presentation_pages({'pages':[]})
            with self.assertRaises(ValueError):import_presentation(base/'missing.pptx',base/'data')

    def test_presentation_preview_and_live(self):
        import app
        import time
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest('No display: '+str(exc))
        root.withdraw()
        a=None
        try:
            with tempfile.TemporaryDirectory() as d:
                base=Path(d);source=base/'Test.pdf';self.make_pdf(source)
                # Retain the temporary home until after closing the application.
                # Any unexpected modal is a test failure, not a blocking UI.
                with patch.object(app,'HOME',base),patch.object(app.App,'data_home',base), \
                     patch.object(app.mb,'showerror',side_effect=lambda *args,**kw:self.fail(str(args))), \
                     patch.object(app.mb,'showwarning',side_effect=lambda *args,**kw:self.fail(str(args))), \
                     patch.object(app.mb,'askokcancel',return_value=True):
                    try:
                        a=app.App(root)
                        row=import_presentation(source,base);row['outputs']=['Beamer']
                        a.append(row)
                        self.assertEqual(a.slides,[('','Folie 1'),('','Folie 2')])
                        # Image previews are intentionally asynchronous. Pump
                        # Tk until the worker has delivered the first slide.
                        root.deiconify()
                        deadline=time.monotonic()+5
                        while a.preview.mode!='image' and time.monotonic()<deadline:
                            root.update()
                            time.sleep(.01)
                        self.assertEqual(a.preview.mode,'image',a.status.get())
                        self.assertGreater(a.preview.original.getpixel((100,100))[0],180)
                        a.go()
                        self.assertEqual(a.live.mode,'image')
                        self.assertGreater(a.live.original.getpixel((100,100))[0],180)
                        a.next()
                        self.assertGreater(a.live.original.getpixel((100,100))[2],180)
                        self.assertEqual(a.parts.live_index,1)
                        self.assertIs(a.parts.live_row,a.rows[0])
                        a.black()
                        self.assertIsNone(a.parts.live_row)
                    finally:
                        if a is not None:
                            self.assertTrue(a.close())
        finally:
            try:root.destroy()
            except tk.TclError:pass


if __name__=='__main__':unittest.main()
