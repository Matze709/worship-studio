"""Bible-only font limits with deterministic font metrics (headless)."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from app import App
from slide_layout import bible_font_sizes,validate_bible_font_sizes,text_geometry,paginate_bible_slides
from combination_tools import regions
from song_settings import without_next_slide


class FakeFont:
    def __init__(self,root=None,family=None,size=-12,weight='normal'):
        self.px=abs(size)
    def configure(self,size):self.px=abs(size)
    def measure(self,text):return len(text)*max(1,self.px//2)
    def metrics(self,name):return round(self.px*1.2)


class BibleFontSizeTests(unittest.TestCase):
    def setUp(self):
        canvas=Mock()
        canvas._root.return_value=SimpleNamespace(tk=Mock())
        canvas._root.return_value.tk.call.return_value=1
        self.canvas=canvas
        font=patch('slide_layout.tkfont.Font',FakeFont)
        font.start();self.addCleanup(font.stop)

    def geometry(self,body,limits,width=960,height=540):
        return text_geometry(self.canvas,('Johannes 3,16 · TEST',body,'#000000','#ffffff','Arial',limits['max'],
                           'bible_reference',{'bible_font_sizes':limits}),width,height)

    def test_validate_and_defaults(self):
        self.assertEqual(bible_font_sizes(None,72),{'min':24,'max':40})
        self.assertEqual(bible_font_sizes(None,18),{'min':18,'max':18})
        self.assertEqual(validate_bible_font_sizes('28','48'),{'min':28,'max':48})
        for minimum,maximum in [(50,24),('bad',40),(0,48),(12,121),(True,40)]:
            with self.assertRaises(ValueError):validate_bible_font_sizes(minimum,maximum)

    def test_short_verse_is_capped_and_equal_sizes_stay_fixed(self):
        self.assertEqual(self.geometry('Kurzer Text.',{'min':24,'max':40})['px'],40)
        self.assertEqual(self.geometry('Kurzer Text.',{'min':32,'max':32})['px'],32)
        self.assertLess(self.geometry('Text '*100,{'min':24,'max':60})['px'],60)
        self.assertGreaterEqual(self.geometry('Text '*100,{'min':24,'max':60})['px'],24)

    def test_long_verse_is_paginated_without_losing_words(self):
        limits={'min':36,'max':48}
        body=' '.join('Wort'+str(n) for n in range(500))
        head='Johannes 3,16 · TEST'
        for width,height in [(960,540),regions('split',50,False,0,0,960,540)[1][2:],
                             regions('overlay',30,False,0,0,960,540)[1][2:]]:
            with self.subTest(width=width,height=height):
                slides=paginate_bible_slides(self.canvas,[(head,body)],'Arial',limits,width,height)
                self.assertGreater(len(slides),1)
                self.assertEqual(' '.join(t for _,t in slides).split(),body.split())
                self.assertTrue(all(h==head for h,_ in slides))
                factor=min(width/960,height/540)
                for _,text in slides:
                    g=self.geometry(text,limits,width,height)
                    self.assertGreaterEqual(g['px'],max(7,round(36*factor)))
                    self.assertLessEqual(g['px'],max(7,round(48*factor)))
                    self.assertLessEqual(len(g['lines'])*g['lineheight'],g['bottom']-g['top'])
        self.assertEqual(paginate_bible_slides(self.canvas,[(head,'Kurz')],'Arial',limits),[(head,'Kurz')])

    def test_bible_limits_are_frozen_in_payload_and_preserved_in_combination(self):
        a=Mock();a.cfg={'bible_font_sizes':{'min':24,'max':40}}
        a.headers={};a.output_profiles=[];a.override.get.return_value='Aus'
        a.slide_size.return_value=80;a.font.get.return_value='Arial'
        p=App.slide_payload(a,{'kind':'bible_reference'},'Bibel','Text','#000000','#ffffff','Beamer',0)
        self.assertEqual(p[5],40)
        self.assertEqual(without_next_slide(p),p)
        a.cfg['bible_font_sizes']['max']=36
        self.assertEqual(p[-1]['bible_font_sizes']['max'],40)
        note=App.slide_payload(a,{'kind':'note'},'','Text','#000000','#ffffff','Beamer',0)
        self.assertEqual(note[5],80);self.assertEqual(note[-1],'')

    def test_save_persists_without_repainting_live_and_rejects_invalid(self):
        a=Mock();a.cfg={};a.idx.return_value=0;a.rows=[{'kind':'bible_reference'}]
        App.save_bible_font_sizes(a,24,40)
        self.assertEqual(a.cfg['bible_font_sizes'],{'min':24,'max':40})
        a.prefs.assert_called_once();a.select.assert_called_once();a.go.assert_not_called()
        with self.assertRaises(ValueError):App.save_bible_font_sizes(a,80,40)
        a.prefs.side_effect=OSError('Test')
        with self.assertRaises(OSError):App.save_bible_font_sizes(a,30,40)
        self.assertEqual(a.cfg['bible_font_sizes'],{'min':24,'max':40})
