"""Headless tests of the real dialog callbacks (no Tk display required)."""
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock,patch

from output_profiles import load_outputs
from song_settings_dialog import open_song_settings_dialog
from font_size_controls import font_size_options
from workspace_style import palette


class FontSizePresetTests(unittest.TestCase):
    def test_presets_are_shared_and_bounded_for_all_font_controls(self):
        for low,high in ((8,48),(12,90),(12,120),(8,60),(8,36),(18,90),(12,180),(12,300)):
            with self.subTest(low=low,high=high):
                sizes=font_size_options(low,high)
                self.assertEqual(sizes,tuple(sorted(set(sizes))))
                self.assertEqual((sizes[0],sizes[-1]),(low,high))
                self.assertIn(24,sizes);self.assertNotIn(25,sizes)
                self.assertLess(len(sizes),high-low+1)
                self.assertTrue(all(b-a>=2 for a,b in zip(sizes,sizes[1:]) if a>=12))
                self.assertEqual(font_size_options(low,high,'25'),tuple(sorted((*sizes,25))))
                self.assertEqual(font_size_options(low,high,'0'),sizes)
                self.assertEqual(font_size_options(low,high,'invalid'),sizes)


class SongSettingsFormTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.widgets=[];self.jobs={};self.counter=0
        owner=self
        class Variable:
            def __init__(self,master=None,value=''):self.value=value;self.traces=[]
            def get(self):return self.value
            def set(self,value):
                self.value=value
                for callback in self.traces:callback()
            def trace_add(self,mode,callback):self.traces.append(callback);return callback
            def trace_remove(self,mode,callback):self.traces.remove(callback)
        class Widget:
            def __init__(self,master=None,**kw):
                self.master=master;self.kw=kw;self.callbacks={};self.children=[];self.flags=set();self.destroyed=False
                self.kind=type(self).__name__;self.grid_options={};self.tabs=[];self.selection=None
                self.requested_height=300;self.viewport_height=540;self.scroll_calls=[];self.scroll_position=None
                if master is not None:master.children.append(self)
                owner.widgets.append(self)
            def __getattr__(self,name):return lambda *args,**kwargs:None
            def configure(self,**kw):self.kw.update(kw)
            def cget(self,key):return self.kw.get(key,'')
            def bind(self,event,callback,**kw):self.callbacks[event]=callback
            def grid(self,**kw):self.grid_options=kw
            def grid_remove(self):self.grid_options={}
            def grid_info(self):return self.grid_options
            def winfo_children(self):return self.children
            def winfo_exists(self):return not self.destroyed
            def winfo_width(self):return 960
            def winfo_height(self):return self.viewport_height
            def winfo_reqheight(self):return self.requested_height
            def yview_scroll(self,*args):self.scroll_calls.append(args)
            def yview_moveto(self,value):self.scroll_position=value
            def winfo_screenwidth(self):return 1440
            def winfo_screenheight(self):return 900
            def state(self,flags=None):
                if flags is None:return tuple(self.flags)
                for flag in flags:
                    if flag.startswith('!'):self.flags.discard(flag[1:])
                    else:self.flags.add(flag)
            def add(self,child,**kw):
                self.tabs.append((child,kw))
                if self.selection is None:self.selection=child
            def select(self,child=None):
                if child is not None:self.selection=child
                return str(self.selection)
            def after_idle(self,fn):
                owner.counter+=1;owner.jobs[owner.counter]=fn;return owner.counter
            def after_cancel(self,job):owner.jobs.pop(job,None)
            def destroy(self):
                self.destroyed=True
                if '<Destroy>' in self.callbacks:self.callbacks['<Destroy>'](SimpleNamespace(widget=self))
            def set(self,value):self.kw['textvariable'].set(value)
            def get(self):return self.kw['textvariable'].get()
            def invoke(self):return self.kw['command']()
        class OutputTabs(Widget):
            def __init__(self,parent,variable,options,command,p,*,icons=None):
                super().__init__(parent,textvariable=variable,values=[v for v,_ in options],command=command,icons=icons)
            def choose(self,index):
                self.set(self.kw['values'][index]);self.invoke()
        class FormatButton(Widget):
            def __init__(self,parent,command,p,*,icon='format_bold'):
                super().__init__(parent,command=command,icon=icon)
                self.active=False
            def set_active(self,active):self.active=active
        self.stack.enter_context(patch('workspace_style.FormatButton',FormatButton))
        self.stack.enter_context(patch('song_settings_dialog.OutputTabs',OutputTabs))
        classes={name:type(name,(Widget,),{}) for name in ('Frame','Button','Label','Combobox','Spinbox','Checkbutton','Panedwindow','Notebook','Scrollbar','LabelFrame')}
        self.stack.enter_context(patch.multiple('song_settings_dialog.ttk',**classes))
        self.stack.enter_context(patch.multiple('song_settings_dialog.tk',StringVar=Variable,BooleanVar=Variable,Canvas=Widget,Label=classes['Label']))
        self.stack.enter_context(patch('song_settings_dialog.tkfont.families',return_value=('Arial','Helvetica')))
        self.draw=self.stack.enter_context(patch('song_settings_dialog.draw_text_region',return_value=[]))
        self.stack.enter_context(patch('song_settings_dialog.draw_clock'))
        self.app=Mock();self.app.cfg={};self.app.output_profiles=load_outputs({});self.app.monitor_output='Beamer'
        self.app.ui_palette=palette('light');self.app.headers={};self.app.font.get.return_value='Arial'
        self.app.size.get.return_value=48;self.app.bg.get.return_value='#122A35';self.app.fg.get.return_value='#FFFFFF'
        self.app.output_format_size.return_value=(960,540);self.app.output_clock_layout.return_value={'enabled':False}
        self.app.dialog_window.side_effect=lambda *a,**kw:Widget()
        self.app.guarded.side_effect=lambda fn:fn()

    def open(self):
        self.widgets.clear();open_song_settings_dialog(self.app)
        self.window=self.widgets[0]

    def by_label(self,text):
        return next(x for x in self.widgets if x.kind=='Label' and x.kw.get('text')==text)

    def field(self,label,kind):
        item=self.by_label(label)
        control=next(x for x in item.master.children if x.grid_options.get('row')==item.grid_options.get('row') and x.grid_options.get('column')==1)
        if control.kind==kind:return control
        return next(x for x in control.children if x.kind==kind)

    def button(self,text):
        return next(x for x in self.widgets if x.kind=='Button' and x.kw.get('text')==text)

    def size(self,label):
        return self.field(label,'Combobox')

    def switch(self,name):
        scope=next(x for x in self.widgets if x.kind=='OutputTabs' and name in x.kw.get('values',[]))
        scope.choose(scope.kw['values'].index(name))

    def test_font_sizes_and_other_controls_scroll_form_without_editing(self):
        self.open()
        for label,lo,hi in [('Minimale Liedtextgröße',12,120),('Maximale Liedtextgröße',12,120),('Titel-/Überschriftgröße',8,60),('Schriftgröße',12,90),('Größe der Angaben',8,36)]:
            control=self.size(label)
            self.assertEqual(control.kw['state'],'readonly')
            control.kw['postcommand']()
            self.assertEqual(control.kw['values'],font_size_options(lo,hi,control.get()))
            old=control.get()
            for sequence,event in [('<MouseWheel>',SimpleNamespace(delta=120)),('<Button-4>',SimpleNamespace(num=4)),('<Button-5>',SimpleNamespace(num=5))]:
                self.assertEqual(control.callbacks[sequence](event),'break')
                self.assertEqual(control.get(),old)
        self.assertEqual(self.field('Seitenrand (%)','Spinbox').callbacks['<MouseWheel>'](SimpleNamespace(delta=-120)),'break')

    def test_scrollbar_only_when_tab_content_overflows_and_reset_on_resize(self):
        self.open()
        notebook=next(x for x in self.widgets if x.kind=='Notebook')
        wheel=SimpleNamespace(delta=-120)
        for frame,_ in notebook.tabs:
            panel=next(x for x in frame.children if x.kind=='Widget')
            bar=next(x for x in frame.children if x.kind=='Scrollbar')
            body=panel.children[0]
            body.requested_height=300
            panel.callbacks['<Map>'](SimpleNamespace())
            self.assertEqual(panel.kw['scrollregion'],(0,0,960,540))
            self.assertFalse(bar.grid_options)
            self.assertEqual(panel.callbacks['<MouseWheel>'](wheel),'break')
            self.assertFalse(panel.scroll_calls)
            panel.viewport_height=200
            panel.callbacks['<Configure>'](SimpleNamespace(width=960,height=200))
            self.assertTrue(bar.grid_options)
            self.assertEqual(panel.kw['scrollregion'],(0,0,960,300))
            panel.callbacks['<MouseWheel>'](wheel)
            self.assertEqual(panel.scroll_calls,[(1,'units')])
            panel.viewport_height=540
            panel.scroll_position=.5
            panel.callbacks['<Configure>'](SimpleNamespace(width=960,height=540))
            self.assertFalse(bar.grid_options)
            self.assertEqual(panel.scroll_position,0)
            panel.callbacks['<MouseWheel>'](wheel)
            self.assertEqual(len(panel.scroll_calls),1)

    def test_typography_icon_buttons_select_and_save_by_scope(self):
        self.open()
        weight=self.field('Schriftstärke','FormatButton')
        align=self.field('Textausrichtung','OutputTabs')
        self.assertEqual(weight.kw['icon'],'format_bold')
        self.assertFalse(weight.active)
        self.assertEqual(align.kw['icons'],{'Links':'align_left','Mittig':'align_center','Rechts':'align_right'})
        for control in (weight,align):
            self.assertEqual(control.master.grid_options['sticky'],'w')
            self.assertEqual(control.callbacks['<MouseWheel>'](SimpleNamespace(delta=-120)),'break')
        self.assertEqual(self.field('Schriftart','Combobox').grid_options['sticky'],'ew')
        weight.invoke();self.assertTrue(weight.active);align.choose(0)
        self.switch('Ausgabe: Stage')
        self.assertTrue(weight.active);self.assertEqual(align.get(),'Links')
        align.choose(2)
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({'global':{'weight':'bold','align':'left'},'outputs':{'Stage':{'align':'right'}}},None)

    def test_tabs_numeric_defaults_and_dependent_controls(self):
        self.open()
        notebook=next(x for x in self.widgets if x.kind=='Notebook')
        self.assertEqual(notebook.kw['style'],'Workspace.TNotebook')
        self.assertFalse(any(x.kw.get('text') in ('ABLAUFPRÜFUNG','Hinweis bei mehr als') for x in self.widgets))
        self.assertEqual([x[1]['text'] for x in notebook.tabs],['Schrift','Titel','Nächste Folie','Erweitert'])
        self.assertEqual([self.size(label).get() for label in ('Minimale Liedtextgröße','Maximale Liedtextgröße','Titel-/Überschriftgröße','Schriftgröße','Größe der Angaben')],[24,48,16,20,14])
        self.assertEqual(sum(x.kind=='Label' and x.kw.get('text')=='Vorschautextfarbe' for x in self.widgets),1)
        self.assertIn('Design (Arial)',self.field('Schriftart','Combobox').kw['values'])
        self.assertIn('disabled',self.size('Größe der Angaben').state())
        check=next(x for x in self.widgets if x.kind=='Checkbutton' and x.kw['text']=='Vorschau der nächsten Folie anzeigen')
        check.kw['variable'].set(False)
        self.assertIn('disabled',self.size('Schriftgröße').state())
        check.kw['variable'].set(True)
        self.assertNotIn('disabled',self.size('Schriftgröße').state())
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({},None)

    def test_output_scope_and_preview_have_separate_selectors(self):
        self.open()
        tabs=[x for x in self.widgets if x.kind=='OutputTabs' and not x.kw.get('icons')]
        self.assertEqual(len(tabs),2)
        self.assertEqual(tabs[0].get(),'Standard · alle Ausgaben')
        self.assertEqual(tabs[1].get(),'Beamer')
        self.switch('Ausgabe: Stage')
        self.assertEqual(tabs[1].get(),'Stage')
        tabs[1].choose(tabs[1].kw['values'].index('Beamer'))
        self.assertEqual(tabs[0].get(),'Ausgabe: Stage')
        self.assertEqual(tabs[1].get(),'Beamer')

    def test_output_standard_reset_preserves_other_saved_fields(self):
        self.app.cfg={'song_settings':{'global':{'size':60},'outputs':{'Stage':{'size':0,'header_size':22,'next':{'size':35}}}}}
        self.open()
        self.assertEqual(self.size('Maximale Liedtextgröße').get(),60)
        self.switch('Ausgabe: Stage')
        self.assertEqual(self.size('Maximale Liedtextgröße').get(),48)
        self.assertEqual(self.size('Titel-/Überschriftgröße').get(),22)
        reset=next(x for x in self.size('Maximale Liedtextgröße').master.children if x.kind=='Button')
        reset.invoke()
        self.assertEqual(self.size('Maximale Liedtextgröße').get(),60)
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({'global':{'size':60},'outputs':{'Stage':{'header_size':22,'next':{'size':35}}}},None)

    def test_design_size_can_still_override_custom_parent_without_visible_zero(self):
        self.app.cfg={'song_settings':{'global':{'size':60},'outputs':{'Stage':{'size':72}}}}
        self.open();self.switch('Ausgabe: Stage')
        self.assertEqual(self.size('Maximale Liedtextgröße').get(),72)
        self.button('Designgröße (48 px)').invoke()
        self.assertEqual(self.size('Maximale Liedtextgröße').get(),48)
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({'global':{'size':60},'outputs':{'Stage':{'size':0}}},None)

    def test_invalid_zero_never_saved_and_cancel_keeps_settings(self):
        self.open()
        self.size('Maximale Liedtextgröße').set('0')
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_not_called()
        self.assertTrue(any(x.kind=='Label' and x.kw.get('textvariable') and '12 bis 120 px' in str(x.kw['textvariable'].get()) for x in self.widgets))
        self.button('Abbrechen').invoke()
        self.app.save_song_settings.assert_not_called()

    def test_font_range_edit_and_scope_preserves_preview_size(self):
        self.open()
        self.size('Minimale Liedtextgröße').set('30')
        self.size('Maximale Liedtextgröße').set('52')
        self.switch('Ausgabe: Stage')
        self.assertEqual(self.size('Minimale Liedtextgröße').get(),30)
        self.size('Schriftgröße').set('26')
        self.size('Maximale Liedtextgröße').set('40')
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({'global':{'size':52,'min_size':30},'outputs':{'Stage':{'size':40,'next':{'size':26}}}},None)

    def test_invalid_bounds_and_legacy_lower_size(self):
        self.open()
        self.size('Minimale Liedtextgröße').set('60')
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_not_called()
        self.size('Maximale Liedtextgröße').set('60')
        self.button('Speichern').invoke()
        self.app.save_song_settings.assert_called_once_with({'global':{'size':60,'min_size':60}},None)


if __name__=='__main__':unittest.main()
