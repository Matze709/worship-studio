import json
import os
import tempfile
import tkinter as tk
import unittest
import zipfile
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock, patch
from app import App
from plan_save_dialog import choose_plan_save_path, initial_save_folder, list_existing_plans, save_destination


class PlanSaveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)

    def test_existing_formats_visible_together(self):
        for index,name in enumerate(('Sonntag.zip','Mittwoch.JSON','Alt.col','Foto.jpg','.versteckt.zip')):
            path=self.folder/name
            path.touch()
            os.utime(path,(1000+index,1000+index))
        (self.folder/'Ordner.zip').mkdir()
        self.assertEqual([x.path.name for x in list_existing_plans(self.folder)],
                         ['Alt.col','Mittwoch.JSON','Sonntag.zip'])

    def test_initial_folder(self):
        home=self.folder/'home';home.mkdir()
        documents=home/'Documents';documents.mkdir()
        remembered=self.folder/'letzter Ordner';remembered.mkdir()
        with patch('plan_save_dialog.Path.home',return_value=home):
            self.assertEqual(initial_save_folder({'plan_save_directory':str(remembered)}),remembered)
            self.assertEqual(initial_save_folder({'plan_save_directory':str(self.folder/'missing')}),documents)
            documents.rmdir()
            self.assertEqual(initial_save_folder({}),home)

    def test_destination_extensions(self):
        for name,kind,expected in [('Gottesdienst','zip','Gottesdienst.zip'),
                                   ('Ablauf.ZIP','zip','Ablauf.ZIP'),
                                   ('25.12.2026','json','25.12.2026.json'),
                                   ('Ablauf.json','json','Ablauf.json')]:
            with self.subTest(name=name):
                self.assertEqual(save_destination(self.folder,name,kind),self.folder/expected)

    def test_invalid_destinations(self):
        (self.folder/'exists.zip').mkdir()
        for name in ('','..','../plan','a\\b','abc:foo','name.','name.json','plan.col','exists'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                save_destination(self.folder,name,'zip')
        with self.assertRaises(ValueError):save_destination(self.folder/'missing','plan','zip')
        with self.assertRaises(ValueError):save_destination(self.folder,'plan','col')

    def fake_app(self,rows=None):
        return SimpleNamespace(rows=rows or [{'kind':'header','title':'Begrüßung'}],
                               cfg={},prefs=Mock(),status=Mock(),guarded=lambda fn:fn())

    def test_zip_and_json_saved_and_folder_remembered(self):
        for suffix in ('ZIP','JSON'):
            with self.subTest(suffix=suffix):
                app=self.fake_app();path=self.folder/('Ablauf.'+suffix)
                with patch('plan_save_dialog.choose_plan_save_path',return_value=path):
                    App.save(app)
                if suffix=='ZIP':
                    with zipfile.ZipFile(path) as archive:
                        rows=json.loads(archive.read('Ablauf.json'))
                else:rows=json.loads(path.read_text(encoding='utf8'))
                self.assertEqual(rows,app.rows)
                self.assertEqual(app.cfg['plan_save_directory'],str(self.folder))
                app.prefs.assert_called_once()
                self.assertIn(path.name,app.status.set.call_args.args[0])

    def test_cancel_leaves_settings_and_files_untouched(self):
        app=self.fake_app()
        with patch('plan_save_dialog.choose_plan_save_path',return_value=None):App.save(app)
        self.assertEqual(app.cfg,{})
        self.assertEqual(list(self.folder.iterdir()),[])
        app.prefs.assert_not_called()

    def test_failed_zip_does_not_replace_existing_plan(self):
        app=self.fake_app([{'kind':'image','title':'Fehlendes Bild','path':str(self.folder/'missing.png')}])
        path=self.folder/'Ablauf.zip';path.write_bytes(b'old file')
        with patch('plan_save_dialog.choose_plan_save_path',return_value=path),self.assertRaises(ValueError):
            App.save(app)
        self.assertEqual(path.read_bytes(),b'old file')
        self.assertEqual(app.cfg,{})
        app.prefs.assert_not_called()

    def test_real_dialog_lists_formats_and_confirms_overwrite(self):
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Kein grafischer Bildschirm verfügbar')
        self.addCleanup(root.destroy)
        root.geometry('350x200+0+0')
        root.update()
        for name in ('Ablauf.zip','Anderer.json'):(self.folder/name).touch()
        windows=[];failures=[]
        def window(*args):
            w=tk.Toplevel(root);w.geometry('760x560+15+15');windows.append(w);return w
        app=SimpleNamespace(cfg={'plan_save_directory':str(self.folder)},dialog_window=window,
                            ui_palette={'red':'#b02040'})
        def descendants(w):
            for child in w.winfo_children():
                yield child
                yield from descendants(child)
        def interact():
            w=windows[0]
            try:
                widgets=list(descendants(w))
                tree=next(x for x in widgets if isinstance(x,ttk.Treeview))
                names={tree.item(i,'values')[0]:i for i in tree.get_children()}
                self.assertEqual(set(names),{'Ablauf.zip','Anderer.json'})
                tree.selection_set(names['Anderer.json'])
                tree.event_generate('<<TreeviewSelect>>')
                w.update_idletasks()
                button=next(x for x in widgets if isinstance(x,ttk.Button) and x.cget('text')=='Speichern')
                # First refusal must keep the window open; second accepts.
                button.invoke();self.assertTrue(w.winfo_exists());button.invoke()
            except Exception as exc:
                failures.append(exc)
                if w.winfo_exists():w.destroy()
        root.after(100,interact)
        with patch('plan_save_dialog.mb.askyesno',side_effect=[False,True]) as confirm:
            result=choose_plan_save_path(app)
        if failures:raise failures[0]
        self.assertEqual(result,self.folder/'Anderer.json')
        self.assertEqual(confirm.call_count,2)


if __name__=='__main__':unittest.main()
