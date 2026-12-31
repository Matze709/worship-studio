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
