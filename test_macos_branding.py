"""Regression tests for the platform-specific branding and Aqua reopen hook."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from PIL import Image
from app import App

spec=importlib.util.spec_from_file_location('prepare_branding',Path(__file__).parent/'packaging'/'prepare_branding.py')
branding=importlib.util.module_from_spec(spec)
spec.loader.exec_module(branding)

class BrandingTests(unittest.TestCase):
    def test_mac_icon_transparency_and_emblem(self):
        icon=branding.mac_icon(Image.new('RGB',(190,152),(100,50,20)),(250,248,245))
        self.assertEqual(icon.size,(1024,1024))
        self.assertEqual(icon.mode,'RGBA')
        for point in [(0,0),(1023,1023),(96,96),(927,927)]:
            self.assertEqual(icon.getpixel(point)[3],0)
        self.assertEqual(icon.getpixel((512,512)),(100,50,20,255))
        self.assertEqual(icon.getpixel((512,110)),(250,248,245,255))
        self.assertEqual(icon.getchannel('A').getbbox(),(96,96,928,928))

    def test_generated_mac_formats_match(self):
        with tempfile.TemporaryDirectory() as folder:
            assets=Path(folder)
            (assets/'logo.webp.b64').write_bytes((branding.ASSETS/'logo.webp.b64').read_bytes())
            with patch.object(branding,'ASSETS',assets):
                branding.generate()
            with Image.open(assets/'mac-app-icon.png') as png, Image.open(assets/'WorshipStudio.icns') as icns:
                self.assertEqual(png.convert('RGBA').tobytes(),icns.convert('RGBA').tobytes())
            with Image.open(assets/'app-icon.png') as windows:
                self.assertEqual(windows.mode,'RGB')
                self.assertEqual(windows.size,(256,256))

    def test_dock_reopen_does_not_touch_presentations(self):
        a=Mock()
        a.close_pending=False
        a.reopen_job=None
        a.r.state.return_value='iconic'
        a.r.winfo_exists.return_value=True
        a.restore_main_window=lambda:App.restore_main_window(a)
        App.reopen_application(a)
        a.r.after_idle.assert_called_once_with(a.restore_main_window)
        a.r.after_idle.call_args.args[0]()
        a.r.deiconify.assert_called_once()
        a.r.lift.assert_called_once()
        a.r.focus_force.assert_called_once()
        a.stop_camera.assert_not_called()
        a.stop_timer.assert_not_called()
        a.close_all_outputs.assert_not_called()
        a.go.assert_not_called()
        a.r.reset_mock()
        a.r.state.return_value='normal'
        App.restore_main_window(a)
        a.r.deiconify.assert_not_called()
        a.r.lift.assert_called_once()
        a.close_pending=True
        a.r.reset_mock()
        App.reopen_application(a)
        a.r.after_idle.assert_not_called()
