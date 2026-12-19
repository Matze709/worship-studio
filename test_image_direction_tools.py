import unittest
from image_direction_tools import plan_image_choices,effective_direction

class ImageDirectionTests(unittest.TestCase):
    def test_existing_plan_images(self):
        image={'kind':'image','title':'Weihnachten','path':'/media/christmas.jpg'}
        other={'kind':'image','title':'Stern','path':'/media/star.png'}
        rows=[{'kind':'heading','title':'Lieder'},image,
              {'kind':'combination','visual':other,'content':{'kind':'note','title':'Text'}},
              dict(image),{'kind':'image','title':'Fehlt','path':''}]
        self.assertEqual(plan_image_choices(rows),[('02 · Weihnachten','/media/christmas.jpg'),('03 · Stern','/media/star.png')])
        self.assertEqual(plan_image_choices([]),[])
    def test_inheritance_and_overrides(self):
        mapping={'0':'/media/christmas.jpg','2':'','4':':lyrics:','6':':black:','8':'/media/star.png'}
        self.assertEqual(effective_direction({},0),'')
        self.assertEqual(effective_direction(mapping,3),'/media/christmas.jpg')
        self.assertEqual(effective_direction(mapping,5),':lyrics:')
        self.assertEqual(effective_direction(mapping,7),':black:')
        self.assertEqual(effective_direction(mapping,9),'/media/star.png')

    def test_modes_legacy_and_new_outputs(self):
        from image_direction_tools import direction_content, direction_active_outputs, output_mode
        row={'kind':'song','image_direction':{'0':'/first.png','2':':lyrics:','4':':black:','5':'/second.png'}}
        self.assertEqual(direction_content(row,1,'Beamer'),('image','/first.png'))
        self.assertEqual(direction_content(row,1,'Stage'),('lyrics',''))
        self.assertEqual(output_mode(row,'output-123'),'lyrics')
        row['image_direction_outputs']={'Beamer':'both','Stage':'images','output-123':'none','output-456':'black'}
        self.assertEqual(direction_content(row,1,'Beamer'),('both','/first.png'))
        self.assertEqual(direction_content(row,2,'Beamer'),('lyrics',''))
        self.assertEqual(direction_content(row,4,'Stage'),('black',''))
        self.assertEqual(direction_content(row,5,'Stage'),('image','/second.png'))
        self.assertEqual(direction_content(row,5,'output-456'),('black',''))
        self.assertEqual(direction_content(row,5,'output-123'),('none',''))
        self.assertEqual(direction_active_outputs(row,['Beamer','Stage','output-123','output-456']),['Beamer','Stage','output-456'])

    def test_json_roundtrip_output_rename_and_undo(self):
        import json, copy
        from image_direction_tools import save_direction, direction_content, direction_enabled
        from output_profiles import output_hint, load_outputs, new_output
        row={'kind':'song','title':'Lied','image_direction':{'0':'/first.png','2':'/second.png'}}
        profiles=load_outputs({})
        extra=new_output('Foyer');profiles.append(extra)
        previous=copy.deepcopy(row)
        save_direction(row,True,row['image_direction'],{'Beamer':'black','Stage':'lyrics',extra['id']:'both'})
        persisted=json.loads(json.dumps(row))
        profiles[-1]['name']='Foyer neu'
        self.assertEqual(persisted['image_direction'],previous['image_direction'])
        self.assertEqual(direction_content(persisted,2,extra['id']),('both','/second.png'))
        self.assertTrue(direction_enabled(persisted))
        save_direction(persisted,False,{}, {})
        self.assertFalse(direction_enabled(persisted))
        self.assertEqual(direction_content(previous,0,'Beamer'),('image','/first.png'))
        # A routing-only song is enabled without assigning any image.
        save_direction(persisted,True,{}, {'Beamer':'none','Stage':'black',extra['id']:'none'})
        self.assertTrue(direction_enabled(persisted))
        self.assertEqual(direction_content(persisted,0,'Stage'),('black',''))
        self.assertEqual(output_hint(persisted,profiles),'Nur Stage + Zusatz')

    def test_explicit_no_image_stops_inheritance_and_preserves_output_modes(self):
        import json
        from image_direction_tools import NO_IMAGE, direction_content, save_direction
        row={'kind':'song','image_direction':{'0':'/first.png','1':'/removed.png','4':'/next.png'},
             'image_direction_outputs':{'Beamer':'images','Stage':'lyrics','Zusatz':'both','off':'none','dark':'black'}}
        mapping=dict(row['image_direction'], **{'1':NO_IMAGE})
        save_direction(row,True,mapping,row['image_direction_outputs'])
        row=json.loads(json.dumps(row))
        self.assertEqual(row['image_direction'],{'0':'/first.png','1':NO_IMAGE,'4':'/next.png'})
        self.assertEqual(direction_content(row,0,'Beamer'),('image','/first.png'))
        for index in (1,2,3):
            self.assertEqual(effective_direction(row['image_direction'],index),NO_IMAGE)
            for output,expected in [('Beamer','black'),('Stage','lyrics'),('Zusatz','lyrics'),('off','none'),('dark','black')]:
                self.assertEqual(direction_content(row,index,output),(expected,''))
        self.assertEqual(direction_content(row,4,'Beamer'),('image','/next.png'))
        self.assertEqual(direction_content(row,4,'Zusatz'),('both','/next.png'))
        from slide_browser import direction_tile_info
        self.assertEqual(direction_tile_info(row,1),('black',NO_IMAGE,False))
        self.assertEqual(direction_tile_info(row,2),('black',NO_IMAGE,True))
        self.assertEqual(direction_tile_info(row,2,'Zusatz'),('lyrics',NO_IMAGE,True))
        self.assertEqual(direction_tile_info(row,2,'Stage'),('lyrics','',False))

    def test_independent_song_background_and_image_direction_precedence(self):
        import json
        from image_direction_tools import direction_content,direction_enabled,NO_IMAGE
        from slide_browser import direction_tile_info
        row={'kind':'song','song_background':'/background.jpg'}
        for n in ('Beamer','Stage','Foyer'):
            self.assertEqual(direction_content(row,9,n),('background','/background.jpg'))
        self.assertFalse(direction_enabled(row))
        self.assertEqual(direction_tile_info(row,0),('background','/background.jpg',False))
        row['image_direction']={'1':'/verse.png','2':NO_IMAGE,'3':':black:','4':':lyrics:'}
        row['image_direction_outputs']={'Beamer':'both','Stage':'lyrics','Foyer':'none'}
        self.assertEqual(direction_content(row,0,'Beamer'),('background','/background.jpg'))
        self.assertEqual(direction_content(row,1,'Beamer'),('both','/verse.png'))
        self.assertEqual(direction_content(row,2,'Beamer'),('lyrics',''))
        self.assertEqual(direction_content(row,3,'Beamer'),('black',''))
        self.assertEqual(direction_content(row,4,'Beamer'),('lyrics',''))
        self.assertEqual(direction_content(row,4,'Stage'),('background','/background.jpg'))
        self.assertEqual(direction_content(row,1,'Foyer'),('none',''))
        self.assertEqual(direction_content(json.loads(json.dumps(row)),0,'Stage'),('background','/background.jpg'))
