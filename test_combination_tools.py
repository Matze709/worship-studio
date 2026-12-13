import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk

from combination_tools import compatible, make_combination, combination_parts, combination_slides, regions
from importer import section_key
from studio_ui import format_timer, check_plan

CAM={'kind':'camera','title':'Kamera','device':0}
SONG={'kind':'song','title':'Lied','outputs':['Beamer'],'song':{'metadata':{'Title':'Lied'},'sections':[{'label':'Vers 1','text':'Erste Zeile'},{'label':'Refrain','text':'Zweite Zeile'}],'order':['Vers 1','Refrain','Vers 1']}}

class CombinationTests(unittest.TestCase):
    def test_snapshot_and_order(self):
        row=make_combination(SONG,CAM,'split',60)
        self.assertEqual(row['visual']['kind'],'camera')
        self.assertEqual(row['outputs'],['Beamer'])
        self.assertIsNot(row['content']['song'],SONG['song'])
        restored=json.loads(json.dumps(row))
        self.assertEqual(combination_slides(restored,lambda r:[],section_key,format_timer),[('Vers 1','Erste Zeile'),('Refrain','Zweite Zeile'),('Vers 1','Erste Zeile')])
        self.assertEqual(check_plan([restored],lambda r:[],section_key),[])
        self.assertFalse(compatible(CAM,CAM))
        with self.assertRaises(ValueError):make_combination(CAM,CAM)
        with self.assertRaises(ValueError):make_combination(CAM,SONG,'invalid')
        with self.assertRaises(ValueError):make_combination(CAM,SONG,ratio=100)
    def test_bible_timer_and_image(self):
        ref={'kind':'bible_reference','title':'Joh 3,16','reference':'Joh 3,16'}
        row=make_combination(CAM,ref,'overlay',30)
        self.assertEqual(combination_slides(row,lambda r:[(r,'Text')],section_key,format_timer),[('Joh 3,16','Text')])
        timer=make_combination(CAM,{'kind':'countdown','title':'Timer','seconds':75},'pip',35)
        self.assertEqual(combination_slides(timer,lambda r:[],section_key,format_timer),[('','01:15')])
        with tempfile.TemporaryDirectory() as d:
            row=make_combination({'kind':'image','title':'Bild','path':str(Path(d)/'missing.png')},ref)
            with self.assertRaises(ValueError):combination_parts(row)
    def test_layout_regions(self):
        for mode in ('split','pip','overlay'):
            for reverse in (False,True):
                for ratio in (25,50,75):
                    visual,text,cover=regions(mode,ratio,reverse,10,20,960,540)
                    for x,y,w,h in (visual,text):
                        self.assertGreater(w,0);self.assertGreater(h,0)
                        self.assertGreaterEqual(x,10);self.assertGreaterEqual(y,20)
                        self.assertLessEqual(x+w,970.01);self.assertLessEqual(y+h,560.01)
                    if mode=='split':
                        self.assertFalse(cover)
                        self.assertTrue(visual[0]+visual[2]<=text[0] or text[0]+text[2]<=visual[0])
                    else:self.assertTrue(cover)
    def test_live_camera_reused_across_slides(self):
        import app
        from PIL import Image
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest('No display: '+str(e))
        root.withdraw()
        a=None
        try:
            with tempfile.TemporaryDirectory() as d:
                with patch.object(app,'HOME',Path(d)),patch.object(app.App,'data_home',Path(d)):
                    a=app.App(root)
                    a.append(make_combination(CAM,SONG,'split',50))
                    self.assertEqual(a.preview.mode,'combination')
                    self.assertEqual(a.preview.payload[1],'Erste Zeile')
                    callbacks=[]
                    def camera(device,active,on_frame=None,on_error=None):
                        a.cam_stop=threading.Event()
                        callbacks.append((on_frame,on_error,a.cam_stop))
                    with patch.object(a,'start_camera',side_effect=camera) as start:
                        a.go()
                        self.assertEqual(start.call_count,1)
                        self.assertEqual(a.windows['Beamer'][1].mode,'combination')
                        self.assertEqual(a.live.payload[1],'Erste Zeile')
                        frame=Image.new('RGB',(320,180),'red')
                        callbacks[0][0](frame)
                        self.assertIs(a.live.original,frame)
                        a.next()
                        self.assertEqual(start.call_count,1)
                        self.assertEqual(a.live.payload[1],'Zweite Zeile')
                        self.assertIs(a.live.original,frame)
                        self.assertFalse(callbacks[0][2].is_set())
                        a.append({'kind':'note','title':'Andere Position','outputs':['Beamer']})
                        self.assertEqual(a.live.payload[1],'Zweite Zeile')
                        a.go()
                        self.assertTrue(callbacks[0][2].is_set())
                        self.assertEqual(a.live.mode,'text')
                        self.assertEqual(a.live.payload[1],'Andere Position')
                    a.black()
                    self.assertIsNone(a.combo_session)
                    a.close_all_outputs()
                    with patch.object(app.mb,'askokcancel',return_value=True):a.close()
                    a=None
        finally:
            if a is not None:
                with patch.object(app.mb,'askokcancel',return_value=True):a.close()
            else:
                try:root.destroy()
                except tk.TclError:pass

if __name__=='__main__':unittest.main()
