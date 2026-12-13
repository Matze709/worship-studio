import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk

from combination_tools import compatible, make_combination, combination_parts, combination_slides, regions, group_positions, child_rows, release_combination, migrate_combinations, replace_combination_content, position_label, blend_text_background, transparency_value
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
    def test_transparency(self):
        from PIL import Image
        frame=Image.new('RGB',(8,8),(200,100,50))
        for alpha,expected in [(0,(0,0,0)),(50,(100,50,25)),(100,(200,100,50))]:
            result=blend_text_background(frame,(2,2,4,4),'#000000',alpha)
            self.assertEqual(result.getpixel((3,3)),expected)
            self.assertEqual(result.getpixel((0,0)),(200,100,50))
            self.assertEqual(frame.getpixel((3,3)),(200,100,50))
        group=make_combination(CAM,SONG,'overlay',50,transparency=65)
        self.assertEqual(json.loads(json.dumps(group))['transparency'],70)
        self.assertEqual([transparency_value(v) for v in range(0,101,10)],list(range(0,101,10)))
        self.assertEqual([transparency_value(v) for v in (4,5,14,15,64,65,99)], [0,10,10,20,60,70,100])
        with self.assertRaises(ValueError):transparency_value(101)
        with self.assertRaises(ValueError):make_combination(CAM,SONG,transparency=-1)
    def test_position_labels(self):
        import copy
        cam,song=copy.deepcopy(CAM),copy.deepcopy(SONG)
        heading={'kind':'heading','title':'Lobpreis'}
        note={'kind':'note','title':'Ansage'}
        rows=[heading,cam,note,song]
        self.assertEqual(position_label(rows,song),'04 · Lied')
        self.assertEqual(position_label(rows,note),'03 · Ansage')
        group=make_combination(cam,song)
        group_positions(rows,cam,song,group)
        self.assertEqual(position_label(rows,cam,group),'02.1 · Kamera')
        self.assertEqual(position_label(rows,song,group),'02.2 · Lied')
        self.assertEqual(position_label(rows,note),'03 · Ansage')
        release_combination(rows,group)
        self.assertEqual(position_label(rows,song),'03 · Lied')
    def test_group_release_and_move(self):
        import copy
        from plan_groups import drag_entry
        cam,song=copy.deepcopy(CAM),copy.deepcopy(SONG)
        heading={'kind':'heading','title':'Lobpreis'}
        other={'kind':'note','title':'Ansage'}
        rows=[heading,song,other,cam]
        group=make_combination(cam,song)
        self.assertEqual(group_positions(rows,cam,song,group),1)
        self.assertEqual(rows,[heading,group,other])
        self.assertIs(child_rows(group)[0],song)
        self.assertIs(child_rows(group)[1],cam)
        self.assertEqual(drag_entry(rows,1,3),2)
        self.assertEqual(rows,[heading,other,group])
        self.assertEqual(release_combination(rows,group),2)
        self.assertIs(rows[2],song);self.assertIs(rows[3],cam)
        self.assertEqual(rows,[heading,other,song,cam])
    def test_legacy_migration(self):
        import copy
        cam,song=copy.deepcopy(CAM),copy.deepcopy(SONG)
        old=make_combination(cam,song)
        rows=[cam,old,song]
        self.assertEqual(migrate_combinations(rows),1)
        self.assertEqual(rows,[old])
        self.assertTrue(old['grouped'])
        self.assertEqual(migrate_combinations(rows),0)
        restored=json.loads(json.dumps(rows))
        release_combination(restored,restored[0])
        self.assertEqual(restored,[cam,song])
        # Ambiguous duplicates are not silently consumed.
        old=make_combination(cam,song)
        rows=[cam,old,song,copy.deepcopy(song)]
        self.assertEqual(migrate_combinations(rows),0)
        release_combination(rows,old)
        self.assertEqual(rows,[cam,song,song])
        # Missing original is restored from its snapshot.
        old=make_combination(cam,song)
        rows=[old,song]
        release_combination(rows,old)
        self.assertEqual(rows,[cam,song])
    def test_replace_child(self):
        import copy
        cam,song=copy.deepcopy(CAM),copy.deepcopy(SONG)
        new={'kind':'note','title':'Neuer Text'}
        rows=[cam,song,new]
        group=make_combination(cam,song)
        group_positions(rows,cam,song,group)
        revised=make_combination(cam,new,'pip',30)
        self.assertEqual(replace_combination_content(rows,group,new,revised),0)
        self.assertIs(rows[1],song)
        self.assertIs(revised['content'],new)
        release_combination(rows,revised)
        self.assertEqual(rows,[cam,new,song])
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
                    import copy
                    cam,song=copy.deepcopy(CAM),copy.deepcopy(SONG)
                    a.append(cam);a.append(song)
                    group=make_combination(cam,song,'overlay',50,transparency=65)
                    index=group_positions(a.rows,cam,song,group);a.refresh(index)
                    self.assertEqual(len(a.rows),1)
                    self.assertEqual(a.list.row_offsets(),[0,173])
                    self.assertEqual(a.list.row_at(125),0)
                    self.assertEqual(len(child_rows(group)),2)
                    self.assertEqual(a.preview.mode,'combination')
                    self.assertEqual(a.preview.combo_transparency,70)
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
                        self.assertEqual(a.live.combo_transparency,70)
                        self.assertEqual(a.windows['Beamer'][1].combo_transparency,70)
                        frame=Image.new('RGB',(320,180),'red')
                        callbacks[0][0](frame)
                        self.assertIs(a.live.original,frame)
                        a.next()
                        self.assertEqual(start.call_count,1)
                        self.assertEqual(a.live.payload[1],'Zweite Zeile')
                        self.assertEqual(a.live.combo_transparency,70)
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
                    a.list.selection_clear(0,'end');a.list.selection_set(0);a.select()
                    a.remove()
                    self.assertIs(a.rows[0],cam)
                    self.assertIs(a.rows[1],song)
                    self.assertEqual(len(a.rows),3)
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
