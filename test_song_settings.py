"""Song settings: inheritance, rendering payloads, preview/live isolation."""
import copy
import json
import unittest
from unittest.mock import Mock, patch
from song_settings import (song_patch, song_settings, resolve_song_style, set_scope,
                           song_payload, without_next_slide, style_diff, multiple_song_styles,
                           overlay_text_color,set_section_scope,scope_patch,
                           PIXEL_SIZE_FIELDS,dialog_pixel_value,dialog_scope_patch)
from output_layouts import next_slide_text
from output_profiles import load_outputs
from app import App

SLIDES=[('Vers 1','Erste Zeile\nZweite Zeile'),('Refrain','Nächste Zeile\nWeiter'),('Vers 2','Zum Schluss')]
ROW={'kind':'song','title':'Ablauftitel','song':{'metadata':{'Title':'Liedtitel','Author':'Autor','Composer':'Komponist','CCLI':'1234','Copyright':'Beispiel'},'sections':[{'label':'Vers 1','text':'Erste Zeile\nZweite Zeile'}],'order':['Vers 1']}}

def payload(cfg=None,row=None,n='Beamer',i=0,override='Standard'):
    h,b=SLIDES[i]
    return song_payload(cfg or {},row or ROW,SLIDES,i,h,b,'#122A35','#FFFFFF',n,n=='Stage',override,'Arial',48)

