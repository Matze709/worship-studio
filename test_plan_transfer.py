import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from plan_transfer import load_plan, save_package

COL="""item
 Caption = 'Lied'
 FileName = 'C:\\Alt\\Songs\\Grüße.sng'
end
item
 Caption = 'Bild'
 FileName = 'C:\\Alt\\Bilder\\Foto.png'
end>"""
SNG='#Title=Grüße\n---\nVers 1\nEin Lied'

class TransferTests(unittest.TestCase):
    def test_songbeamer_wrapped_filename_col_and_zip(self):
        col=r"""object AblaufPlanItems: TAblaufPlanItems
 items = <
 item
  Caption = 'Vers 1'
  Color = clGreen
  Props = []
  FileName = '..\..\..\Desktop\Weihnachtsmusical 2026\Bilder\Vers 1.jpg'
 end
 item
  Caption = '03 - T'#252'r zu T'#252'r'
  Color = clBlue
  Props = []
  FileName =
    '..\..\..\Desktop\Weihnachtsmusical 2026\Weihnachtsmusical_2026_S' +
    'ongBeamer_sichtbar\03 - T'#252'r zu T'#252'r.s' +
    'ng'
 end>
end"""
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.mkdir();home=root/'home'
            files={'Ablauf.col':col.encode('ascii'),
                   'Bilder/Vers 1.jpg':b'image bytes',
                   'Weihnachtsmusical_2026_SongBeamer_sichtbar/03 - Tür zu Tür.sng':SNG.encode('utf-8')}
            z=root/'plan.zip'
            with zipfile.ZipFile(z,'w') as archive:
                for name,data in files.items():
                    archive.writestr('Musical/'+name,data)
                    target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
            for path in (source/'Ablauf.col',z):
                rows=load_plan(path,home)
                self.assertEqual([row['kind'] for row in rows],['image','song'])
                self.assertEqual(rows[1]['title'],'03 - Tür zu Tür')
                self.assertEqual(rows[1]['song']['sections'][0]['text'],'Ein Lied')
                self.assertNotIn('warning',rows[1])
                self.assertEqual(Path(rows[0]['path']).read_bytes(),b'image bytes')

    def test_mac_zip_metadata_and_windows_col_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);z=root/'ablauf.zip';home=root/'home'
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('Sonntag/Schedule.col',COL)
                f.writestr('__MACOSX/Sonntag/._Schedule.col',b'AppleDouble')
                f.writestr('Sonntag/Songs/Gru\u0308ße.sng',SNG)
                f.writestr('__MACOSX/Sonntag/Songs/._Grüße.sng',b'AppleDouble')
                f.writestr('Sonntag/Bilder/Foto.png',b'image bytes')
            rows=load_plan(z,home)
            self.assertEqual(rows[0]['song']['sections'][0]['text'],'Ein Lied')
            self.assertEqual(rows[1]['kind'],'image')
            z.unlink()
            self.assertEqual(Path(rows[1]['path']).read_bytes(),b'image bytes')

    def test_extracted_col_import_keeps_assets_after_folder_removed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.mkdir()
            (source/'Ablauf.col').write_text(COL,encoding='utf-8')
            (source/'Grüße.sng').write_text(SNG,encoding='utf-8')
            (source/'Foto.png').write_bytes(b'image')
            rows=load_plan(source/'Ablauf.col',root/'home')
            self.assertEqual(rows[0]['song']['metadata']['Title'],'Grüße')
            (source/'Foto.png').unlink()
            self.assertEqual(Path(rows[1]['path']).read_bytes(),b'image')

    def test_json_zip_relocates_media_and_embedded_song(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);z=root/'plan.zip'
            rows=[{'kind':'song','title':'Lied','song':{'metadata':{'Title':'Lied'},'sections':[{'label':'V1','text':'Text'}],'order':['V1']},
                   'song_background':'/Users/test/media/Hintergrund.png','image_direction':{'0':':black:','1':'C:\\old\\media\\Hintergrund.png'}},
                  {'kind':'image','title':'Bild','path':'/Users/test/media/Hintergrund.png'},
                  {'kind':'presentation','title':'PP','pages':['/Users/test/slides/1.png','/Users/test/slides/2.png']}]
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('Ordner/Plan.json',json.dumps(rows))
                f.writestr('Ordner/media/Hintergrund.png',b'bg')
                f.writestr('Ordner/slides/1.png',b'1')
                f.writestr('Ordner/slides/2.png',b'2')
                f.writestr('Ordner/media/Hintergrund.png.json','{"title":"Bild"}')
            loaded=load_plan(z,root/'home')
            self.assertEqual(loaded[0]['song'],rows[0]['song'])
            self.assertEqual(loaded[0]['song_background'],loaded[1]['path'])
            self.assertEqual(loaded[0]['image_direction']['1'],loaded[1]['path'])
            self.assertEqual(loaded[0]['image_direction']['0'],':black:')
            self.assertEqual([Path(p).read_bytes() for p in loaded[2]['pages']],[b'1',b'2'])

    def test_package_roundtrip_and_nested_combination(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source.png';source.write_bytes(b'picture')
            rows=[{'kind':'combination','title':'Kombi','visual':{'kind':'image','path':str(source)},'content':{'kind':'song','title':'Lied','song':{'sections':[{'label':'V','text':'Text'}]},'song_background':str(source)}}]
            z=root/'plan.zip';save_package(z,rows)
            with zipfile.ZipFile(z) as f:
                self.assertEqual(len(f.namelist()),2)
                self.assertNotIn(str(source),f.read('Ablauf.json').decode())
            source.unlink()
            loaded=load_plan(z,root/'home')
            self.assertEqual(loaded[0]['visual']['path'],loaded[0]['content']['song_background'])
            self.assertEqual(Path(loaded[0]['visual']['path']).read_bytes(),b'picture')

    def test_ambiguous_names_not_guessed_and_zip_cannot_access_local_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);local=root/'local.png';local.write_bytes(b'outside')
            z=root/'plan.zip'
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('Plan.json',json.dumps([{'kind':'image','path':str(local),'title':'Local'},{'kind':'image','path':'Foto.png','title':'Ambiguous'}]))
                f.writestr('A/Foto.png',b'A');f.writestr('B/Foto.png',b'B')
            rows=load_plan(z,root/'home')
            for row in rows:
                self.assertIn('Datei fehlt',row['warning'])
                self.assertFalse(Path(row['path']).exists())

    def test_invalid_archive_and_multiple_plans(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);z=root/'plan.zip'
            for names,pattern in ((['../danger.png'],'Unsicherer'),(['A.col','B.col'],'mehrere Ablaufpläne'),(['Metadata.json'],'keinen gültigen')):
                with zipfile.ZipFile(z,'w') as f:
                    for n in names:f.writestr(n,'{}')
                with self.assertRaisesRegex(ValueError,pattern):load_plan(z,root/'home')
