import copy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from contextlib import ExitStack
from editing_tools import EditingTools
from importer import section_key
from song_save_dialog import ask_churchtools_song_save, confirm_library_save

class Variable:
    def __init__(self,master=None,value=''):self.value=value
    def get(self):return self.value
    def set(self,value):self.value=value

class SongSaveDialogTests(unittest.TestCase):
    def test_destinations_and_default_checkbox(self):
        for action,checked,expected in [('Nur temporär speichern',False,(False,False)),
                                       ('Nur temporär speichern',True,(False,False)),
                                       ('Speichern',False,(True,False)),
                                       ('Speichern',True,(True,True)),
                                       ('Abbrechen',True,None)]:
            with self.subTest(action=action,checked=checked):
                parent=Mock();parent.grab_current.return_value=parent
                app=Mock();w=app.dialog_window.return_value
                widgets=[]
                def widget(*args,**kw):
                    obj=Mock();obj.options=kw;widgets.append(obj);return obj
                def choose():
                    check=next(x for x in widgets if 'variable' in x.options)
                    self.assertFalse(check.options['variable'].get())
                    check.options['variable'].set(checked)
                    next(x for x in widgets if x.options.get('text')==action).options['command']()
                w.wait_window.side_effect=choose
                with patch.multiple('song_save_dialog.ttk',Frame=widget,Label=widget,Button=widget,Checkbutton=widget),patch('song_save_dialog.tk.BooleanVar',Variable):
                    self.assertEqual(ask_churchtools_song_save(app,parent,in_plan=True),expected)
                parent.grab_set.assert_called_once()

    def test_confirm_replacing_existing_library_song_before_upload(self):
        app=Mock();song={'metadata':{'Title':'Test'}}
        app.db.execute.return_value.fetchone.return_value=('yes',)
        with patch('song_save_dialog.mb.askyesno',return_value=False) as confirm:
            self.assertFalse(confirm_library_save(app,song,app.r))
            confirm.assert_called_once()
        app.db.execute.return_value.fetchone.return_value=None
        with patch('song_save_dialog.mb.askyesno') as confirm:
            self.assertTrue(confirm_library_save(app,song,app.r))
            confirm.assert_not_called()

    def test_editor_routes_all_choices_without_unrequested_persistence(self):
        for choice,confirm,upload,store,commit in [(None,True,False,False,False),
                ((False,False),True,False,False,True),
                ((True,False),True,True,False,True),
                ((True,True),True,True,True,True),
                ((True,True),False,False,False,False)]:
            with self.subTest(choice=choice,confirm=confirm):
                origin={'base':'https://example.church.tools/api','song_id':1,'arrangement_id':2}
                original={'metadata':{'Title':'Test'},'sections':[{'label':'Vers 1','text':'Beispiel'}],
                          'order':['Vers 1'],'churchtools_origin':origin}
                row={'kind':'song','title':'Test','song':copy.deepcopy(original)}
                app=Mock(rows=[row],cfg={},ui_palette={'well':'#FFFFFF'},section_key=section_key,
                         churchtools_url='https://example.church.tools/api',churchtools_token='test',
                         data_home=Path('.'))
                w=app.dialog_window.return_value;w.after.side_effect=lambda delay,fn:fn()
                widgets=[]
                def widget(*args,**kw):
                    obj=Mock();obj.options=kw;widgets.append(obj);return obj
                def text_widget(*args,**kw):
                    obj=widget(*args,**kw);obj.get.return_value='Geändert';return obj
                class ImmediateThread:
                    def __init__(self,target,**kwargs):self.target=target
                    def start(self):self.target()
                with ExitStack() as stack:
                    stack.enter_context(patch.multiple('editing_tools.ttk',**{name:widget for name in ('Frame','Label','Entry','Button','Checkbutton')}))
                    stack.enter_context(patch.multiple('editing_tools.tk',StringVar=Variable,BooleanVar=Variable,Listbox=widget,Text=text_widget))
                    stack.enter_context(patch('song_save_dialog.ask_churchtools_song_save',return_value=choice))
                    confirmation=stack.enter_context(patch('song_save_dialog.confirm_library_save',return_value=confirm))
                    client=stack.enter_context(patch('churchtools_client.ChurchTools'))
                    replace=stack.enter_context(patch('churchtools_writeback.replace_song_file',return_value=dict(origin,sha256='new')))
                    stack.enter_context(patch('download_confirmation.approval_for'))
                    stack.enter_context(patch('threading.Thread',ImmediateThread))
                    stack.enter_context(patch('editing_tools.mb.showinfo'))
                    error=stack.enter_context(patch('editing_tools.mb.showerror'))
                    EditingTools.edit_existing(app,row=row)
                    self.assertFalse(any(x.options.get('text')=='Auch in der lokalen Liedbibliothek auf diesem PC speichern' for x in widgets))
                    next(x for x in widgets if x.options.get('text')=='Änderungen speichern').options['command']()
                    error.assert_not_called()
                    self.assertEqual(client.called,upload)
                    self.assertEqual(replace.called,upload)
                    self.assertEqual(app.store.called,store)
                    self.assertEqual(w.destroy.called,commit)
                    if choice and choice[1]:confirmation.assert_called_once()
                    else:confirmation.assert_not_called()
                    if commit:
                        self.assertEqual(app.rows[0]['song']['sections'][0]['text'],'Geändert')
                        self.assertEqual(app.rows[0]['song']['churchtools_origin'].get('sha256'),'new' if upload else None)
                    else:self.assertIs(app.rows[0],row)
