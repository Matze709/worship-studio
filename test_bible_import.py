import sqlite3
import tempfile
import unittest
from pathlib import Path
from bible_import import read_bible_xml, export_translation, save_translation, installed_versions, default_version, rename_translation, delete_translation, resolve_version, normalize_plan_versions

class BibleImportTests(unittest.TestCase):
    def test_module_dialog_primary_action_is_left_of_close(self):
        from unittest.mock import Mock,patch
        from app import App
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.execute('CREATE TABLE verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse))')
        for name in ('Alt','Neu'):
            save_translation(db,name,{'title':name,'copyright':'','source':''},[(1,1,1,'Test')])
        a=Mock(db=db);a.version.get.return_value='Alt';a.guarded.side_effect=lambda fn:fn()
        packed=[];variables=[];buttons={}
        def var(*args,value='',**kwargs):
            obj=Mock();obj.get.return_value=value;obj.set.side_effect=lambda v:setattr(obj.get,'return_value',v);variables.append(obj);return obj
        def button(parent,**options):
            obj=Mock();buttons[options['text']]=options;obj.pack.side_effect=lambda **kw:packed.append((options['text'],kw));return obj
        with patch('app.tk.StringVar',side_effect=var),patch.multiple('app.ttk',Frame=Mock(),Label=Mock(),Combobox=Mock(),Separator=Mock(),Button=button):
            App.modules(a)
        # Tk packs side=right in reverse visual order, so Close must be packed first.
        self.assertEqual([label for label,kw in packed if kw.get('side')=='right'],['Schließen','Übernehmen'])
        self.assertEqual(buttons['Übernehmen']['style'],'Accent.TButton')
        variables[0].set('Neu');buttons['Schließen']['command']();a.prefs.assert_not_called();a.version.set.assert_not_called()
        buttons['Übernehmen']['command']();a.version.set.assert_called_once_with('Neu');a.prefs.assert_called_once()

    def test_import_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);xml=root/'test.xml'
            xml.write_text('<bible translation="German SCH2000 Schlachter 2000 (Example)" status="Test copyright"><testament><book number="43"><chapter number="3"><verse number="16">Test A</verse><verse number="17">Test B</verse></chapter></book></testament></bible>',encoding='utf-8')
            metadata,rows=read_bible_xml(xml)
            self.assertEqual(metadata['name'],'Schlachter 2000')
            self.assertEqual(rows,[(43,3,16,'Test A'),(43,3,17,'Test B')])
            db=sqlite3.connect(root/'library.sqlite')
            db.execute('CREATE TABLE verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse))')
            self.assertEqual(save_translation(db,metadata['name'],metadata,rows),2)
            self.assertEqual(save_translation(db,'Other',metadata,rows),2)
            with self.assertRaises(sqlite3.IntegrityError):
                save_translation(db,'Schlachter 2000',metadata,rows+rows)
            db.close();xml.unlink()
            db=sqlite3.connect(root/'library.sqlite')
            self.assertEqual(installed_versions(db),['Other','Schlachter 2000'])
            self.assertEqual(default_version(db,'Schlachter 2000'),'Schlachter 2000')
            self.assertEqual(default_version(db,'missing'),'Other')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM verses WHERE version=?',('Schlachter 2000',)).fetchone()[0],2)
            self.assertEqual(db.execute('SELECT copyright FROM bible_modules WHERE version=?',('Schlachter 2000',)).fetchone()[0],'Test copyright')
            db.close()
    def test_zefania(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'z.xml';p.write_text('<XMLBIBLE biblename="Example"><BIBLEBOOK bnumber="1"><CHAPTER cnumber="1"><VERS vnumber="1">Synthetic <em>text</em>.</VERS></CHAPTER></BIBLEBOOK></XMLBIBLE>',encoding='utf-8')
            m,r=read_bible_xml(p)
            self.assertEqual(m['name'],'Example')
            self.assertEqual(r,[(1,1,1,'Synthetic text.')])
    def test_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.xml'
            for data in ['<broken>','<other/>','<bible/>','<bible><book number="1"><chapter number="1"><verse number="1">a</verse><verse number="1">b</verse></chapter></book></bible>']:
                p.write_text(data,encoding='utf-8')
                with self.assertRaises(ValueError):read_bible_xml(p)

    def test_rename_and_aliases(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse))')
        metadata={'title':'Original','copyright':'Rights','source':'Source'}
        save_translation(db,'Alt',metadata,[(43,3,16,'Test')])
        save_translation(db,'Andere',metadata,[(43,3,16,'Other')])
        with self.assertRaises(ValueError):rename_translation(db,'Alt','Andere')
        rename_translation(db,'Alt','Neu')
        rename_translation(db,'Neu','Kurz')
        self.assertEqual(resolve_version(db,'Alt'),'Kurz')
        self.assertEqual(default_version(db,'Alt'),'Kurz')
        rows=[{'kind':'bible_reference','reference':'Joh 3,16 (Alt); Joh 3,16 (Andere)','title':'Joh 3,16 (Alt); Joh 3,16 (Andere)'}]
        normalize_plan_versions(db,rows)
        self.assertEqual(rows[0]['reference'],'Joh 3,16 (Kurz); Joh 3,16 (Andere)')
        self.assertEqual(db.execute('SELECT text FROM verses WHERE version=?',('Kurz',)).fetchone()[0],'Test')
        self.assertEqual(db.execute('SELECT copyright FROM bible_modules WHERE version=?',('Kurz',)).fetchone()[0],'Rights')
        rename_translation(db,'Kurz','Alt')
        self.assertEqual(resolve_version(db,'Neu'),'Alt')
        self.assertEqual(resolve_version(db,'Alt'),'Alt')
        db.close()

    def test_delete_translation(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse))')
        metadata={'title':'Original','copyright':'Rights','source':'Source'}
        save_translation(db,'Alt',metadata,[(43,3,16,'Test')])
        save_translation(db,'Andere',metadata,[(43,3,16,'Other')])
        rename_translation(db,'Alt','Neu')
        delete_translation(db,'Neu')
        self.assertEqual(installed_versions(db),['Andere'])
        self.assertEqual(default_version(db,'Neu'),'Andere')
        self.assertEqual(resolve_version(db,'Alt'),'Alt')
        self.assertIsNone(db.execute('SELECT 1 FROM bible_modules WHERE version=?',('Neu',)).fetchone())
        with self.assertRaises(ValueError):delete_translation(db,'Neu')
        delete_translation(db,'Andere')
        self.assertEqual(default_version(db,'Andere'),'')
        save_translation(db,'Alt',metadata,[(43,3,16,'Test')])
        self.assertEqual(installed_versions(db),['Alt'])
        db.close()


class BibleExportTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE verses(version TEXT,book INTEGER,chapter INTEGER,verse INTEGER,text TEXT,PRIMARY KEY(version,book,chapter,verse))')
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/'Export.xml'

    def test_roundtrip_selected_translation_preserves_attribution_and_order(self):
        metadata={'title':'Original & Titel','copyright':'© Beispiel <Rechte>','source':'https://example.org/?a=1&b=2'}
        verses=[(66,22,21,'Letzter Vers'),(1,1,1,'Grüße & <Text>'),(1,2,4,'Zeile eins\nZeile zwei'),(1,1,2,'„Text“')]
        save_translation(self.db,'Meine Bibel',metadata,verses)
        save_translation(self.db,'Andere',metadata,[(1,1,1,'Nicht exportieren')])
        before=list(self.db.iterdump())
        self.assertEqual(export_translation(self.db,'Meine Bibel',self.path),4)
        self.assertEqual(list(self.db.iterdump()),before)
        exported,rows=read_bible_xml(self.path)
        self.assertEqual(exported,dict(metadata,name='Meine Bibel'))
        self.assertEqual(rows,sorted(verses))
        self.assertNotIn('Nicht exportieren',self.path.read_text(encoding='utf-8'))
        self.assertIn("encoding='utf-8'",self.path.read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual(save_translation(self.db,'Wiederimport',exported,rows),4)
        self.assertEqual(self.db.execute("SELECT text FROM verses WHERE version='Wiederimport' AND book=1 AND chapter=1 AND verse=1").fetchone()[0],'Grüße & <Text>')

    def test_legacy_without_metadata(self):
        self.db.execute("INSERT INTO verses VALUES('Alt',1,1,1,'Beispiel')")
        self.assertEqual(export_translation(self.db,'Alt',self.path),1)
        metadata,rows=read_bible_xml(self.path)
        self.assertEqual(metadata,{'name':'Alt','title':'Alt','copyright':'','source':''})
        self.assertEqual(rows,[(1,1,1,'Beispiel')])

    def test_invalid_export_preserves_existing_file(self):
        self.path.write_bytes(b'original')
        with self.assertRaises(ValueError):export_translation(self.db,'Fehlt',self.path)
        self.assertEqual(self.path.read_bytes(),b'original')
        self.db.execute('INSERT INTO verses VALUES(?,?,?,?,?)',('Defekt',1,1,1,'A'+chr(1)))
        with self.assertRaises(ValueError):export_translation(self.db,'Defekt',self.path)
        self.assertEqual(self.path.read_bytes(),b'original')
        self.assertEqual(list(Path(self.folder.name).iterdir()),[self.path])

    def test_export_large_module(self):
        verses=[(book,chapter,verse,f'Synthetischer Vers {book}-{chapter}-{verse}')
                for book in range(1,67) for chapter in range(1,21) for verse in range(1,25)]
        save_translation(self.db,'Testmodul',{'title':'Testmodul','copyright':'','source':''},verses)
        self.assertEqual(export_translation(self.db,'Testmodul',self.path),31680)
        self.assertEqual(read_bible_xml(self.path)[1],verses)
