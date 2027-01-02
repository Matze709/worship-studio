import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from rich_notes import NoteSelection, format_selected_text, InlineNoteEditor, note_format_buttons, selected_bullet_lines, toggle_selected_bullets

class NoteSelectionTests(unittest.TestCase):
    def test_selection_is_retained_across_toolbar_focus_but_not_after_caret_click(self):
        text=Mock()
        text.tag_ranges.return_value=('1.2','1.5')
        text.compare.return_value=True
        selection=NoteSelection(text)
        selection.capture()
        text.tag_ranges.return_value=()
        text.focus_get.return_value=Mock()
        self.assertEqual(selection.bounds(),('1.2','1.5'))
        selection.clear()
        text.focus_get.return_value=text
        self.assertEqual(selection.bounds(),())

    def test_formatting_does_not_change_anything_without_selection(self):
        text=Mock();selection=Mock();selection.bounds.return_value=()
        for key in ('bold','italic','strike','underline','size'):
            self.assertFalse(format_selected_text(text,selection,{},Mock(),Mock(),key))
        text.tag_add.assert_not_called();text.tag_remove.assert_not_called()

    def test_selected_characters_only_are_retagged(self):
        text=Mock();selection=Mock();selection.bounds.return_value=('1','3')
        original=[{'bold':False,'italic':False},{'bold':False,'italic':True},
                  {'bold':False,'italic':False},{'bold':False,'italic':False}]
        styles={'before':original[0],'italic':original[1]}
        text.compare.side_effect=lambda a,op,b:int(a)<int(b)
        text.index.side_effect=lambda x:str(int(x[:-3])+1) if x.endswith('+1c') else x
        def tag_for(style):
            tag=str(style);styles[tag]=style;return tag
        self.assertTrue(format_selected_text(text,selection,styles,lambda i:original[int(i)],tag_for,'bold',True))
        self.assertTrue(all(call.args[1:]==('1','3') for call in text.tag_remove.call_args_list))
        applied=[(styles[call.args[0]],call.args[1:]) for call in text.tag_add.call_args_list]
        self.assertEqual(applied,[({'bold':True,'italic':True},('1','2')),({'bold':True,'italic':False},('2','3'))])
        selection.restore.assert_called_once_with(('1','3'))

    def test_four_independent_format_tiles(self):
        text=Mock();selection=Mock();selection.bounds.return_value=('1','3')
        text.compare.side_effect=lambda a,op,b:int(a)<int(b) if op=='<' else int(a)>int(b)
        text.count.side_effect=lambda a,b,*args:(int(b)-int(a),)
        styles={'bold':{'bold':True},'ital':{'italic':True}}
        text.tag_ranges.side_effect=lambda tag:{'bold':('1','3'),'ital':('1','2')}.get(tag,())
        apply=Mock()
        with patch('rich_notes.FormatButton',side_effect=lambda *a,**kw:Mock()) as factory:
            controls,sync=note_format_buttons(Mock(),text,styles,{},apply,selection)
            self.assertEqual(list(controls),['bold','italic','underline','strike'])
            self.assertEqual([call.kwargs['icon'] for call in factory.call_args_list],
                             ['format_bold','format_italic','format_underline','format_strike'])
            controls['bold'].set_active.assert_called_with(True)
            controls['italic'].set_active.assert_called_with(False)
            factory.call_args_list[0].args[1]();apply.assert_called_with('bold',False)
            factory.call_args_list[1].args[1]();apply.assert_called_with('italic',True)
            selection.bounds.return_value=();sync()
            for control in controls.values():control.set_active.assert_called_with(False)

    def test_bullets_require_nonempty_selection(self):
        text=Mock();selection=Mock();selection.bounds.return_value=()
        self.assertFalse(toggle_selected_bullets(text,selection,Mock(),Mock()))
        text.insert.assert_not_called();text.delete.assert_not_called()

    def test_bullets_only_edit_selected_paragraphs_and_toggle(self):
        text=Mock();selection=Mock();selection.bounds.return_value=('2.3','4.0')
        positions={'2.3 linestart':'2.0','4.0-1c linestart':'3.0',
                   'note_bullet_start':'2.5','note_bullet_end':'4.0'}
        text.index.side_effect=lambda idx:positions[idx]
        text.get.side_effect=lambda a,b:'• ' if a=='2.0' else 'Te'
        self.assertEqual(selected_bullet_lines(text,selection),[('2.0',True),('3.0',False)])
        self.assertTrue(toggle_selected_bullets(text,selection,Mock(),lambda style:'tag'))
        text.insert.assert_called_once_with('3.0','• ','tag')
        text.delete.assert_not_called()
        text.insert.reset_mock();text.get.side_effect=None;text.get.return_value='• '
        self.assertTrue(toggle_selected_bullets(text,selection,Mock(),Mock()))
        self.assertEqual([c.args for c in text.delete.call_args_list],[('3.0','3.0+2c'),('2.0','2.0+2c')])
        text.insert.assert_not_called()
        selection.restore.assert_called_with(('2.5','4.0'))

    def test_bullet_tile_is_independent(self):
        text=Mock();selection=Mock();selection.bounds.return_value=()
        bullet=Mock()
        with patch('rich_notes.FormatButton',side_effect=lambda *a,**kw:Mock()) as factory:
            controls,sync=note_format_buttons(Mock(),text,{}, {},Mock(),selection,bullet=bullet)
            self.assertEqual(list(controls),['bold','italic','underline','strike','bullet'])
            self.assertEqual(factory.call_args.kwargs['icon'],'format_bullet')
            factory.call_args.args[1]();bullet.assert_called_once_with()
            controls['bullet'].set_active.assert_called_with(False)

    def test_resize_drag_direction_and_bounds(self):
        editor=SimpleNamespace(resize_start=(400,120),text_height_limit=lambda:260,fit_editor=Mock())
        for pointer,expected in [(340,180),(0,260),(600,50)]:
            self.assertEqual(InlineNoteEditor.drag_resize(editor,SimpleNamespace(y_root=pointer)),'break')
            self.assertEqual(editor.preferred_text_height,expected)

    def test_real_editor_selection_and_resizing(self):
        import tkinter as tk
        from tkinter import ttk
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            root.geometry('850x700')
            workspace=tk.Frame(root);workspace.pack(fill='both',expand=True)
            parts=ttk.Frame(workspace,height=200);parts.pack(fill='both',expand=True)
            app=SimpleNamespace(ui_palette=palette('light'),size=SimpleNamespace(get=lambda:48),parts=parts)
            editor=InlineNoteEditor(workspace,app)
            row={'kind':'note','title':'Example','body':'Alpha Beta Gamma'}
            editor.select_row(row);root.update()
            editor.text.tag_add('sel','1.6','1.10')
            root.update()
            # Simulate the toolbar taking focus before formatting.
            editor.resize_grip.focus_set()
            for key in ('bold','italic','underline','strike'):editor.format_buttons[key].invoke()
            root.update()
            self.assertEqual(editor.style_at('1.0')['bold'],False)
            self.assertEqual(editor.style_at('1.6')['bold'],True)
            self.assertEqual(editor.style_at('1.6')['italic'],True)
            self.assertEqual(editor.style_at('1.6')['strike'],True)
            self.assertTrue(editor.style_at('1.6')['underline'])
            editor.format_buttons['bold'].invoke();self.assertFalse(editor.style_at('1.6')['bold'])
            self.assertEqual(editor.style_at('1.11')['strike'],False)
            editor.size.set('66');editor.apply_size()
            self.assertEqual(editor.style_at('1.6')['size'],66)
            self.assertEqual(editor.style_at('1.0')['size'],48)
            self.assertEqual(editor.style_at('1.11')['size'],48)
            editor.text.tag_remove('sel','1.0','end');editor.selection.clear()
            editor.format('bold',True)
            self.assertFalse(editor.style_at('1.0')['bold'])
            editor.size.set('90');editor.apply_size()
            self.assertEqual(editor.style_at('1.0')['size'],48)
            editor.format_buttons['bullet'].invoke()
            self.assertEqual(editor.text.get('1.0','end-1c'),'Alpha Beta Gamma')
            editor.text.tag_add('sel','1.6','1.10')
            editor.format_buttons['bullet'].invoke()
            self.assertEqual(editor.text.get('1.0','end-1c'),'• Alpha Beta Gamma')
            self.assertTrue(editor.format_buttons['bullet'].active)
            self.assertEqual(editor.style_at('1.8')['size'],66)
            editor.format_buttons['bullet'].invoke()
            self.assertEqual(editor.text.get('1.0','end-1c'),'Alpha Beta Gamma')
            before=editor.text_holder.winfo_height()
            editor.resize_by(80);root.update()
            self.assertGreater(editor.text_holder.winfo_height(),before)
            self.assertTrue(parts.winfo_ismapped())
            self.assertTrue(editor.save_button.winfo_ismapped())
        finally:root.destroy()
