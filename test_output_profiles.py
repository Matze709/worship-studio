import json
import unittest
from output_profiles import load_outputs, validate_outputs, new_output, selected_outputs, output_hint, save_selection

class OutputProfilesTests(unittest.TestCase):
    def test_legacy_and_rename(self):
        profiles=load_outputs({})
        self.assertEqual(selected_outputs({},profiles),['Beamer','Stage','Zusatz'])
        row={'kind':'bible_reference','outputs':['Beamer']}
        self.assertEqual(output_hint(row,profiles),'Nur Beamer')
        profiles[0]['name']='Hauptbeamer'
        profiles[2]['name']='Bildschirm'
        self.assertEqual(output_hint(row,profiles),'Nur Hauptbeamer')
        self.assertEqual(selected_outputs(row,profiles),['Beamer'])
        self.assertEqual(load_outputs(json.loads(json.dumps({'output_profiles':profiles}))),profiles)
    def test_default_and_explicit(self):
        profiles=load_outputs({})
        profiles[1]['default']=False
        extra=new_output('Foyer-TV')
        profiles.append(extra)
        self.assertEqual(selected_outputs({},profiles),['Beamer','Zusatz',extra['id']])
        row={'kind':'note'}
        save_selection(row,['Beamer',extra['id']],profiles)
        self.assertEqual(output_hint(row,profiles),'Nur Beamer + Foyer-TV')
        profiles.remove(extra)
        self.assertEqual(selected_outputs(row,profiles),['Beamer'])
        self.assertEqual(output_hint({'outputs':[extra['id']]},profiles),'Keine Ausgabe')
        self.assertEqual(output_hint({'outputs':[]},profiles),'Keine Ausgabe')
        self.assertEqual(output_hint({'kind':'heading','project':False,'outputs':[]},profiles),'')
        self.assertEqual(output_hint({'outputs':[p['id'] for p in profiles]},profiles),'')
    def test_validation(self):
        with self.assertRaises(ValueError):validate_outputs([])
        with self.assertRaises(ValueError):validate_outputs([new_output('Beamer'),new_output(' beamer ')])
        with self.assertRaises(ValueError):validate_outputs([new_output('')])
        self.assertEqual(validate_outputs([new_output(' Foyer   TV ')])[0]['name'],'Foyer TV')

class OutputBackgroundTests(unittest.TestCase):
    def test_persistence_and_independent_profiles(self):
        from output_profiles import background_mode
        profiles=load_outputs({})
        profiles[0]['background_mode']='text'
        profiles[1]['background_mode']='fill'
        profiles[2]['background_mode']='invalid'
        loaded=load_outputs(json.loads(json.dumps({'output_profiles':profiles})))
        self.assertEqual([background_mode(loaded,n) for n in ('Beamer','Stage','Zusatz')],['text','fill','standard'])
        loaded[0]['name']='Kirche'
        self.assertEqual(background_mode(validate_outputs(loaded),'Beamer'),'text')

    def test_text_only_preserves_layout_and_original_payload(self):
        from output_profiles import apply_output_background,output_background_fill
        footer={'body':'Weiter','layout':{'color':'#FF0000','background':True},
                'song_text_color':'#F0F0F0','song_style':{'align':'left'}}
        original=('Vers 1','Test','#123456','#ABCDEF','Arial',45,'song',footer)
        result=apply_output_background(original,'text')
        self.assertEqual(result[:7],('Vers 1','Test','#000000','#FFFFFF','Arial',45,'song'))
        self.assertEqual(result[-1]['layout'],{'color':'#FFFFFF','background':False})
        self.assertEqual(result[-1]['song_style'],{'align':'left'})
        self.assertEqual(result[-1]['song_text_color'],'#FFFFFF')
        self.assertTrue(footer['layout']['background'])
        self.assertEqual(output_background_fill(result,'text'),'#000000')
        self.assertIsNone(output_background_fill(result,'image'))
        self.assertIs(apply_output_background(original,'standard'),original)

    def test_full_background_preserves_color_and_media(self):
        from output_profiles import apply_output_background,output_background_fill
        payload=('','Test','#123456','#ABCDEF','Arial',48,'bible_reference','')
        result=apply_output_background(payload,'fill')
        self.assertEqual(result[:7],payload[:7])
        self.assertEqual(output_background_fill(result,'text'),'#123456')
        for kind in ('media','image','presentation','native_presentation','template','camera','countdown'):
            value=(*payload[:6],kind,'')
            for mode in ('fill','text'):
                self.assertIs(apply_output_background(value,mode),value)
        self.assertIsNone(output_background_fill(result,'combination'))

    def test_draw_fills_real_output_or_preview_screen_not_outer_workspace(self):
        from unittest.mock import Mock
        from studio_ui import SlideSurface
        from slide_layout import output_preview_rects
        from output_profiles import apply_output_background
        # Simulate both a real 4:3 projector and its preview in a wide workspace.
        for preview,outer,output in ((False,(800,600),None),(True,(1000,600),(800,600))):
            surface=Mock()
            surface.preview_mode=preview
            surface.winfo_width.return_value=outer[0]
            surface.winfo_height.return_value=outer[1]
            surface.viewport_rects.return_value=output_preview_rects(*outer,output)
            surface.mode='text'
            payload=('','Test','#123456','#FFFFFF','Arial',48,'song','')
            surface.payload=apply_output_background(payload,'fill')
            surface.rich_runs=None
            SlideSurface.draw_content(surface)
            screen,content=surface.viewport_rects.return_value
            sx,sy,sw,sh=screen
            surface.create_rectangle.assert_any_call(sx,sy,sx+sw,sy+sh,fill='#123456',outline='',tags=('output-background',))
            surface.draw_text_region.assert_called_once_with(surface.payload,*content)

    def test_decorative_background_covers_screen_without_changing_text_rect(self):
        from unittest.mock import Mock,patch
        from PIL import Image
        from studio_ui import SlideSurface
        from slide_layout import output_preview_rects
        from output_profiles import apply_output_background
        surface=Mock()
        surface.preview_mode=False
        surface.winfo_width.return_value=800;surface.winfo_height.return_value=600
        surface.viewport_rects.return_value=output_preview_rects(800,600)
        surface.mode='directed';surface.directed_cover=True
        surface.original=Image.new('RGB',(960,540),'#123456')
        surface.payload=apply_output_background(('','Test','#000000','#FFFFFF','Arial',48,'song',''),'fill')
        with patch('PIL.ImageTk.PhotoImage',side_effect=lambda image,**kwargs:image):
            SlideSurface.draw_content(surface)
        self.assertEqual(surface.photo.size,(800,600))
        surface.draw_text_region.assert_called_once_with(surface.payload,*surface.viewport_rects.return_value[1],draw_background=False)
