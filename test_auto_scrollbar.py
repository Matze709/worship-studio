import unittest
from unittest.mock import Mock
from auto_scrollbar import auto_hide_scrollbar, can_scroll

class AutoScrollbarTests(unittest.TestCase):
    def test_content_and_resize_update_visibility(self):
        viewport, bar = Mock(), Mock()
        update = auto_hide_scrollbar(viewport, bar)
        viewport.configure.assert_called_once_with(yscrollcommand=update)
        update('0','1')
        bar.pack.assert_not_called()
        update('0','.5')
        bar.pack.assert_called_once_with(side='right',fill='y',before=viewport)
        update('.5','1')
        self.assertEqual(bar.pack.call_count,1)
        bar.pack_forget.assert_not_called()
        update('0','1')
        bar.pack_forget.assert_called_once()
        update('0','1')
        self.assertEqual(bar.pack_forget.call_count,1)
        update('0','.8')
        self.assertEqual(bar.pack.call_count,2)
        bar.set.assert_called_with('0','.8')

    def test_wheel_only_when_content_can_scroll(self):
        viewport = Mock()
        for fractions,expected in [((0,1),False),((0,.9),True),((.1,1),True)]:
            viewport.yview.return_value=fractions
            self.assertEqual(can_scroll(viewport),expected)
