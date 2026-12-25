"""Font bounds and overflow on shared song preview/live geometry."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from test_bible_font_sizes import FakeFont
from song_settings import song_payload,without_next_slide,song_font_warnings
from slide_layout import text_geometry
from output_profiles import load_outputs

class SongFontRangeTests(unittest.TestCase):
    def setUp(self):
        self.canvas=Mock()
        self.canvas._root.return_value=SimpleNamespace(tk=Mock())
        self.canvas._root.return_value.tk.call.return_value=1
        patcher=patch('slide_layout.tkfont.Font',FakeFont)
        patcher.start();self.addCleanup(patcher.stop)
        self.cfg={'song_settings':{'global':{'min_size':32,'size':48,'next':{'size':22}},'outputs':{'Stage':{'min_size':20,'size':28}}}}
        self.slides=[('Vers 1','Kurzer Beispieltext'),('Vers 2','\n'.join('Zeile '+str(n) for n in range(25)))]
        self.row={'kind':'song','title':'Test','song':{'metadata':{'Title':'Test'},'sections':[{'label':h,'text':b} for h,b in self.slides],'order':[h for h,b in self.slides]}}
    def payload(self,i,output='Beamer'):
        return song_payload(self.cfg,self.row,self.slides,i,*self.slides[i],'#000000','#ffffff',output,False,'Standard','Arial',56)
    def test_range_scope_group_and_overflow(self):
        short,long=self.payload(0),self.payload(1)
        self.assertEqual(short[5],48)
        self.assertEqual(short[-1]['song_min_size'],32)
        self.assertEqual(short[-1]['layout']['size'],22)
        self.assertEqual(self.payload(0,'Stage')[5],28)
        self.assertEqual(self.payload(0,'Stage')[-1]['song_min_size'],20)
        normal=text_geometry(self.canvas,short,960,540);exception=text_geometry(self.canvas,long,960,540)
        self.assertEqual(normal['px'],32)
        self.assertFalse(normal['minimum_missed'])
        self.assertTrue(exception['minimum_missed'])
        self.assertEqual(' '.join(exception['lines']).split(),self.slides[1][1].split())
        self.assertLessEqual(len(exception['lines'])*exception['lineheight'],exception['bottom']-exception['top'])
        self.assertEqual(without_next_slide(short)[-1]['song_min_size'],32)
    def test_fixed_size_and_legacy(self):
        self.cfg={'song_settings':{'global':{'size':18,'min_size':18,'uniform_size':False}}}
        self.assertEqual(text_geometry(self.canvas,self.payload(0),960,540)['px'],18)
        self.cfg={'song_settings':{'global':{'size':18}}}
        self.assertEqual(self.payload(0)[-1]['song_min_size'],18)
    def test_preflight_does_not_change_song(self):
        original=copy.deepcopy(self.row)
        issues=song_font_warnings(self.canvas,[self.row],self.cfg,load_outputs({}),'Arial',48,{})
        self.assertTrue(any('Vers 2' in message and 'Beamer' in message for _,message in issues))
        self.assertEqual(original,self.row)
