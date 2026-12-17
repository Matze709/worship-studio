import json
import unittest
from rich_notes import normalize_runs
from camera_tools import camera_source

class RichCameraTests(unittest.TestCase):
    def test_camera_library_available(self):
        import sys
        if sys.platform in ('win32','darwin'):
            from cv2_enumerate_cameras import enumerate_cameras
            self.assertTrue(callable(enumerate_cameras))
    def test_runs(self):
        runs=normalize_runs([{'text':'Hallo ','bold':True,'size':48},{'text':'Welt','bold':True,'size':48},{'text':'\nNächste Zeile','strike':True,'size':32}])
        self.assertEqual(len(runs),2)
        self.assertEqual(runs[0]['text'],'Hallo Welt')
        self.assertTrue(runs[0]['bold'])
        self.assertTrue(runs[1]['strike'])
        self.assertEqual(runs[1]['size'],32)
        self.assertEqual(normalize_runs(json.loads(json.dumps(runs))),runs)
        self.assertEqual(normalize_runs(None,'Alt')[0]['text'],'Alt')
    def test_underline_runs_preserved(self):
        runs=normalize_runs([{'text':'Unterstrichen','underline':True},{'text':' normal'},{'text':' kursiv','italic':True,'underline':True}])
        self.assertEqual(len(runs),3)
        self.assertTrue(runs[0]['underline'])
        self.assertFalse(runs[1]['underline'])
        self.assertTrue(runs[2]['italic'])
        self.assertEqual(normalize_runs(json.loads(json.dumps(runs))),runs)
    def test_camera_remapping(self):
        saved={'name':'USB Camera','path':'device-a','index':0,'backend':700}
        devices=[dict(saved,index=3),dict(saved,path='device-b',index=0)]
        self.assertEqual(camera_source(saved,devices),(3,700))
        with self.assertRaises(ValueError):camera_source(saved,devices[1:])
        self.assertEqual(camera_source(0),(0,None))
        self.assertEqual(camera_source('rtsp://example.invalid'),('rtsp://example.invalid',None))
        with self.assertRaises(ValueError):camera_source(dict(saved,path=''),devices)
