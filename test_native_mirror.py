import unittest
from unittest.mock import Mock,patch
from queue import Queue
from native_powerpoint_ui import NativePowerPointUI

class NativeMirrorTests(unittest.TestCase):
    def test_frame_and_click_are_sent_to_selected_stage_only(self):
        a=NativePowerPointUI();a.native_session=Mock();a.r=Mock();a.r.grab_current.return_value=None
        a.native_submit=Mock();a.native_clicker=Mock();a.native_clicker.events=Queue()
        a.native_clicker.events.put('next')
        a.native_mirror=Mock();a.native_mirror.frames=Queue()
        frame=object();a.native_mirror.frames.put(frame)
        a.native_mirror_ids=('Stage',)
        a.windows={key:(Mock(),Mock()) for key in ('Beamer','Stage')}
        a.native_io_poll()
        a.native_submit.assert_called_once_with('next')
        a.windows['Stage'][1].camera_frame.assert_called_once_with(frame)
        a.windows['Beamer'][1].camera_frame.assert_not_called()
        mirror=a.native_mirror;clicker=a.native_clicker
        a.native_stop_io()
        mirror.stop.assert_called_once();clicker.stop.assert_called_once()
        self.assertIsNone(a.native_mirror)
        self.assertIsNone(a.native_clicker)

    def test_missing_frame_uses_static_preview(self):
        a=NativePowerPointUI();a.native_session=Mock();a.r=Mock()
        a.native_mirror=Mock();a.native_mirror.frames=Queue();a.native_mirror.frames.put(None)
        a.native_frame_seen=True;a.native_last_index=1;a.native_stage_still=Mock()
        a.native_io_poll()
        a.native_stage_still.assert_called_once_with(a.native_session,1)
        self.assertFalse(a.native_frame_seen)
