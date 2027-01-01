import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from output_ownership import OutputOwnership, assigned_external_outputs, output_control
from native_powerpoint_ui import NativePowerPointUI


class OutputOwnershipTests(unittest.TestCase):
    def test_info_icon_has_a_small_unoutlined_dot(self):
        from workspace_style import draw_toolbar_icon,palette
        for mode in ('light','dark'):
            canvas=Mock();color=palette(mode)['ink']
            draw_toolbar_icon(canvas,'info',14,14,color)
            circle,dot=canvas.create_oval.call_args_list
            self.assertEqual(circle.kwargs['outline'],color)
            self.assertEqual(dot.kwargs,dict(fill=color,outline='',width=0))
            self.assertAlmostEqual(dot.args[2]-dot.args[0],1.8)
            self.assertAlmostEqual(dot.args[3]-dot.args[1],1.8)
            self.assertLessEqual(dot.args[2]-dot.args[0],canvas.create_line.call_args.kwargs['width']*1.4)

    def make(self):
        a=OutputOwnership();a.cfg={};a.r=Mock();a.r.state.return_value='normal'
        a.windows={n:(Mock(),Mock()) for n in ('Beamer','Stage')}
        for w,_ in a.windows.values():w.state.return_value='normal'
        a.native_session=None;a.stop_native=Mock(return_value=True)
        a.status=Mock();a.output_release_button=Mock();a.monitor_output='Beamer'
        a.live=Mock();a.live_name=Mock();a.output_clock_layout=Mock()
        return a

    def test_info_explains_controls_without_changing_output_state(self):
        from studio_ui import StudioUI
        from output_ownership import OUTPUT_CONTROL_HELP
        a=self.make()
        with patch('studio_ui.mb.showinfo') as info:
            StudioUI.output_control_info(a)
        info.assert_called_once_with('Ausgabesteuerung',OUTPUT_CONTROL_HELP,parent=a.r)
        self.assertIn('Übernehmen:',OUTPUT_CONTROL_HELP)
        self.assertIn('Freigeben:',OUTPUT_CONTROL_HELP)
        self.assertIn('Dein Ablauf bleibt',OUTPUT_CONTROL_HELP)
        self.assertFalse(a.outputs_released)
        a.stop_native.assert_not_called()
        for w,_ in a.windows.values():w.withdraw.assert_not_called()

    def test_only_unique_non_primary_assigned_outputs_open(self):
        profiles=[{'id':k} for k in ('Beamer','Stage','Other','Duplicate','Manual','Primary','Missing')]
        assignments={'Beamer':'a','Stage':'b','Other':'c','Duplicate':'c','Primary':'d','Missing':'notconnected'}
        screens=[{'id':k,'primary':k=='d'} for k in 'abcd']
        self.assertEqual(list(assigned_external_outputs(profiles,assignments,screens)),['Beamer','Stage'])
        self.assertEqual(output_control({}),dict(startup_open=True,startup_black=True,topmost=True,keep_minimized=True))
        self.assertFalse(output_control({'output_control':{'topmost':False}})['topmost'])

    def test_release_and_take_lifts_existing_outputs(self):
        a=self.make();a.external_output_screens=Mock(return_value={})
        a.release_outputs()
        self.assertTrue(a.outputs_released)
        for w,_ in a.windows.values():
            w.withdraw.assert_called_once();w.attributes.assert_called_with('-topmost',False)
            w.state.return_value='withdrawn'
        a.take_outputs()
        self.assertFalse(a.outputs_released)
        for w,_ in a.windows.values():
            w.deiconify.assert_called_once();w.attributes.assert_called_with('-topmost',True)
            w.lift.assert_called()
        a.output_release_button.set_enabled.assert_called_with(True)

    def test_minimize_keeps_or_hides_outputs(self):
        a=self.make();a.r.state.return_value='iconic'
        a.sync_output_visibility()
        for w,_ in a.windows.values():w.withdraw.assert_not_called()
        a.cfg={'output_control':{'keep_minimized':False}}
        a.sync_output_visibility()
        for w,_ in a.windows.values():
            w.withdraw.assert_called_once();w.state.return_value='withdrawn'
        a.r.state.return_value='normal';a.sync_output_visibility()
        for w,_ in a.windows.values():w.deiconify.assert_called_once()

    def test_native_target_is_not_covered_by_regular_ownership(self):
        a=self.make();a.native_session=Mock();a.native_target='Beamer'
        a.apply_output_control()
        a.windows['Beamer'][0].attributes.assert_not_called()
        a.windows['Stage'][0].attributes.assert_called_with('-topmost',True)
        a.stop_native.return_value=False
        a.release_outputs()
        self.assertFalse(a.outputs_released)
        a.stop_native.assert_called_with(a.release_outputs)

    def test_global_startup_off_ignores_legacy_clock_auto_open(self):
        a=self.make();a.windows={}
        a.cfg={'output_control':{'startup_open':False},'output_layouts':{'Beamer':{'enabled':True,'auto_open':True}}}
        a.external_output_screens=Mock(return_value={'Beamer':{'id':'one'}})
        a.window=Mock()
        a.open_startup_clock_outputs=Mock()
        a.open_startup_outputs()
        a.external_output_screens.assert_not_called()
        a.window.assert_not_called()
        a.open_startup_clock_outputs.assert_not_called()
        self.assertEqual(a.windows,{})

    def test_startup_black_does_not_restore_old_content(self):
        from output_layouts import clock_layout
        a=self.make();a.windows={};a.external_output_screens=Mock(return_value={'Beamer':{'id':'one'},'Stage':{'id':'two'}})
        clocks={'Beamer':clock_layout({'enabled':True,'x':.42,'size':48}), 'Stage':clock_layout({'enabled':False})}
        a.output_clock_layout.side_effect=clocks.__getitem__
        def open_window(key,screen,checked=False):
            a.windows[key]=(Mock(),Mock());return a.windows[key]
        a.window=Mock(side_effect=open_window)
        a.open_startup_outputs()
        self.assertEqual(a.window.call_count,2)
        a.window.assert_any_call('Beamer',{'id':'one'},checked=True)
        a.window.assert_any_call('Stage',{'id':'two'},checked=True)
        for key,(window,view) in a.windows.items():
            view.set_output_clock.assert_called_once_with(clocks[key])
            view.clear.assert_called_once()
            window.lift.assert_called_once()
        a.live.set_output_clock.assert_called_once_with(clocks['Beamer'])
        a.live.clear.assert_called_once()
        a.live_name.set.assert_called_once_with('Schwarz')


class NativeCurtainTests(unittest.TestCase):
    def test_curtain_holds_until_verified_position_and_handle(self):
        a=NativePowerPointUI();a.native_curtain=True;a.native_target='Beamer'
        window=Mock();a.windows={'Beamer':(window,Mock())}
        session=SimpleNamespace(platform='win32',bounds=(0,0,1920,1080),
            placement_warning=True,placement_attempted=False,window_handle=123)
        with patch('windows_powerpoint.reveal_window',return_value=True) as reveal:
            self.assertFalse(a.native_reveal_output(session))
            window.withdraw.assert_not_called();reveal.assert_not_called()
            session.placement_warning=False;session.placement_attempted=True
            reveal.return_value=False
            self.assertFalse(a.native_reveal_output(session))
            window.withdraw.assert_not_called()
            reveal.return_value=True
            self.assertTrue(a.native_reveal_output(session))
            self.assertFalse(a.native_curtain)
            window.withdraw.assert_called_once()
            self.assertTrue(a.native_reveal_output(session))
            window.withdraw.assert_called_once()
