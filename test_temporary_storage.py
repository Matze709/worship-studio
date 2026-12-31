import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from temporary_storage import prepare_workspace,read_recovery,cleanup,retention_days
from media_library import update_library,sidecar,catalog,library_state
from plan_transfer import save_local_plan,save_package,load_plan

class TemporaryStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.now=time.time()
        self.old=self.now-40*86400
        self.cfg={'temporary_retention_days':30}

    def write(self,path,content=b'asset',age=None):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(content)
        if age is not None:os.utime(path,(age,age))
        return path

    def test_expired_recovery_migrates_once_and_does_not_remove_legacy_assets(self):
        legacy=self.write(self.home/'media'/'old.png',age=self.old)
        self.write(self.home/'autosave.json',b'[]',self.old)
        work=prepare_workspace(self.home)
        self.assertFalse((self.home/'autosave.json').exists())
        self.assertTrue((work/'autosave.json').exists())
        self.assertEqual(read_recovery(work,self.cfg,self.now),[])
        self.assertFalse((work/'autosave.json').exists())
        self.assertEqual(prepare_workspace(self.home),work)
        cleanup(work,self.cfg,[],self.now)
        self.assertTrue(legacy.exists())

    def test_cleanup_keeps_current_favorites_dependencies_and_recent_imports(self):
        work=prepare_workspace(self.home)
        keep=self.write(work/'media'/'active.png',age=self.old)
        unused=self.write(work/'media'/'unused.png',age=self.old)
        unused_side=self.write(sidecar(unused),b'{}',self.old)
        fresh=self.write(work/'media'/'new.png',age=self.now)
        deck=self.write(work/'presentations'/'deck'/'001.png',age=self.old)
        os.utime(deck.parent,(self.old,self.old))
        favorite=self.write(work/'media'/'favorite.pdf',age=self.old)
        self.write(sidecar(favorite),json.dumps({'presentation':{'kind':'presentation','pages':[str(deck)]}}).encode(),self.old)
        update_library(work,[favorite],'favorite')
        legacy=self.write(self.home/'media'/'legacy.jpg',age=self.old)
        update_library(work,[legacy],'favorite')
        orphan=self.write(work/'presentations'/'orphan'/'001.png',age=self.old)
        os.utime(orphan.parent,(self.old,self.old))
        self.assertIn(legacy,catalog(work))
        self.assertIn(legacy.name,library_state(work)['favorites'])
        cleanup(work,self.cfg,[{'kind':'image','path':str(keep)}],self.now)
        for path in (keep,fresh,favorite,deck,legacy):self.assertTrue(path.is_file(),path)
        for path in (unused,unused_side,orphan):self.assertFalse(path.exists(),path)

    def test_disabled_retention_and_cfg_references(self):
        work=prepare_workspace(self.home)
        image=self.write(work/'media'/'logo.png',age=self.old)
        recover=self.write(work/'autosave.json',b'[{"kind":"note"}]',self.old)
        self.assertEqual(read_recovery(work,{'temporary_retention_days':0},self.now),[{'kind':'note'}])
        self.assertEqual(cleanup(work,{'temporary_retention_days':0},[],self.now),0)
        self.assertTrue(recover.exists())
        cleanup(work,{**self.cfg,'other':{'image':str(image)}},[],self.now)
        self.assertTrue(image.exists())
        self.assertEqual(retention_days({'temporary_retention_days':-1}),30)

    def test_saved_local_and_zip_media_survive_expiration(self):
        work=prepare_workspace(self.home)
        image=self.write(work/'media'/'photo.png',age=self.old)
        rows=[{'kind':'image','title':'Photo','path':str(image)},
              {'kind':'countdown','title':'Timer','countdown_layout':{'image':str(image)}}]
        dest=self.home/'saved';dest.mkdir()
        local=dest/'Service.json';package=dest/'Service.zip'
        save_local_plan(local,rows);save_package(package,rows)
        stored=json.loads(local.read_text())
        self.assertFalse(Path(stored[0]['path']).is_absolute())
        self.assertEqual(stored[0]['path'],stored[1]['countdown_layout']['image'])
        self.assertTrue((dest/stored[0]['path']).is_file())
        cleanup(work,self.cfg,[],self.now)
        self.assertFalse(image.exists())
        for path in (local,package):
            recovered=load_plan(path,work)
            self.assertEqual(Path(recovered[0]['path']).read_bytes(),b'asset')
            self.assertEqual(Path(recovered[1]['countdown_layout']['image']).read_bytes(),b'asset')

    def test_symlink_is_not_followed(self):
        work=prepare_workspace(self.home)
        external=self.write(self.home/'external.png',age=self.old)
        target=work/'media'/'linked.png';target.parent.mkdir()
        try:target.symlink_to(external)
        except OSError:self.skipTest('Symlinks not supported')
        cleanup(work,self.cfg,[],self.now)
        self.assertTrue(external.exists())
        self.assertTrue(target.is_symlink())

    def test_retention_dialog_explains_deleted_and_protected_files(self):
        from unittest.mock import Mock,patch
        from temporary_storage import retention_dialog
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        def widget(*args,**kwargs):
            result=Mock();result.options=kwargs;result.parent=args[0]
            widgets.append(result);return result
        app=Mock();app.cfg={};app.temporary_home=prepare_workspace(self.home)
        app.guarded.side_effect=lambda fn:fn()
        with patch('tkinter.StringVar',Var),patch.multiple('tkinter.ttk',Frame=widget,Label=widget,LabelFrame=widget,Combobox=widget,Button=widget):
            retention_dialog(app)
        labels=' '.join(item.options.get('text','') for item in widgets)
        for word in ('Wird nach Ablauf gelöscht','Bleibt erhalten','Automatische Ablaufsicherung','ChurchTools','PowerPoint','Vorschaubilder','Favoriten','ZIP oder JSON','Quelldateien','Programmstart'):
            self.assertIn(word,labels)
        combo=next(item for item in widgets if item.options.get('state')=='readonly')
        combo.options['textvariable'].set('7 Tage')
        save=next(item for item in widgets if item.options.get('text')=='Speichern')
        save.options['command']()
        self.assertEqual(app.cfg['temporary_retention_days'],7)
        app.prefs.assert_called_once()

    def test_one_time_cleanup_requires_confirmation_and_preserves_known_plans(self):
        from unittest.mock import patch,Mock
        from temporary_storage import startup_cleanup_review
        work=prepare_workspace(self.home)
        unused=self.write(self.home/'media'/'old.png')
        temp_unused=self.write(work/'media'/'temporary.png')
        favorite=self.write(self.home/'media'/'favorite.png')
        current=self.write(work/'media'/'current.png')
        saved=self.write(self.home/'media'/'saved.png')
        update_library(work,[favorite],'favorite')
        directory=self.home/'saved-plans';directory.mkdir()
        (directory/'old.json').write_text(json.dumps([{'kind':'image','path':str(saved)}]))
        cfg={'temporary_retention_days':0,'plan_save_directory':str(directory)}
        rows=[{'kind':'image','path':str(current)}]
        with patch('tkinter.messagebox.askyesno',return_value=False) as ask:
            self.assertEqual(startup_cleanup_review(work,cfg,rows,Mock()),0)
            ask.assert_called_once()
            self.assertTrue(unused.exists());self.assertTrue(temp_unused.exists())
            self.assertEqual(startup_cleanup_review(work,cfg,rows,Mock()),0)
            ask.assert_called_once()
        cfg['temporary_cleanup_pending']=True
        with patch('tkinter.messagebox.askyesno',return_value=True):
            self.assertEqual(startup_cleanup_review(work,cfg,rows,Mock()),2)
        for path in (favorite,current,saved):self.assertTrue(path.exists())
        for path in (unused,temp_unused):self.assertFalse(path.exists())
