import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from file_drop import drop_boundary,prepare_dropped_files,install_file_drop

class FileDropTests(unittest.TestCase):
    def test_insertion_boundaries(self):
        self.assertEqual(drop_boundary([0],40),0)
        self.assertEqual([drop_boundary([0,56,112],y) for y in (-1,10,28,55,60,90,120)],[0,0,1,1,1,2,2])
    def test_mixed_files_keep_order_and_skip_unsupported(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            paths=[root/name for name in ('Bild mit Leerzeichen.JPG','Lied.sng','Unbekannt.txt','Folien.PPTX','Text.pdf')]
            for p in paths:p.write_bytes(b'example')
            def image(path):return root/'stored.jpg'
            def presentation(path,home):return {'kind':'presentation','title':path.stem,'pages':['slide.png']}
            def song(raw):return {'metadata':{'Title':'Mein Lied'},'sections':[{'label':'Vers 1','text':'Beispiel'}],'order':['Vers 1']}
            rows,warnings=prepare_dropped_files(paths,image,presentation,song,root)
            self.assertEqual([r['kind'] for r in rows],['image','song','presentation','presentation'])
            self.assertEqual([r['title'] for r in rows],['Bild mit Leerzeichen','Mein Lied','Folien','Text'])
            self.assertEqual(len(warnings),1)
            self.assertIn('Unbekannt.txt',warnings[0])

    def make_native_drop(self):
        canvas=Mock()
        canvas.winfo_rootx.return_value=100;canvas.winfo_rooty.return_value=50
        canvas.winfo_width.return_value=250;canvas.winfo_height.return_value=200
        state={'top':0,'now':0.,'serial':0}
        jobs={};bindings={}
        total=1120
        canvas.canvasy.side_effect=lambda y:state['top']+y
        canvas.yview.side_effect=lambda:(state['top']/total,(state['top']+200)/total)
        def scroll(units,mode):
            self.assertEqual(mode,'units')
            state['top']=max(0,min(total-200,state['top']+units*28))
        canvas.yview_scroll.side_effect=scroll
        def after(delay,callback):
            state['serial']+=1
            key=state['serial'];jobs[key]=(delay,callback)
            return key
        canvas.after.side_effect=after
        canvas.after_cancel.side_effect=lambda key:jobs.pop(key)
        canvas.dnd_bind.side_effect=lambda name,fn:bindings.update({name:fn})
        canvas.bind.side_effect=lambda name,fn,**kwargs:bindings.update({name:fn})
        canvas.tk.splitlist.return_value=('Bild mit Leerzeichen.png','Ton.mp3')
        browser=SimpleNamespace(canvas=canvas,row_offsets=lambda:list(range(0,total+1,56)),schedule=Mock())
        app=SimpleNamespace(r=Mock(),file_drop_busy=False,import_dropped_files=Mock())
        app.r.grab_current.return_value=None
        dnd=SimpleNamespace(TkinterDnD=Mock(),DND_FILES='DND_Files',COPY='copy',REFUSE_DROP='refuse')
        with patch.dict('sys.modules',{'tkinterdnd2':dnd}):
            self.assertTrue(install_file_drop(app,browser))
        clock=patch('file_drop.time.monotonic',side_effect=lambda:state['now'])
        clock.start();self.addCleanup(clock.stop)
        def event(y,x=120):
            return SimpleNamespace(x_root=x,y_root=50+y,data='dummy')
        def tick():
            key,(delay,callback)=next(iter(jobs.items()))
            jobs.pop(key);state['now']+=delay/1000;callback()
        return app,browser,state,jobs,bindings,event,tick

    def test_native_drag_scrolls_to_end_and_drops_at_current_boundary(self):
        app,browser,state,jobs,bindings,event,tick=self.make_native_drop()
        self.assertEqual(bindings['<<DropEnter>>'](event(199)),'copy')
        self.assertEqual(browser.external_drop_slot,4)
        self.assertEqual(len(jobs),1)
        for _ in range(25):
            if not jobs:break
            tick()
        self.assertEqual(state['top'],920)
        self.assertEqual(browser.external_drop_slot,20)
        self.assertFalse(jobs)
        self.assertEqual(bindings['<<Drop>>'](event(199)),'copy')
        app.import_dropped_files.assert_called_once_with(['Bild mit Leerzeichen.png','Ton.mp3'],20)
        self.assertIsNone(browser.external_drop_slot)
        self.assertFalse(jobs)

    def test_native_drag_scrolls_up_and_stops_in_center_or_on_leave(self):
        app,browser,state,jobs,bindings,event,tick=self.make_native_drop()
        state['top']=600
        bindings['<<DropEnter>>'](event(1));tick()
        self.assertLess(state['top'],600)
        bindings['<<DropPosition>>'](event(100))
        self.assertFalse(jobs)
        bindings['<<DropPosition>>'](event(1))
        for _ in range(25):
            if not jobs:break
            tick()
        self.assertEqual(state['top'],0)
        self.assertEqual(browser.external_drop_slot,0)
        bindings['<<DropPosition>>'](event(199))
        self.assertTrue(jobs)
        bindings['<<DropLeave>>'](None)
        self.assertFalse(jobs)
        self.assertIsNone(browser.external_drop_slot)
        app.import_dropped_files.assert_not_called()

    def test_native_drag_overdue_event_and_cleanup_do_not_duplicate_timer(self):
        app,browser,state,jobs,bindings,event,tick=self.make_native_drop()
        bindings['<<DropEnter>>'](event(190))
        original=next(iter(jobs))
        state['now']+=.1
        bindings['<<DropPosition>>'](event(190))
        self.assertGreater(state['top'],0)
        self.assertEqual(len(jobs),1)
        self.assertNotIn(original,jobs)
        app.file_drop_busy=True
        tick()
        self.assertFalse(jobs)
        self.assertIsNone(browser.external_drop_slot)
        self.assertEqual(bindings['<<DropPosition>>'](event(190)),'refuse')
        app.file_drop_busy=False
        bindings['<<DropEnter>>'](event(190))
        self.assertTrue(jobs)
        browser.schedule.reset_mock()
        bindings['<Destroy>'](None)
        self.assertFalse(jobs)
        self.assertIsNone(browser.external_drop_slot)
        browser.schedule.assert_not_called()
        app.import_dropped_files.assert_not_called()
