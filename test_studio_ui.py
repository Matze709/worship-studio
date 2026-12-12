import tempfile, unittest, tkinter as tk
from pathlib import Path
from unittest.mock import patch
import app
from studio_ui import check_plan, format_timer, slide_heading

class StudioFeatures(unittest.TestCase):
    def test_timer(self):
        self.assertEqual(format_timer(60.1),'01:01')
        self.assertEqual(format_timer(-1),'00:00')
        self.assertEqual(format_timer(3601),'01:00:01')
    def test_headings(self):
        self.assertFalse(slide_heading('song','Aus',True))
        self.assertTrue(slide_heading('song','Standard',True))
        self.assertFalse(slide_heading('song','Standard',False))
        self.assertTrue(slide_heading('bible_reference','Aus',False))
    def test_preflight(self):
        rows=[{'kind':'song','title':'Missing'},
              {'kind':'bible_reference','reference':'Joh 3,16'},
              {'kind':'countdown','seconds':0},
              {'kind':'note','outputs':[]},
              {'kind':'note','title':'OK'}]
        def resolve(ref):raise ValueError('Bibel fehlt')
        self.assertEqual([i for i,_ in check_plan(rows,resolve,app.section_key)],[0,1,2,3])
    def test_gui_live_is_independent(self):
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No display: '+str(e))
        root.withdraw()
        a=None
        try:
            with tempfile.TemporaryDirectory() as d:
                with patch.object(app,'HOME',Path(d)),patch.object(app.App,'data_home',Path(d)):
                    a=app.App(root)
                    a.append({'title':'First','kind':'note','outputs':['Beamer']})
                    a.go()
                    self.assertEqual(a.live.payload[1],'First')
                    a.append({'title':'Second','kind':'note','outputs':['Beamer']})
                    self.assertEqual(a.preview.payload[1],'Second')
                    self.assertEqual(a.live.payload[1],'First')
                    a.black()
                    self.assertEqual(a.live.payload[1],'')
                    a.close();a=None
        finally:
            if a is not None:a.close()
            else:
                try:root.destroy()
                except tk.TclError:pass

if __name__=='__main__':unittest.main()