class SongSettingsTests(unittest.TestCase):
    def test_legacy_defaults_and_last_slide(self):
        cfg={'next_slide_layout':{'size':32,'enabled':True}}
        self.assertEqual(payload(cfg,n='Beamer')[0],'')
        self.assertEqual(payload(cfg,n='Stage')[0],'Vers 1')
        self.assertEqual(payload(cfg,n='Stage')[5],48)
        self.assertEqual(payload(cfg,n='Stage')[-1]['layout']['size'],32)
        self.assertNotIn('song_style',payload(cfg)[-1])
        self.assertEqual(next_slide_text(payload(cfg,i=2)[-1]),'')
        self.assertEqual(len(payload(cfg,i=2)[-1]['song_fit_group']),len(SLIDES))

    def test_sparse_scope_validation_and_roundtrip(self):
        raw={'global':{'size':999,'align':'left','fit':False,'header_size':'bad','font':'',
                       'next':{'x':2,'y':'nan','size':4,'color':'bad','enabled':False}},
             'outputs':{'stable-id':{'size':0,'weight':'bold','line_spacing':42,'margin':7.5},'empty':{},'bad':123}}
        value=song_settings(raw)
        self.assertEqual(value,json.loads(json.dumps(value)))
        self.assertEqual(value['global'],{'size':120,'align':'left','fit':False,'font':'','next':{'x':1,'size':12,'enabled':False}})
        self.assertEqual(value['outputs']['stable-id'],{'size':0,'weight':'bold','line_spacing':100,'margin':7.5})
        self.assertNotIn('empty',value['outputs'])
        self.assertEqual(song_patch({'shadow':'yes','size':True,'section':[]}),{})

    def test_precedence_and_stable_output_id(self):
        cfg={'song_settings':{'global':{'size':56,'next':{'size':25}},'outputs':{'Stage':{'size':70,'next':{'enabled':False}}}}}
        row=copy.deepcopy(ROW);row['song_settings']={'global':{'size':58},'outputs':{'Stage':{'header_size':26,'size':64,'next':{'full_text':True}}}}
        self.assertEqual(resolve_song_style(cfg,row,'Beamer')['size'],58)
        stage=resolve_song_style(cfg,row,'Stage')
        self.assertEqual((stage['size'],stage['header_size']),(64,26))
        self.assertEqual((stage['next']['size'],stage['next']['enabled']),(25,False))
        self.assertNotIn('full_text',stage['next'])
        # Editable output name has no bearing on the stable ID.
        self.assertTrue(multiple_song_styles(cfg,row,[{'id':'Beamer','name':'Gemeindesaal'},{'id':'Stage','name':'Bühne'}]))
        self.assertEqual(resolve_song_style(cfg,{},'Stage')['size'],70)

    def test_reset_scope_and_sparse_diff(self):
        cfg={'song_settings':{'global':{'size':55},'outputs':{'Stage':{'next':{'enabled':False}}}}}
        parent=resolve_song_style(cfg,{},None)
        values=copy.deepcopy(parent);values['next']['enabled']=False
        self.assertEqual(style_diff(values,parent),{'next':{'enabled':False}})
        data=set_scope(cfg['song_settings'],'Stage',{})
        self.assertEqual(data,{'global':{'size':55}})
        self.assertEqual(resolve_song_style(dict(cfg,song_settings=data),{},'Stage')['size'],55)
        self.assertNotEqual(data,cfg['song_settings'])

    def test_dialog_font_sizes_are_visible_pixels_without_changing_inheritance(self):
        for design in (48,62):
            parent=resolve_song_style({}, {})
            self.assertEqual([dialog_pixel_value(parent,key,design) for key in PIXEL_SIZE_FIELDS],
                             [design,24,16,20,14])
            values=copy.deepcopy(parent);values['size']=design
            self.assertEqual(dialog_scope_patch({},values,parent,set()),{})
            # Opening and saving a zero from an older version leaves the
            # renderer's design fallback dynamic.
            existing={'size':0,'header_size':16,'next':{'size':20,'enabled':True}}
            values['weight']='bold'
            result=dialog_scope_patch(existing,values,parent,{'weight'})
            self.assertEqual(result,{**existing,'weight':'bold'})
            self.assertEqual(existing['size'],0)
            self.assertEqual(song_payload({'song_settings':{'global':result}},ROW,SLIDES,0,*SLIDES[0],
                             '#000000','#FFFFFF','Beamer',False,'Standard','Arial',design+5)[5],design+5)

    def test_dialog_individual_pixel_reset_and_inherited_values(self):
        cfg={'song_settings':{'global':{'size':60,'header_size':22,'next':{'size':28}},
                              'outputs':{'Stage':{'size':0,'header_size':22,'next':{'size':35,'color':'#FFEEDD'}}}}}
        previous=scope_patch(cfg['song_settings'],'Stage')
        parent=resolve_song_style({'song_settings':set_scope(cfg['song_settings'],'Stage',{})},{},'Stage')
        actual=resolve_song_style(cfg,{},'Stage')
        self.assertEqual(dialog_pixel_value(actual,'size',48),48)
        self.assertEqual(dialog_pixel_value(parent,'size',48),60)
        values=copy.deepcopy(actual);values['size']=48
        self.assertEqual(dialog_scope_patch(previous,values,parent,set()),previous)
        # Custom value equal to the parent is intentional and stays fixed.
        values['size']=60
        self.assertEqual(dialog_scope_patch(previous,values,parent,{'size'})['size'],60)
        # Standard button removes only that field.
        values['next']['size']=28
        revised=dialog_scope_patch(previous,values,parent,{'size','next.size'},{'size','next.size'})
        self.assertEqual(revised,{'header_size':22,'next':{'color':'#FFEEDD'}})
        new_cfg={'song_settings':set_scope(cfg['song_settings'],'Stage',revised)}
        self.assertEqual(resolve_song_style(new_cfg,{},'Stage')['size'],60)
        self.assertEqual(resolve_song_style(new_cfg,{},'Stage')['next']['size'],28)
        self.assertEqual(resolve_song_style(new_cfg,{},'Beamer')['size'],60)

    def test_dialog_preserves_untouched_output_and_advanced_values(self):
        parent=resolve_song_style({}, {})
        previous={'size':0,'margin':8.5,'uniform_size':True,
                  'section':'inherit','next':{'x':.5,'size':20,'background_color':'#263F4B'}}
        values=copy.deepcopy(parent);values['size']=48;values['next']['x']=.61
        result=dialog_scope_patch(previous,values,parent,{'next.x'})
        self.assertEqual(result,{**previous,'next':{**previous['next'],'x':.61}})
        # Changing a non-pixel field back to the inherited setting removes it.
        values['next']['x']=.5
        result=dialog_scope_patch(result,values,parent,{'next.x'})
        self.assertEqual(result,{**previous,'next':{'size':20,'background_color':'#263F4B'}})

    def test_separate_title_section_and_credit_visibility(self):
        cfg={'song_settings':{'global':{'title':'first','section':'on','header_size':30,'credits':'last','credit_size':18}}}
        self.assertEqual(payload(cfg)[0],'Liedtitel · Vers 1')
        self.assertEqual(payload(cfg,i=1)[0],'Refrain')
        self.assertEqual(payload(cfg,override='Aus')[0],'Liedtitel · Vers 1') # explicit settings beat legacy heading flags
        self.assertNotIn('credit_text',payload(cfg)[-1]['song_style'])
        final=payload(cfg,i=2)[-1]
        self.assertIn('CCLI: 1234',final['song_style']['credit_text'])
        self.assertIn('Text: Autor',final['song_style']['credit_text'])
        self.assertEqual(next_slide_text(final),'')
        self.assertEqual(final['song_style']['credit_size'],18)

    def test_independent_explicit_headings_and_legacy_fallback(self):
        raw={'global':{'size':62},'outputs':{'Stage':{'next':{'enabled':True}}}}
        raw=set_section_scope(raw,'Beamer','on')
        raw=set_section_scope(raw,'Stage','off')
        self.assertEqual(scope_patch(raw,'Stage'),{'next':{'enabled':True},'section':'off'})
        cfg={'song_settings':raw}
        # Older imported plans may still carry an explicit heading flag.
        for legacy in ('Ein','Aus','Standard'):
            self.assertEqual(payload(cfg,n='Beamer',override=legacy)[0],'Vers 1')
            self.assertEqual(payload(cfg,n='Stage',override=legacy)[0],'')
        raw=set_section_scope(raw,None,'on')
        self.assertEqual(payload({'song_settings':raw},n='Stage')[0],'')
        self.assertEqual(payload({'song_settings':raw},n='Zusatz')[0],'Vers 1')
        raw=set_section_scope(raw,'Stage',None)
        self.assertEqual(payload({'song_settings':raw},n='Stage',override='Aus')[0],'Vers 1')
        self.assertEqual(scope_patch(raw,'Stage'),{'next':{'enabled':True}})
        raw=set_section_scope(raw,None,None)
        self.assertEqual(payload({'song_settings':raw},n='Stage',override='Aus')[0],'')
        self.assertEqual(payload({'song_settings':raw},n='Stage')[0],'Vers 1')
        # Per-song changes remain independent and override app-wide settings.
        row=copy.deepcopy(ROW)
        row['song_settings']=set_section_scope({},'Beamer','off')
        self.assertEqual(payload(cfg,row,n='Beamer',override='Ein')[0],'')
        self.assertEqual(payload(cfg,row,n='Stage')[0],'')
        self.assertEqual(raw['global']['size'],62)

    def test_heading_selection_drives_real_live_and_preview_routing(self):
        from test_song_routing_integration import SongRoutingTests
        app=SongRoutingTests().make_app()
        app.output_profiles=load_outputs({});app.targets={p['id']:Mock() for p in app.output_profiles}
        app.cfg['song_settings']={'outputs':{'Beamer':{'section':'on'},'Stage':{'section':'off'}}}
        row=copy.deepcopy(ROW);app.rows=[row];app.idx.return_value=0
        app.parts.curselection.return_value=(0,);app.monitor_output='Beamer'
        app.colors.return_value=('#000000','#FFFFFF');app.row_outputs.return_value=['Beamer','Stage']
        app.override.get.return_value='Aus'
        views={n:Mock() for n in ('Beamer','Stage')}
        def display(key,primary,others,paint):
            for n in views:paint(views[n],n)
        app.show_monitor_choices.side_effect=display
        App.preview_slide(app)
        App.go_song(app,row,*app.slides[0],0,['Beamer','Stage'],'#000000','#FFFFFF')
        for n,expected in [('Beamer','Vers 1'),('Stage','')]:
            self.assertEqual(views[n].text_slide.call_args.args[0],expected)
            self.assertEqual(app.windows[n][1].text_slide.call_args.args[0],expected)
        app.cfg['song_settings']={'outputs':{'Beamer':{'section':'off'},'Stage':{'section':'on'}}}
        app.override.get.return_value='Ein';app.parts.curselection.return_value=(1,)
        App.preview_slide(app)
        App.go_song(app,row,*app.slides[1],1,['Beamer','Stage'],'#000000','#FFFFFF')
        for n,expected in [('Beamer',''),('Stage','Vers 2')]:
            self.assertEqual(views[n].text_slide.call_args.args[0],expected)
            self.assertEqual(app.windows[n][1].text_slide.call_args.args[0],expected)

    def test_next_slide_per_output_and_combination_without_next(self):
        cfg={'song_settings':{'global':{'weight':'bold','next':{'enabled':False}},'outputs':{'Stage':{'next':{'enabled':True,'full_text':True,'size':29}}}}}
        a=payload(cfg,n='Beamer');b=payload(cfg,n='Stage')
        self.assertEqual(next_slide_text(a[-1]),'')
        self.assertEqual(next_slide_text(b[-1]),'Nächste Zeile')
        self.assertEqual(b[-1]['layout']['size'],29)
        self.assertEqual(next_slide_text(without_next_slide(b)[-1]),'')
        self.assertEqual(without_next_slide(b)[-1]['song_style']['weight'],'bold')
        self.assertEqual(b[-1]['song_style']['weight'],'bold')

    def test_independent_lyric_and_preview_text_colors(self):
        cfg={'song_settings':{'global':{'text_color':'#F5F5F5','next':{'color':'#AACC44'}},
                              'outputs':{'Stage':{'next':{'color':'#FFCC00'}}}}}
        beamer=payload(cfg);stage=payload(cfg,n='Stage')
        self.assertEqual((beamer[3],beamer[-1]['layout']['color']),('#F5F5F5','#AACC44'))
        self.assertEqual((stage[3],stage[-1]['layout']['color']),('#F5F5F5','#FFCC00'))
        self.assertNotIn('song_style',stage[-1]) # a color-only edit must not change typography
        row=copy.deepcopy(ROW)
        row['song_settings']={'outputs':{'Stage':{'text_color':'#55EEAA'}}}
        customized=payload(cfg,row,'Stage')
        self.assertEqual((customized[3],customized[-1]['layout']['color']),('#55EEAA','#FFCC00'))
        self.assertEqual(overlay_text_color(customized),'#55EEAA')
        self.assertEqual(overlay_text_color(without_next_slide(customized)),'#55EEAA')
        self.assertEqual(next_slide_text(without_next_slide(customized)[-1]),'')
        final=payload(cfg,row,'Stage',2)
        self.assertEqual(final[3],'#55EEAA')
        self.assertEqual(overlay_text_color(final),'#55EEAA')
        self.assertEqual(next_slide_text(final[-1]),'')
        row['song_settings']['outputs']['Stage']['text_color']=''
        default=payload(cfg,row,'Stage')
        self.assertEqual((default[3],default[-1]['layout']['color']),('#FFFFFF','#FFCC00'))
        self.assertEqual(overlay_text_color(default),'#FFFFFF')
        self.assertEqual(song_patch({'text_color':'invalid','next':{'color':'#FFCC00'}}),{'next':{'color':'#FFCC00'}})
        self.assertEqual(song_patch({'text_color':''}),{'text_color':''})

    def test_directed_output_keeps_explicit_colors(self):
        cfg={'song_settings':{'global':{'text_color':'#FFFFAA','next':{'color':'#AAFFBB'}}}}
        p=payload(cfg)
        view=Mock()
        App.paint_song_output(Mock(),view,'both',None,p)
        self.assertEqual(view.directed_slide.call_args.args[1],p)
        legacy=payload()
        App.paint_song_output(Mock(),view,'both',None,(*legacy[:3],'#123456',*legacy[4:]))
        self.assertEqual(view.directed_slide.call_args.args[1][3],'#FFFFFF')

    def test_draft_does_not_mutate_live_payload(self):
        cfg={'song_settings':{'global':{'title':'always','size':60,'next':{'size':24}}}}
        live=payload(cfg);snapshot=copy.deepcopy(live)
        cfg['song_settings']['global']['size']=72;cfg['song_settings']['global']['next']['size']=40
        self.assertEqual(live,snapshot)
        self.assertNotEqual(payload(cfg),snapshot)

    def test_app_save_updates_preview_only_and_persists_per_song(self):
        a=Mock();a.cfg={};a.rows=[copy.deepcopy(ROW)]
        r=a.rows[0];r['image_direction']={'0':'before.png'}
        App.save_song_settings(a,{'global':{'size':62}},None)
        a.prefs.assert_called_once();a.parts.schedule.assert_called_once();a.preview_slide.assert_called_once()
        a.go.assert_not_called();a.black.assert_not_called();a.windows.assert_not_called()
        App.save_song_settings(a,{'outputs':{'Stage':{'size':75}}},r)
        a.record_undo.assert_called_once();a.autosave.assert_called_once()
        self.assertEqual(r['image_direction'],{'0':'before.png'})
        self.assertEqual(r['song_settings'],{'outputs':{'Stage':{'size':75}}})
        App.save_song_settings(a,{},r);self.assertNotIn('song_settings',r)

    def test_app_save_rolls_back_on_settings_write_failure(self):
        a=Mock();a.cfg={'song_settings':{'global':{'size':53}}};a.prefs.side_effect=OSError('Voll')
        with self.assertRaises(OSError):App.save_song_settings(a,{'global':{'size':72}})
        self.assertEqual(a.cfg['song_settings'],{'global':{'size':53}})
        a.preview_slide.assert_not_called()

    def test_retired_line_warning_is_ignored_in_old_settings(self):
        cfg={'song_settings':{'global':{'line_warning':2,'size':48},
                              'outputs':{'Stage':{'line_warning':1}}}}
        row=copy.deepcopy(ROW);row['image_direction']={'1':'path'}
        row['song_settings']={'global':{'line_warning':3},'outputs':{'Beamer':{'line_warning':4}}}
        before=copy.deepcopy(row)
        self.assertEqual(song_settings(cfg['song_settings']),{'global':{'size':48}})
        self.assertEqual(song_settings(row['song_settings']),{})
        self.assertNotIn('line_warning',resolve_song_style(cfg,row,'Stage'))
        self.assertEqual(payload(cfg,row),payload({'song_settings':{'global':{'size':48}}},row))
        self.assertFalse(multiple_song_styles(cfg,row,load_outputs({})))
        self.assertEqual(row,before)

    def test_native_canvas_with_alignment_header_credits_and_effects(self):
        import tkinter as tk
        from gui_test_tools import mapped_surface
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            surface=mapped_surface(root)
            cfg={'song_settings':{'global':{'title':'always','section':'on','align':'left','weight':'bold','header_size':24,
                                           'size':52,'shadow':True,'outline':True,'credits':'always','credit_size':12,
                                           'text_color':'#FFEEDD','next':{'color':'#AACC44'}}}}
            p=payload(cfg)
            surface.text_slide(*p);root.update()
            self.assertTrue(surface.find_withtag('song-credits'))
            self.assertTrue(surface.find_withtag('song-text-effect'))
            self.assertTrue(surface.find_withtag('next-slide-preview'))
            body=next(it for it in surface.find_all() if surface.type(it)=='text' and surface.itemcget(it,'text')=='Erste Zeile' and 'song-text-effect' not in surface.gettags(it))
            self.assertEqual(surface.itemcget(body,'anchor'),'w')
            self.assertEqual(surface.itemcget(body,'fill'),'#FFEEDD')
            next_text=[it for it in surface.find_withtag('next-slide-preview') if surface.type(it)=='text']
            self.assertTrue(next_text)
            self.assertEqual([surface.itemcget(it,'text') for it in next_text],['Nächste Zeile'])
            self.assertTrue(all(surface.itemcget(it,'fill')=='#AACC44' for it in next_text))
            font=tk.font.nametofont(surface.itemcget(body,'font'),root=root)
            self.assertEqual(font.cget('weight'),'bold')
            surface.text_slide(*payload(cfg,i=2));root.update()
            self.assertFalse(surface.find_withtag('next-slide-preview'))
        finally:root.destroy()

    def test_native_settings_dialog_scopes_cancel_and_save(self):
        import tkinter as tk
        from tkinter import ttk
        from song_settings_dialog import open_song_settings_dialog
        from workspace_style import palette
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        try:
            a=Mock();a.r=root;a.cfg={};a.ui_palette=palette('light');a.output_profiles=load_outputs({});a.monitor_output='Beamer';a.headers={}
            a.font.get.return_value='Arial';a.size.get.return_value=48;a.bg.get.return_value='#122A35';a.fg.get.return_value='#FFFFFF'
            a.output_format_size.return_value=(960,540);a.output_clock_layout.return_value={'enabled':False}
            windows=[]
            def dialog(*args,**kwargs):
                w=tk.Toplevel(root);w.geometry('980x720');windows.append(w);return w
            a.dialog_window.side_effect=dialog;a.guarded.side_effect=lambda fn:fn()
            def walk(parent):
                for child in parent.winfo_children():yield child;yield from walk(child)
            def button(w,label):return next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')==label)
            def combo(w,option):return next(x for x in walk(w) if isinstance(x,ttk.Combobox) and option in x.cget('values'))
            def header_choice(w,label):
                box=next(x for x in walk(w) if isinstance(x,ttk.LabelFrame) and x.cget('text')=='Überschrift (Vers / Refrain)')
                item=next(x for x in box.winfo_children() if isinstance(x,ttk.Label) and x.cget('text')==label)
                return next(x for x in box.grid_slaves(row=item.grid_info()['row'],column=1) if isinstance(x,ttk.Combobox))
            def tab(w,name):
                notebook=next(x for x in walk(w) if isinstance(x,ttk.Notebook))
                notebook.select(next(t for t in notebook.tabs() if notebook.tab(t,'text')==name));root.update()
            def set_header(w,label,value):
                tab(w,'Titel')
                control=header_choice(w,label);control.set(value)
                control.event_generate('<<ComboboxSelected>>');root.update()
            open_song_settings_dialog(a);w=windows[-1];root.update()
            tab(w,'Titel');title=combo(w,'Jede Folie');title.set('Jede Folie');root.update()
            from workspace_style import OutputTabs
            scope=next(x for x in walk(w) if isinstance(x,OutputTabs) and any(value=='Ausgabe: Stage' for value,_ in x.options))
            scope.choose(next(i for i,(value,_) in enumerate(scope.options) if value=='Ausgabe: Stage'));root.update()
            def preview_has_section():
                surface=next(x for x in walk(w) if isinstance(x,tk.Canvas) and not isinstance(x,OutputTabs))
                return any('VERS 1' in surface.itemcget(i,'text') for i in surface.find_all() if surface.type(i)=='text')
            set_header(w,'Stage','Aus')
            self.assertFalse(preview_has_section())
            set_header(w,'Beamer','Ein')
            self.assertTrue(preview_has_section())
            button(w,'Speichern').invoke();root.update()
            result=a.save_song_settings.call_args.args[0]
            self.assertEqual(result,{'global':{'title':'always'},'outputs':{'Stage':{'section':'off'},'Beamer':{'section':'on'}}})
            a.cfg={'song_settings':result}
            open_song_settings_dialog(a);w=windows[-1];root.update()
            self.assertEqual(header_choice(w,'Stage').get(),'Aus')
            self.assertEqual(header_choice(w,'Beamer').get(),'Ein')
            set_header(w,'Alle Ausgaben (Standard)','Ein')
            set_header(w,'Stage','Standard übernehmen')
            button(w,'Speichern').invoke();root.update()
            self.assertEqual(a.save_song_settings.call_args.args[0],{'global':{'title':'always','section':'on'},'outputs':{'Beamer':{'section':'on'}}})
            a.cfg={}
            open_song_settings_dialog(a);w=windows[-1];root.update()
            combo(w,'Jede Folie').set('Erste Folie');set_header(w,'Beamer','Aus');button(w,'Abbrechen').invoke();root.update()
            self.assertEqual(a.save_song_settings.call_count,2)
            open_song_settings_dialog(a);w=windows[-1];root.update()
            def color_button(label):
                widget=next(x for x in walk(w) if isinstance(x,ttk.Label) and x.cget('text')==label)
                frame=widget.master.grid_slaves(row=widget.grid_info()['row'],column=1)[0]
                return next(x for x in frame.winfo_children() if isinstance(x,ttk.Button))
            with patch('song_settings_dialog.colorchooser.askcolor',return_value=((255,238,221),'#FFEEDD')):
                color_button('Liedtextfarbe').invoke()
            tab(w,'Nächste Folie')
            with patch('song_settings_dialog.colorchooser.askcolor',return_value=((170,204,68),'#AACC44')):
                color_button('Vorschautextfarbe').invoke()
            root.update()
            self.assertEqual(sum(isinstance(x,ttk.Label) and x.cget('text')=='Vorschautextfarbe' for x in walk(w)),1)
            other=color_button('Vorschautextfarbe')
            self.assertEqual(w.getvar(other.cget('textvariable')),'#AACC44')
            button(w,'Speichern').invoke();root.update()
            self.assertEqual(a.save_song_settings.call_args.args[0],
                             {'global':{'text_color':'#FFEEDD','next':{'color':'#AACC44'}}})
            # The next-slide controls expose one clear visibility toggle,
            # never a choice between first line and full text.
            a.cfg={'song_settings':{'global':{'next':{'full_text':True}}}}
            open_song_settings_dialog(a,tab='next');w=windows[-1];root.update()
            toggles=[x for x in walk(w) if isinstance(x,ttk.Checkbutton) and x.cget('text')=='Vorschau der nächsten Folie anzeigen']
            self.assertEqual(len(toggles),1)
            self.assertFalse(any(isinstance(x,ttk.Combobox) and 'Ganze Folie' in x.cget('values') for x in walk(w)))
            canvas=next(x for x in walk(w) if isinstance(x,tk.Canvas) and x.find_withtag('next-slide-preview'))
            def preview_text():
                return [canvas.itemcget(i,'text') for i in canvas.find_withtag('next-slide-preview') if canvas.type(i)=='text']
            self.assertEqual(preview_text(),['Nächste Textzeile'])
            toggles[0].invoke();root.update()
            self.assertEqual(preview_text(),[])
            toggles[0].invoke();root.update()
            self.assertEqual(preview_text(),['Nächste Textzeile'])
            toggles[0].invoke();root.update()
            button(w,'Speichern').invoke();root.update()
            self.assertEqual(a.save_song_settings.call_args.args[0],{'global':{'next':{'enabled':False}}})
        finally:root.destroy()

if __name__=='__main__':unittest.main()
