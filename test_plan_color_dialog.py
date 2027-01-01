"""Operator palette preferences and dialog draft behaviour."""
import copy
import unittest
from unittest.mock import Mock,patch
from workspace_style import (palette,plan_color_settings,plan_row_colors,heading_colors,
                             plan_color_sample)
from plan_color_dialog import save_plan_colors,open_plan_color_dialog

class PlanColorTests(unittest.TestCase):
    def test_per_mode_colors_aliases_and_readable_text(self):
        raw={'light':{'song':'#000000','presentation':'#ffffff','media':'#334455',
                      'heading':'#123456','section_heading':'#889900',
                      'event_attachments_heading':'#224466','combination':'#ffeeff',
                      'unknown':'#111111','note':'invalid'},
             'dark':{'song':'#FFFFFF','note':'#010203'},'other':{'image':'#222222'}}
        cleaned=plan_color_settings(raw)
        self.assertNotIn('unknown',cleaned['light'])
        self.assertNotIn('note',cleaned['light'])
        self.assertNotIn('other',cleaned)
        light=palette('light',raw);dark=palette('dark',raw)
        self.assertEqual(plan_row_colors(light,'song')[:2],('#000000','#FFFFFF'))
        self.assertEqual(plan_row_colors(dark,'song')[:2],('#FFFFFF','#000000'))
        self.assertEqual(plan_row_colors(light,'native_presentation'),plan_row_colors(light,'presentation'))
        self.assertNotEqual(plan_row_colors(light,'song',True)[0],'#000000')
        self.assertEqual(plan_row_colors(light,'song',True)[3],light['accent'])
        self.assertEqual(plan_row_colors(light,'song',error=True)[0],light['danger'])
        self.assertEqual(plan_row_colors(light,'media')[0],'#334455')
        self.assertEqual(plan_row_colors(dark,'note')[0],'#010203')
        self.assertEqual(light['combo'], '#FFEEFF')
        self.assertNotEqual(plan_row_colors(light,'image'),plan_row_colors(light,'song'))
        heading={'kind':'heading','heading_bg':'#AABBCC','heading_fg':'#000000','project':True}
        original=copy.deepcopy(heading)
        self.assertEqual(heading_colors(light,heading)[0],'#123456')
        self.assertEqual(heading_colors(dark,heading)[0],'#AABBCC')
        self.assertEqual(heading,original)
        self.assertEqual(heading_colors(light,{'kind':'heading','churchtools_section':True})[0],'#889900')
        self.assertEqual(heading_colors(light,{'kind':'heading','churchtools_attachment_group':True})[0],'#224466')

    def test_reset_restores_defaults_and_save_only_redraws_plan(self):
        app=Mock();app.appearance='light'
        app.cfg={'plan_color_overrides':{'light':{'song':'#000000'},'dark':{'image':'#222222'}},'other':1}
        app.ui_palette=palette('light',app.cfg['plan_color_overrides'])
        ref=app.ui_palette
        save_plan_colors(app,{'dark':{'image':'#222222'}})
        self.assertIs(app.ui_palette,ref)
        self.assertEqual(plan_row_colors(ref,'song'),plan_row_colors(palette('light'),'song'))
        self.assertEqual(app.cfg['plan_color_overrides'],{'dark':{'image':'#222222'}})
        self.assertEqual(app.cfg['other'],1)
        app.list.schedule.assert_called_once();app.prefs.assert_called_once()
        app.autosave.assert_not_called();app.go.assert_not_called();app.refresh.assert_not_called()
        previous=copy.deepcopy(app.cfg);colors=copy.deepcopy(ref)
        app.prefs.side_effect=OSError('Voll')
        with self.assertRaises(OSError):save_plan_colors(app,{})
        self.assertEqual(app.cfg,previous)
        self.assertEqual(ref,colors)

    def test_dialog_pick_switch_reset_cancel_and_save(self):
        widgets=[]
        class Var:
            def __init__(self,*args,value='',**kwargs):self.value=value
            def get(self):return self.value
            def set(self,value):self.value=value
        def widget(*args,**kwargs):
            item=Mock();item.options=kwargs
            item.configure.side_effect=lambda **kw:item.options.update(kw)
            widgets.append(item);return item
        def switch(parent,var,options,command,p):
            result=widget(source=True)
            def choose(index):
                var.set(options[index]);command()
            result.choose=choose
            return result
        app=Mock();app.cfg={};app.appearance='light';app.ui_palette=palette('light')
        w=app.dialog_window.return_value;w.winfo_screenwidth.return_value=1440;w.winfo_screenheight.return_value=900
        app.guarded.side_effect=lambda fn:fn()
        def button(text):return next(x for x in widgets if x.options.get('text')==text)
        with patch.multiple('plan_color_dialog.tk',Label=widget,StringVar=Var),patch.multiple('plan_color_dialog.ttk',Frame=widget,Label=widget,Button=widget),patch('plan_color_dialog.SourceSwitch',side_effect=switch),patch('plan_color_dialog.colorchooser.askcolor',return_value=(None,'#112233')):
            open_plan_color_dialog(app)
            choose=button('Farbe …').options['command']
            toggle=next(x for x in widgets if x.options.get('source'))
            sample=button('Lieder')
            default=plan_color_sample(palette('light'),'song')[0]
            self.assertEqual(sample.options['bg'],default)
            choose();self.assertEqual(sample.options['bg'],'#112233')
            self.assertEqual(app.cfg,{})
            toggle.choose(1);choose()
            toggle.choose(0);button('Standardfarben zurücksetzen').options['command']()
            self.assertEqual(sample.options['bg'],default)
            toggle.choose(1);self.assertEqual(sample.options['bg'],'#112233')
            button('Speichern').options['command']()
            self.assertEqual(app.cfg['plan_color_overrides'],{'dark':{'song':'#112233'}})
            widgets.clear();open_plan_color_dialog(app)
            button('Farbe …').options['command']()
            button('Abbrechen').options['command']()
            self.assertEqual(app.cfg['plan_color_overrides'],{'dark':{'song':'#112233'}})
            app.prefs.assert_called_once()

if __name__=='__main__':unittest.main()
