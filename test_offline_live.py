"""Single-click live stays independent of physical display availability."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from app import App
from slide_browser import SlideBrowser
from studio_ui import SlideSurface
import test_song_routing_integration


def memory_surface():
    view=SimpleNamespace(mode='text',payload=('', '', '#000000','#FFFFFF','Arial',48,'song',''),
        rich_runs=None,original=None,output_clock=None,draw=Mock(),set_output_size=Mock(),cancel_clock=Mock())
    view.set_output_clock=lambda layout:setattr(view,'output_clock',layout)
    view.text_slide=lambda *args,**kw:SlideSurface.text_slide(view,*args,**kw)
    view.image_slide=lambda image:SlideSurface.image_slide(view,image)
    return view


class OfflineLiveTests(unittest.TestCase):
    def make_app(self):
        a=test_song_routing_integration.SongRoutingTests().make_app()
        a.close_pending=False;a.outputs_released=False;a.native_session=None
        a.cfg.update(single_click_live=True,display_assignments={'Beamer':'projector','Stage':'stage'})
        a.monitor_output='Beamer';a.output_name.side_effect=lambda n:n
        a.output_screens=lambda active,**kw:App.output_screens(a,active,**kw)
        a.output_format_size.return_value=(1920,1080)
        a.output_clock_layout.return_value=None
        a.live=memory_surface()
        a.go_song=lambda *args:App.go_song(a,*args)
        a.sync_song_live_monitors=lambda *args:App.sync_song_live_monitors(a,*args)
        a.copy_song_surface=lambda *args:App.copy_song_surface(*args)
        a.same_live_content.return_value=True
        a.show_monitor_choices.side_effect=lambda key,primary,others,paint:paint(a.live,primary)
        a.colors.return_value=('#101820','#FFFFFF')
        a.row_outputs.return_value=['Beamer','Stage']
        a.idx.return_value=0;a.parts.curselection.return_value=(0,)
        a.go=Mock(side_effect=lambda:App.go(a))
        from workspace_style import palette
        marker=SimpleNamespace(app=a,p=palette('light'),schedule=Mock())
        a.parts.mark_live=Mock(side_effect=lambda row,index:SlideBrowser.mark_live(marker,row,index))
        return a

    def test_single_click_marks_live_without_windows_and_prepare_does_not_change_live(self):
        a=self.make_app()
        row={'kind':'song','title':'Testlied'}
        a.rows=[row]
        main={'id':'laptop','primary':True}
        def select(i):
            a.parts.curselection.return_value=(i,);return True
        browser=SimpleNamespace(app=a,_select=select)
        with patch('app.list_displays',return_value=[main]),patch('app.SlideSurface',side_effect=lambda *x,**k:memory_surface()):
            self.assertTrue(SlideBrowser._pointer_select(browser,0))
            self.assertEqual(a.live.payload[1],'Erster Text')
            self.assertEqual(a._offline_live_ids,{'Beamer','Stage'})
            a.parts.mark_live.assert_called_with(row,0)
            from workspace_style import palette
            a.live_frame.configure.assert_called_with(bg=palette('light')['red'])
            a.window.assert_not_called()
            self.assertIn('Nur intern',a.status.set.call_args.args[0])
            self.assertTrue(SlideBrowser._pointer_select(browser,1,prepare_only=True))
            self.assertEqual(a.live.payload[1],'Erster Text')
            a.parts.mark_live.assert_called_once_with(row,0)
            self.assertTrue(SlideBrowser._pointer_select(browser,1))
            self.assertEqual(a.live.payload[1],'Zweiter Text')
            a.parts.mark_live.assert_called_with(row,1)
            a.window.assert_not_called()

    def test_missing_stage_does_not_block_connected_beamer(self):
        a=self.make_app()
        row={'kind':'song','title':'Testlied'}
        a.rows=[row]
        screen={'id':'projector','primary':False}
        physical=memory_surface()
        def window(n,*args,**kw):
            a.windows[n]=(Mock(),physical);return a.windows[n]
        a.window.side_effect=window
        with patch('app.list_displays',return_value=[{'id':'laptop','primary':True},screen]),patch('app.SlideSurface',side_effect=lambda *x,**k:memory_surface()):
            App.go(a)
        a.window.assert_called_once_with('Beamer',screen,checked=True)
        self.assertEqual(physical.payload[1],'Erster Text')
        self.assertEqual(a.live.payload[1],'Erster Text')
        self.assertEqual(a._offline_live_ids,{'Stage'})
        a.parts.mark_live.assert_called_with(row,0)

    def test_non_song_internal_live_and_black(self):
        a=self.make_app()
        a.rows=[{'kind':'note','title':'Hinweis'}];a.slides=[('', 'Testhinweis')]
        a.row_outputs.return_value=['Beamer']
        with patch('app.list_displays',return_value=[{'id':'laptop','primary':True}]),patch('app.SlideSurface',side_effect=lambda *x,**k:memory_surface()):
            App.go(a)
        a.window.assert_not_called()
        self.assertEqual(a.live.payload[1],'Testhinweis')
        a.parts.mark_live.assert_called_with(a.rows[0],0)
        a.live.clear=Mock()
        a.direction_panels={'live':(Mock(),Mock())}
        App.black(a)
        self.assertEqual(a._offline_live_ids,set())
        a.parts.mark_live.assert_called_with(None,None)
        a.live.clear.assert_called_once()

    def test_native_powerpoint_internal_preview_has_no_external_window(self):
        a=self.make_app()
        row={'kind':'native_presentation','title':'Testpräsentation','slide_count':2}
        a.rows=[row];a.slides=[('', 'Folie 1'),('', 'Folie 2')]
        a.row_outputs.return_value=['Stage']
        with patch('app.list_displays',return_value=[{'id':'laptop','primary':True}]),\
                patch('app.SlideSurface',side_effect=lambda *x,**k:memory_surface()),\
                patch('native_powerpoint.native_preview_pages',return_value=['first.png','second.png']):
            for index in (0,1):
                a.parts.curselection.return_value=(index,)
                App.go(a)
                self.assertEqual(a.live.original,('first.png','second.png')[index])
                self.assertEqual(a._offline_live_ids,{'Stage'})
                self.assertEqual(a.live_output_id,'Stage')
                a.parts.mark_live.assert_called_with(row,index)
                self.assertIn('Standbild-Vorschau',a.status.set.call_args.args[0])
            a.start_native.assert_not_called()
            a.window.assert_not_called()

    def test_missing_native_preview_does_not_open_office_or_change_live(self):
        a=self.make_app()
        row={'kind':'native_presentation','title':'Test','slide_count':1}
        a.rows=[row];a.slides=[('', 'Folie 1')]
        old=a.live.payload
        with patch('app.list_displays',return_value=[{'id':'laptop','primary':True}]):
            App.go(a)
        a.request_native_previews.assert_called_once_with(row)
        a.start_native.assert_not_called();a.window.assert_not_called()
        a.parts.mark_live.assert_not_called()
        self.assertEqual(a.live.payload,old)

    def test_slide_tile_red_even_when_selected_and_turquoise_only_for_preparation(self):
        from workspace_style import palette
        p=palette('light');row={'kind':'song','title':'Test'}
        app=SimpleNamespace(idx=lambda:0,rows=[row],live_frame=Mock(),live_status_label=Mock())
        canvas=Mock();canvas.find_withtag.return_value=[]
        selected=[0]
        browser=SimpleNamespace(app=app,p=p,mode='grid',canvas=canvas,
            live_row=None,live_index=None,curselection=lambda:tuple(selected),
            refresh_native_markers=Mock(),refresh_song_tracking=Mock(),
            schedule=Mock(),label_font=Mock(),
            tile_markers={0:(10,0,0,100,70,100,'01','#123456','slide-0',True,False),
                          1:(11,110,0,100,70,100,'02','#123456','slide-1',False,False)})
        with patch('slide_browser.draw_slide_footer') as footer:
            SlideBrowser.mark_live(browser,row,0)
            SlideBrowser.refresh_markers(browser)
            canvas.itemconfigure.assert_called_with(10,fill=p['danger'],outline=p['red'],width=3)
            self.assertTrue(footer.call_args.args[8])
            canvas.reset_mock();selected[:]=[1]
            SlideBrowser.refresh_markers(browser)
            canvas.itemconfigure.assert_any_call(10,fill=p['danger'],outline=p['red'],width=3)
            canvas.itemconfigure.assert_called_with(11,fill=p['selected'],outline=p['accent'],width=2)
            canvas.reset_mock()
            SlideBrowser.mark_live(browser,row,1)
            SlideBrowser.refresh_markers(browser)
            canvas.itemconfigure.assert_any_call(10,fill=p['well'],outline=p['edge'],width=1)
            canvas.itemconfigure.assert_called_with(11,fill=p['danger'],outline=p['red'],width=3)

    def test_notice_shows_before_live_and_disappears_on_reconnection(self):
        # Same watcher used even when no presentation output is open.
        banner=Mock();banner.winfo_manager.return_value=''
        a=SimpleNamespace(cfg={},monitor_output='Beamer',windows={},close_pending=False,
            live_offline_banner=banner,remember_screen_sizes=Mock(),r=Mock(),
            live=memory_surface())
        a.watch_displays=lambda:App.watch_displays(a)
        laptop={'id':'laptop','primary':True,'x':0,'y':0,'width':1440,'height':900}
        beamer={'id':'projector','primary':False,'x':1440,'y':0,'width':1920,'height':1080}
        old_payload=a.live.payload
        with patch('app.list_displays',return_value=[laptop]):
            App.watch_displays(a)
        banner.configure.assert_called_once_with(text='Kein externer Bildschirm verbunden')
        banner.place.assert_called_once_with(relx=0,rely=0,x=3,y=3,relwidth=1,width=-6)
        banner.lift.assert_called_once()
        banner.winfo_manager.return_value='place'
        with patch('app.list_displays',return_value=[laptop,beamer]):
            App.watch_displays(a)
        banner.place_forget.assert_called_once()
        self.assertEqual(old_payload,a.live.payload)
        self.assertFalse(a.windows)


if __name__=='__main__':unittest.main()
