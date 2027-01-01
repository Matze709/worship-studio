"""Upgrade/restart regressions for persistent user preferences."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from settings_store import load_settings,save_settings,backup_path,SettingsError
from speech_runtime import AudioDevice,audio_input_choice,audio_input_record,audio_input_preference


class SettingsPersistenceTests(unittest.TestCase):
    def test_existing_settings_and_future_fields_survive_app_save(self):
        from app import App
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)/'.worship-studio';home.mkdir()
            path=home/'settings.json'
            old={'churchtools_url':'https://example.church.tools/api','appearance':'dark','song_folder':'/songs',
                 'churchtools_bible_version':'Schlachter 2000','bible_font_sizes':{'min':24,'max':40},
                 'song_settings':{'outputs':{'Stage':{'section':'off','size':62}}},
                 'display_assignments':{'Stage':'win:example'},
                 'output_layouts':{'Stage':{'enabled':True}},
                 'next_slide_layout':{'enabled':False},'section_colors':{'verse':'#123456'},
                 'templates':{'weekly':{'title':'Vorlage'}},'global_presenter':True,'single_click_live':True,
                 'workspace_layout':{'size':[1300,800],'sashes':[.25,.68]},
                 'bible_editor_layout':{'collapsed':False,'height':280},
                 'speech_inputs':{'bible':{'name':'USB','host':'MME','index':3,'channel':2}},
                 'future_setting':{'nested':[1,2,{'value':'bleibt'}]}}
            old['behavior']='Beibehalten'
            path.write_text(json.dumps(old),encoding='utf-8') # original release format
            for name in ('library.sqlite','autosave.json','churchtools-connection.json'):
                (home/name).write_bytes(b'unchanged user data')
            var=lambda value:SimpleNamespace(get=lambda:value)
            app=SimpleNamespace(cfg=load_settings(path)[0],r=Mock(),shortcuts={'go':'F5'},
                output_profiles=[{'id':'Stage','name':'Bühne','default':True}],
                version=var('Elberfelder'),headers={'Stage':var(False)},geometry={'Stage':var('1920x1080+0+0')},
                font=var('Arial'),size=var(72),bg=var('#000000'),fg=var('#ffffff'))
            app.r.winfo_ismapped.return_value=False
            with patch('app.HOME',home):
                App.prefs(app)
                newer=load_settings(path)[0]
                for key,value in old.items():self.assertEqual(newer[key],'Schwarz' if key=='behavior' else value,key)
                self.assertEqual(newer['size'],72)
                self.assertEqual(newer['headers'],{'Stage':False})
                self.assertEqual(newer['geometry']['Stage'],'1920x1080+0+0')
                self.assertEqual(load_settings(backup_path(path))[0],newer)
                # Repeated saves after another upgrade preserve the same data.
                app.cfg=newer;app.size=var(80);App.prefs(app)
                self.assertEqual(load_settings(path)[0]['size'],80)
                self.assertEqual(load_settings(path)[0]['future_setting'],old['future_setting'])
            for name in ('library.sqlite','autosave.json','churchtools-connection.json'):
                self.assertEqual((home/name).read_bytes(),b'unchanged user data')

    def test_churchtools_default_is_independent_and_survives_module_rename(self):
        import sqlite3
        from app import App
        from bible_import import churchtools_default_version,rename_translation,delete_translation
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(v,43,3,16,v) for v in ('Schlachter 2000','Luther 1912')])
        try:
            with tempfile.TemporaryDirectory() as d:
                path=Path(d)/'settings.json'
                app=SimpleNamespace(db=db,cfg={'version':'Luther 1912'})
                app.prefs=lambda:save_settings(path,app.cfg)
                self.assertEqual(churchtools_default_version(db,None,'Luther 1912'),'Luther 1912')
                App.save_churchtools_bible_version(app,'Schlachter 2000')
                settings=load_settings(path)[0]
                self.assertEqual(settings['version'],'Luther 1912')
                self.assertEqual(churchtools_default_version(db,settings['churchtools_bible_version'],'Luther 1912'),'Schlachter 2000')
                with self.assertRaises(ValueError):App.save_churchtools_bible_version(app,'Unbekannt')
                rename_translation(db,'Schlachter 2000','Schlachter')
                self.assertEqual(churchtools_default_version(db,settings['churchtools_bible_version'],'Luther 1912'),'Schlachter')
                delete_translation(db,'Schlachter')
                self.assertEqual(churchtools_default_version(db,settings['churchtools_bible_version'],'Luther 1912'),'Luther 1912')
                app.prefs=Mock(side_effect=OSError('Test'))
                with self.assertRaises(OSError):App.save_churchtools_bible_version(app,'Luther 1912')
                self.assertEqual(app.cfg['churchtools_bible_version'],'Schlachter 2000')
        finally:db.close()

    def test_churchtools_import_preferences_persist_and_keep_defaults(self):
        import sqlite3
        from app import App,churchtools_import_preferences
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE verses(version,book,chapter,verse,text)')
        db.executemany('INSERT INTO verses VALUES(?,?,?,?,?)',[(v,43,3,16,v) for v in ('Schlachter 2000','Luther 1912')])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'settings.json'
            app=SimpleNamespace(db=db,cfg={'churchtools_bible_version':'Schlachter 2000','unrelated':42})
            app.prefs=lambda:save_settings(path,app.cfg)
            self.assertEqual(churchtools_import_preferences(app.cfg,db,'Luther 1912'),(True,True,True,'Schlachter 2000'))
            App.save_churchtools_import_preferences(app,False,True,False,'Luther 1912')
            reloaded=load_settings(path)[0]
            self.assertEqual(churchtools_import_preferences(reloaded,db,'Schlachter 2000'),(False,True,False,'Luther 1912'))
            self.assertEqual(reloaded['unrelated'],42)
            with self.assertRaises(ValueError):
                App.save_churchtools_import_preferences(app,True,False,True,'Unbekannt')
            self.assertEqual(app.cfg,reloaded)
            app.prefs=Mock(side_effect=OSError('Test'))
            with self.assertRaises(OSError):
                App.save_churchtools_import_preferences(app,True,False,True,'Schlachter 2000')
            self.assertEqual(app.cfg,reloaded)
            db.execute('DELETE FROM verses')
            app.prefs=lambda:save_settings(path,app.cfg)
            self.assertEqual(churchtools_import_preferences(app.cfg,db,'Luther 1912'),(False,True,False,''))
            App.save_churchtools_import_preferences(app,True,False,True,'')
            self.assertEqual(churchtools_import_preferences(load_settings(path)[0],db,'Luther 1912'),(True,False,True,''))
            self.assertEqual(app.cfg['churchtools_bible_version'],'Luther 1912')

    def test_recover_corrupt_settings_and_keep_original(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';expected={'appearance':'dark','custom':[1,2,3]}
            save_settings(p,expected)
            p.write_bytes(b'{damaged')
            self.assertEqual(load_settings(p),(expected,True))
            save_settings(p,expected)
            self.assertEqual(load_settings(p),(expected,False))
            archives=list(p.parent.glob('settings.json.corrupt-*'))
            self.assertEqual(len(archives),1);self.assertEqual(archives[0].read_bytes(),b'{damaged')
            p.unlink()
            self.assertEqual(load_settings(p),(expected,True))

    def test_unrecoverable_settings_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';p.write_bytes(b'bad')
            backup_path(p).write_bytes(b'[]')
            with self.assertRaises(SettingsError):load_settings(p)
            with self.assertRaises(SettingsError):save_settings(p,{'appearance':'light'})
            self.assertEqual(p.read_bytes(),b'bad')
            self.assertEqual(backup_path(p).read_bytes(),b'[]')

    def test_interrupted_save_leaves_old_primary_and_complete_backup(self):
        import settings_store
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';save_settings(p,{'size':50})
            real=settings_store._atomic_bytes
            def fail(path,data):
                if path==p:raise OSError('Interrupted replace')
                real(path,data)
            with patch('settings_store._atomic_bytes',side_effect=fail):
                with self.assertRaises(OSError):save_settings(p,{'size':60})
            self.assertEqual(load_settings(p),({'size':50},False))
            self.assertEqual(load_settings(backup_path(p))[0],{'size':60})

    def test_microphone_device_restored_after_renumbering_and_missing_device(self):
        usb=AudioDevice(7,'USB Mixer',0,'WASAPI',4,48000)
        saved=audio_input_record(usb,3)
        devices=[AudioDevice(1,'Laptop',0,'WASAPI',1,48000),AudioDevice(11,'USB Mixer',1,'WASAPI',4,48000)]
        self.assertEqual(audio_input_choice(devices,1,saved),(1,3,False))
        self.assertEqual(audio_input_choice(devices[:1],1,saved),(0,1,True))
        self.assertEqual(audio_input_choice([],1,saved),(-1,1,True))
        self.assertEqual(audio_input_choice([AudioDevice(11,'USB Mixer',1,'WASAPI',1,48000)],11,saved),(0,1,False))
        cfg={'speech_inputs':{'bible':saved,'lyrics':{'name':'Other'}}}
        self.assertEqual(audio_input_preference(cfg,'bible'),saved)
        self.assertEqual(audio_input_preference(cfg,'lyrics'),{'name':'Other'})

    def test_remember_audio_selection_only_updates_current_assistant(self):
        from speech_bible_dialog import SpeechBibleDialog
        dialog=SpeechBibleDialog.__new__(SpeechBibleDialog)
        dialog.lyrics=True;dialog.app=Mock();dialog.app.cfg={'speech_inputs':{'bible':{'name':'Other'}}}
        dialog.devices=[AudioDevice(7,'Mixer',0,'WASAPI',4,48000)]
        dialog.device_box=Mock();dialog.device_box.current.return_value=0
        dialog.channel=Mock();dialog.channel.get.return_value='3';dialog.status=Mock()
        dialog.remember_audio_input()
        self.assertEqual(dialog.app.cfg['speech_inputs']['bible'],{'name':'Other'})
        self.assertEqual(dialog.app.cfg['speech_inputs']['lyrics']['channel'],3)
        dialog.app.prefs.assert_called_once()
        dialog.remember_audio_input();dialog.app.prefs.assert_called_once()
        dialog.channel.get.return_value='2';dialog.app.prefs.side_effect=OSError('disk')
        dialog.remember_audio_input()
        self.assertEqual(dialog.app.cfg['speech_inputs']['lyrics']['channel'],3)
        dialog.status.set.assert_called_once()

    def test_real_app_reopen_keeps_saved_preferences_and_data(self):
        import tkinter as tk
        import app
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        root.withdraw()
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            try:
                with patch.object(app,'HOME',home),patch.object(app.App,'data_home',home):
                    a=app.App(root)
                    a.cfg['song_settings']={'outputs':{'Stage':{'section':'off','size':64}}}
                    a.cfg['display_assignments']={'Stage':'win:example'}
                    a.cfg['future_setting']={'preserve':True}
                    a.choose_tile_size('Detailansicht')
                    a.choose_single_click_live(True)
                    a.headers['Stage'].set(False);a.font.set('Arial');a.size.set(60)
                    a.append({'kind':'note','title':'Gespeicherter Ablauf','body':'Text'})
                    a.prefs()
                    with patch.object(app.mb,'askokcancel',return_value=True):a.close()
                    root=tk.Tk();root.withdraw();b=app.App(root)
                    self.assertEqual(b.cfg['song_settings']['outputs']['Stage'],{'section':'off','size':64})
                    self.assertEqual(b.cfg['display_assignments'],{'Stage':'win:example'})
                    self.assertEqual(b.cfg['future_setting'],{'preserve':True})
                    self.assertEqual(b.tile_size.get(),'Detailansicht')
                    self.assertIs(b.cfg['single_click_live'],True)
                    self.assertEqual(b.tile_size_switch.index(),1)
                    self.assertFalse(b.headers['Stage'].get());self.assertEqual(b.size.get(),60)
                    self.assertEqual(b.rows[0]['title'],'Gespeicherter Ablauf')
                    with patch.object(app.mb,'askokcancel',return_value=True):b.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
