"""Regression tests for the disposable native PowerPoint Show package."""
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.dom import minidom
from powerpoint_show import make_powerpoint_show, MAIN_TYPE, SHOW_TYPE, PROPS_TYPE

FIXTURE=Path(__file__).parent/'test_assets'/'animated-presentation.pptx'

class PowerPointShowTests(unittest.TestCase):
    def test_existing_show_settings_keep_timings_and_animation(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'Source.pptx';target=Path(d)/'Show.ppsx'
            # Preserve a specific namespace declaration used in an extension.
            props=b'''<p:presentationPr xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="p14"><p:showPr useTimings="1" showAnimation="1" showNarration="1"><p:present/><p:sldAll/><p:extLst/></p:showPr></p:presentationPr>'''
            with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as new:
                for name in original.namelist():new.writestr(name,props if name=='ppt/presProps.xml' else original.read(name))
            before=source.read_bytes()
            make_powerpoint_show(source,target)
            self.assertEqual(source.read_bytes(),before)
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(target) as show:
                self.assertIsNone(show.testzip())
                for name in original.namelist():
                    if name not in ('[Content_Types].xml','ppt/presProps.xml'):
                        self.assertEqual(original.read(name),show.read(name),name)
                doc=minidom.parseString(show.read('ppt/presProps.xml'))
                self.assertEqual(doc.documentElement.getAttribute('xmlns:p14'),'http://schemas.microsoft.com/office/powerpoint/2010/main')
                settings=doc.getElementsByTagName('p:showPr')[0]
                self.assertEqual(settings.getAttribute('useTimings'),'1')
                self.assertEqual(settings.getAttribute('showAnimation'),'1')
                self.assertEqual(settings.getAttribute('showNarration'),'1')
                self.assertEqual(len(doc.getElementsByTagName('p:present')),0)
                self.assertEqual(doc.getElementsByTagName('p:browse')[0].getAttribute('showScrollbar'),'0')
                self.assertEqual(len(doc.getElementsByTagName('p:sldAll')),1)
                self.assertIn(SHOW_TYPE.encode(),show.read('[Content_Types].xml'))

    def test_live_manual_mode_disables_only_automatic_slide_advance(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'Manual.ppsx'
            make_powerpoint_show(FIXTURE,target,use_timings=False)
            with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(target) as show:
                props=minidom.parseString(show.read('ppt/presProps.xml'))
                self.assertEqual(props.getElementsByTagName('p:showPr')[0].getAttribute('useTimings'),'0')
                for name in original.namelist():
                    if name.startswith(('ppt/slides/','ppt/media/')):
                        self.assertEqual(original.read(name),show.read(name))
            make_powerpoint_show(FIXTURE,target,use_timings=True)
            with zipfile.ZipFile(target) as show:
                self.assertIn(b'useTimings="1"',show.read('ppt/presProps.xml'))

    def test_missing_presentation_properties_are_added_with_valid_reference(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'Minimal.pptx';target=Path(d)/'Minimal.ppsx'
            with zipfile.ZipFile(source,'w') as z:
                z.writestr('[Content_Types].xml',f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/ppt/presentation.xml" ContentType="{MAIN_TYPE}"/></Types>')
                z.writestr('ppt/presentation.xml','<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>')
            make_powerpoint_show(source,target)
            with zipfile.ZipFile(target) as show:
                self.assertIn(PROPS_TYPE.encode(),show.read('[Content_Types].xml'))
                self.assertIn(b'Target="presProps.xml"',show.read('ppt/_rels/presentation.xml.rels'))
                self.assertIn(b'<p:browse showScrollbar="0"/>',show.read('ppt/presProps.xml'))

    def test_final_slide_hold_keeps_effects_and_timing_tree(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'Source.pptx';target=Path(d)/'Show.ppsx'
            with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as new:
                for name in original.namelist():
                    data=original.read(name)
                    if name=='ppt/slides/slide2.xml':
                        data=data.replace(b'<p:timing>',b'<p:transition advTm="4000" advClick="1"><p:fade/></p:transition><p:timing>',1)
                    new.writestr(name,data)
            before=source.read_bytes()
            self.assertEqual(make_powerpoint_show(source,target,use_timings=True,hold_last=True),(2,0,True))
            self.assertEqual(source.read_bytes(),before)
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(target) as show:
                self.assertIsNone(show.testzip())
                last=minidom.parseString(show.read('ppt/slides/slide2.xml'))
                transition=last.getElementsByTagName('p:transition')[0]
                self.assertEqual(transition.getAttribute('advClick'),'1')
                self.assertFalse(transition.hasAttribute('advTm'))
                self.assertEqual(len(transition.getElementsByTagName('p:fade')),1)
                orig=minidom.parseString(original.read('ppt/slides/slide2.xml'))
                self.assertEqual(last.getElementsByTagName('p:timing')[0].toxml(),orig.getElementsByTagName('p:timing')[0].toxml())
                for name in original.namelist():
                    if name not in ('[Content_Types].xml','ppt/presProps.xml','ppt/slides/slide2.xml'):
                        self.assertEqual(original.read(name),show.read(name),name)
                self.assertIn(b'loop="0"',show.read('ppt/presProps.xml'))
                self.assertIn(b'useTimings="1"',show.read('ppt/presProps.xml'))

    def test_static_final_slide_blocks_extra_advance(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'Static.pptx'; target=Path(d)/'Show.ppsx'
            with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as new:
                for name in original.namelist():
                    data=original.read(name)
                    if name=='ppt/slides/slide2.xml':
                        doc=minidom.parseString(data)
                        for node in list(doc.getElementsByTagName('p:timing')):
                            node.parentNode.removeChild(node)
                        data=doc.toxml(encoding='utf-8')
                    new.writestr(name,data)
            self.assertEqual(make_powerpoint_show(source,target,hold_last=True),(2,0,False))
            with zipfile.ZipFile(target) as show:
                self.assertIn(b'advClick="0"',show.read('ppt/slides/slide2.xml'))

    def test_final_visible_slide_when_last_is_hidden(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'Hidden.pptx';target=Path(d)/'Show.ppsx'
            with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as new:
                for name in original.namelist():
                    data=original.read(name)
                    if name=='ppt/slides/slide2.xml':data=data.replace(b'<p:sld ',b'<p:sld show="0" ',1)
                    new.writestr(name,data)
            self.assertEqual(make_powerpoint_show(source,target,hold_last=True),(1,0,True))
            with zipfile.ZipFile(source) as original,zipfile.ZipFile(target) as show:
                self.assertNotIn(b'advClick="0"',show.read('ppt/slides/slide1.xml'))
                self.assertEqual(original.read('ppt/slides/slide2.xml'),show.read('ppt/slides/slide2.xml'))

    def test_explicit_show_range_and_custom_order_hold_actual_last_slide(self):
        with tempfile.TemporaryDirectory() as d:
            for selection,custom,expected in (
                ('<p:sldRg st="1" end="1"/>','',(1,0,True)),
                ('<p:custShow id="17"/>',
                 '<p:custShowLst><p:custShow name="Reverse" id="17"><p:sldLst><p:sld r:id="rId8"/><p:sld r:id="rId7"/></p:sldLst></p:custShow></p:custShowLst>',(1,2,True))
            ):
                source=Path(d)/'Source.pptx';target=Path(d)/'Show.ppsx'
                with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as new:
                    for name in original.namelist():
                        data=original.read(name)
                        if name=='ppt/presProps.xml':
                            data=('<p:presentationPr xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
                                  '<p:showPr><p:present/>'+selection+'</p:showPr></p:presentationPr>').encode()
                        elif name=='ppt/presentation.xml' and custom:
                            data=data.replace(b'</p:presentation>',custom.encode()+b'</p:presentation>')
                        new.writestr(name,data)
                self.assertEqual(make_powerpoint_show(source,target,hold_last=True),expected)
                with zipfile.ZipFile(source) as original,zipfile.ZipFile(target) as show:
                    self.assertNotIn(b'advClick="0"',show.read('ppt/slides/slide1.xml'))
                    self.assertEqual(original.read('ppt/slides/slide2.xml'),show.read('ppt/slides/slide2.xml'))

    def test_macro_or_signed_deck_not_repackaged(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ('ppt/vbaProject.bin','_xmlsignatures/sig1.xml'):
                source=Path(d)/'Original.pptx';target=Path(d)/'Show.ppsx'
                with zipfile.ZipFile(FIXTURE) as original,zipfile.ZipFile(source,'w') as deck:
                    for part in original.namelist():deck.writestr(part,original.read(part))
                    deck.writestr(name,b'test')
                before=source.read_bytes()
                with self.assertRaises(ValueError):make_powerpoint_show(source,target)
                self.assertEqual(source.read_bytes(),before)
                self.assertFalse(target.exists())

if __name__=='__main__':unittest.main()
