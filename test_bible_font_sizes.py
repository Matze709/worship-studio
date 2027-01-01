"""Bible-only font limits with deterministic font metrics (headless)."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from app import App
from slide_layout import bible_font_sizes,validate_bible_font_sizes,text_geometry,paginate_bible_slides,bible_passage_heading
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

    def test_adjacent_verses_pack_into_readable_pages_from_database(self):
        import sqlite3
        from app import bible
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        source=[' '.join([f'Testwort{n}']*length) for n,length in enumerate((16,12,10,8,7,18,6,9,10),25)]
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',
                       [('TEST',42,21,n,body) for n,body in enumerate(source,25)])
        verses=bible(db,'Lukas 21,25-33 (TEST)','TEST')
        self.assertEqual(len(verses),9)  # Reference/editor still uses individual verses.
        limits={'min':24,'max':40}
        pages=paginate_bible_slides(self.canvas,verses,'Arial',limits)
        self.assertLess(len(pages),len(verses))
        self.assertGreater(len(pages),1)
        self.assertEqual([body for _,page in pages for body in page.split('\n\n')], [body for _,body in verses])
        offset=0
        for head,body in pages:
            count=len(body.split('\n\n'))
            self.assertEqual(head,'Lukas 21,25–33 · TEST')
            g=text_geometry(self.canvas,(head,body,'#000000','#ffffff','Arial',40,'bible_reference',{'bible_font_sizes':limits}),960,540)
            self.assertGreaterEqual(g['px'],24);self.assertLessEqual(g['px'],40)
            self.assertLessEqual(len(g['lines'])*g['lineheight'],g['bottom']-g['top'])
            self.assertLess(g['bottom'],540*.92)
            self.assertGreaterEqual(g['lineheight'],round(g['px']*1.2))
            offset+=count
        self.assertEqual(offset,9)
        # Raising the floor allows fewer verses per slide, never more.
        large=paginate_bible_slides(self.canvas,verses,'Arial',{'min':40,'max':40})
        self.assertGreater(len(large),len(pages))

    def test_grouping_keeps_chapter_translation_and_reference_boundaries(self):
        verses=[('Lukas 21,25 · TEST','25 Kurz'),('Lukas 21,26 · TEST','26 Kurz'),
                ('Lukas 21,28 · TEST','28 Kurz'),('Lukas 21,28 · TEST','28 Wiederholt'),
                ('Lukas 22,1 · TEST','1 Kurz'),('Lukas 22,2 · NEU','2 Kurz'),
                ('Lukas 22,3 · NEU','3 Kurz'),('Johannes 22,4 · NEU','4 Kurz'),
                ('Unbekannte Überschrift','Anderer Text')]
        pages=paginate_bible_slides(self.canvas,verses,'Arial',{'min':24,'max':40})
        full='Lukas 21,25–26 · TEST; Lukas 21,28 · TEST; Lukas 21,28 · TEST; Lukas 22,1 · TEST; Lukas 22,2–3 · NEU; Johannes 22,4 · NEU'
        self.assertEqual(bible_passage_heading(verses),full)
        self.assertEqual([h for h,_ in pages],[full]*6+['Unbekannte Überschrift'])
        self.assertEqual([body for _,body in pages],['25 Kurz\n\n26 Kurz','28 Kurz','28 Wiederholt','1 Kurz','2 Kurz\n\n3 Kurz','4 Kurz','Anderer Text'])
        self.assertEqual([t for _,p in pages for t in p.split('\n\n')],[t for _,t in verses])

    def test_full_heading_does_not_invent_missing_verses(self):
        selected=[('Lukas 21,25 · TEST','25 Kurz'),('Lukas 21,27 · TEST','27 Kurz'),
                  ('Lukas 22,1 · TEST','1 Kurz')]
        expected='Lukas 21,25; Lukas 21,27; Lukas 22,1 · TEST'
        self.assertEqual(bible_passage_heading(selected),expected)
        pages=paginate_bible_slides(self.canvas,selected,'Arial',{'min':24,'max':40})
        self.assertEqual(pages,[(expected,body) for _,body in selected])
        self.assertEqual(bible_passage_heading(selected[:1]),'Lukas 21,25 · TEST')
        self.assertEqual(bible_passage_heading([]),'')

    def test_long_verse_isolated_and_combination_uses_actual_region(self):
        verses=[('Lukas 21,25 · TEST','25 Kurz'),('Lukas 21,26 · TEST','26 '+' '.join(['Wort']*500)),
                ('Lukas 21,27 · TEST','27 Kurz'),('Lukas 21,28 · TEST','28 Kurz')]
        limits={'min':36,'max':48}
        for width,height in [(960,540),regions('split',50,False,0,0,960,540)[1][2:],
                             regions('overlay',30,False,0,0,960,540)[1][2:]]:
            pages=paginate_bible_slides(self.canvas,verses,'Arial',limits,width,height)
            self.assertEqual(pages[0],('Lukas 21,25–28 · TEST',verses[0][1]))
            self.assertEqual(pages[-1],('Lukas 21,25–28 · TEST','27 Kurz\n\n28 Kurz'))
            self.assertTrue(all(h=='Lukas 21,25–28 · TEST' for h,_ in pages))
            self.assertGreater(len(pages),3)
            self.assertEqual(' '.join(t for _,t in pages).split(),' '.join(t for _,t in verses).split())
            for head,body in pages:
                g=text_geometry(self.canvas,(head,body,'#000000','#ffffff','Arial',48,'bible_reference',{'bible_font_sizes':limits}),width,height)
                self.assertLessEqual(len(g['lines'])*g['lineheight'],g['bottom']-g['top'])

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

    def test_alignment_is_rendered_and_frozen_for_live_and_combination(self):
        from slide_layout import draw_text_region
        a=Mock();a.cfg={'bible_style':{'align':'right','fg':'#ABCDEF','bg':'#123456'}}
        a.headers={};a.output_profiles=[];a.override.get.return_value='Aus'
        a.slide_size.return_value=48;a.font.get.return_value='Arial'
        for value,anchor in [('left','w'),('center','center'),('right','e'),('invalid','w')]:
            a.cfg['bible_style']['align']=value
            p=App.slide_payload(a,{'kind':'bible_reference'},'Bibel','Beispieltext','#000000','#FFFFFF','Beamer',0)
            a.cfg['bible_style']['align']='left'
            self.assertEqual(p[2:4],('#123456','#ABCDEF'))
            self.assertEqual(without_next_slide(p),p)
            self.canvas.reset_mock()
            draw_text_region(self.canvas,p,0,0,960,540,1)
            result=next(call for call in self.canvas.create_text.call_args_list if call.kwargs.get('text')=='Beispieltext')
            self.assertEqual(result.kwargs['anchor'],anchor)
            self.assertEqual(result.kwargs['fill'],'#ABCDEF')

    def test_bible_dialog_color_swatches_and_alignment_preview(self):
        from contextlib import ExitStack
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kw):self.value=value;self.traces=[]
            def get(self):return self.value
            def set(self,value):
                self.value=value
                for trace in self.traces:trace()
            def trace_add(self,mode,fn):self.traces.append(fn)
        def widget(*args,**kw):
            obj=Mock();obj.options=kw;widgets.append(obj)
            obj.configure.side_effect=lambda **changes:obj.options.update(changes)
            return obj
        a=Mock(cfg={});a.size.get.return_value=48;a.font.get.return_value='Arial'
        a.theme.get.return_value='Studio';a.bg.get.return_value='#000000';a.fg.get.return_value='#FFFFFF'
        a.guarded.side_effect=lambda fn:fn()
        surface=Mock()
        with ExitStack() as stack:
            stack.enter_context(patch.multiple('app.ttk',Frame=widget,Label=widget,Button=widget,Combobox=widget))
            stack.enter_context(patch.multiple('app.tk',StringVar=Var,Label=widget))
            stack.enter_context(patch('tkinter.font.families',return_value=('Arial','Helvetica')))
            stack.enter_context(patch('app.SlideSurface',return_value=surface))
            tabs=stack.enter_context(patch('workspace_style.OutputTabs',return_value=Mock()))
            picker=stack.enter_context(patch('tkinter.colorchooser.askcolor',return_value=((51,68,85),'#334455')))
            App.bible_font_settings(a)
            swatches=[obj for obj in widgets if obj.options.get('width')==9]
            self.assertEqual([x.options['text'] for x in swatches],['#F7FBFA','#122A35'])
            self.assertEqual(surface.text_slide.call_args.args[2:4],('#122A35','#F7FBFA'))
            choose=next(x for x in widgets if x.options.get('text')=='Farbe wählen')
            choose.options['command']();picker.assert_called_once()
            self.assertEqual(swatches[0].options['text'],'#334455')
            self.assertEqual(surface.text_slide.call_args.args[3],'#334455')
            self.assertEqual(tabs.call_args.kwargs['icons'],{'Linksbündig':'align_left','Zentriert':'align_center','Rechtsbündig':'align_right'})
            self.assertFalse(any(x.options.get('values')==('Linksbündig','Zentriert','Rechtsbündig') for x in widgets))
            tabs.call_args.args[1].set('Zentriert')
            self.assertEqual(surface.text_slide.call_args.args[-1]['bible_align'],'center')
            next(x for x in widgets if x.options.get('text')=='Design').options['command']()
            self.assertEqual(swatches[0].options['text'],'#F7FBFA')
            next(x for x in widgets if x.options.get('text')=='Speichern').options['command']()
            a.save_bible_font_sizes.assert_called_once_with('24','40',{'font':'','fg':'','bg':'','align':'center'})

    def test_save_persists_without_repainting_live_and_rejects_invalid(self):
        a=Mock();a.cfg={};a.idx.return_value=0;a.rows=[{'kind':'bible_reference'}]
        App.save_bible_font_sizes(a,24,40,{'align':'center','fg':'#334455'})
        self.assertEqual(a.cfg['bible_font_sizes'],{'min':24,'max':40})
        a.prefs.assert_called_once();a.select.assert_called_once();a.go.assert_not_called()
        with self.assertRaises(ValueError):App.save_bible_font_sizes(a,80,40)
        a.prefs.side_effect=OSError('Test')
        with self.assertRaises(OSError):App.save_bible_font_sizes(a,30,40,{'align':'right'})
        self.assertEqual(a.cfg['bible_font_sizes'],{'min':24,'max':40})
        self.assertEqual(a.cfg['bible_style'],{'align':'center','fg':'#334455'})


class BibleRealFontTests(unittest.TestCase):
    def test_grouped_pages_render_without_overflow_at_real_font_metrics(self):
        import tkinter as tk
        from slide_layout import draw_text_region
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.withdraw();canvas=tk.Canvas(root,width=960,height=540)
            verses=[(f'Lukas 21,{n} · TEST',f'{n}  '+' '.join(['Beispieltext']*length))
                    for n,length in enumerate((12,8,7,10,6,9,15,7,10),25)]
            limits={'min':24,'max':40}
            pages=paginate_bible_slides(root,verses,'Arial',limits)
            self.assertLess(len(pages),len(verses))
            self.assertTrue(all(h=='Lukas 21,25–33 · TEST' for h,_ in pages))
            self.assertEqual([body for _,page in pages for body in page.split('\n\n')], [body for _,body in verses])
            for head,body in pages:
                canvas.delete('all')
                payload=(head,body,'#000000','#ffffff','Arial',40,'bible_reference',{'bible_font_sizes':limits})
                fonts=draw_text_region(canvas,payload,0,0,960,540,1)
                self.assertTrue(fonts)
                for item in canvas.find_all():
                    if canvas.type(item)=='text':
                        self.assertNotEqual(canvas.itemcget(item,'text'),'Text zu lang – bitte aufteilen.')
                        x1,y1,x2,y2=canvas.bbox(item)
                        self.assertGreaterEqual(x1,0);self.assertGreaterEqual(y1,0)
                        self.assertLessEqual(x2,960);self.assertLessEqual(y2,540)
        finally:root.destroy()
