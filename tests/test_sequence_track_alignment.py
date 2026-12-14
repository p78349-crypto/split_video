import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from lib_editor.qt_editor_window import EditorWindow


class SequenceTrackAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def add_clips(self, first_duration, second_duration):
        first = self.window._clips.add(0, first_duration, has_audio=True)
        second = self.window._clips.add(0, second_duration, is_image=True)
        with patch.object(self.window, "_refresh_waveforms"):
            self.window._refresh_clip_views()
        self.app.processEvents()
        return first, second

    def assert_boundaries_align(self):
        strip = self.window.strip
        bar = self.window.sequence_timeline
        wave = self.window.waveform_bar
        self.assertEqual(bar.width(), wave.width())
        bounds = wave._clip_bounds(wave.width())
        for index, (_, left, right) in enumerate(bounds):
            rect = strip.visualItemRect(strip.item(index))
            self.assertEqual(rect.left(), left)
            self.assertEqual(rect.right() + 1, right)

        boundary = bounds[0][2]
        image = QImage(bar.size(), QImage.Format.Format_ARGB32)
        bar.render(image)
        left = image.pixelColor(boundary - 2, 5).name()
        right = image.pixelColor(boundary + 2, 5).name()
        self.assertNotEqual(left, right)
        if bounds[0][0].is_image:
            self.assertEqual(left, "#27ae60")
        if bounds[1][0].is_image:
            self.assertEqual(right, "#27ae60")

    def test_video_image_and_waveform_share_time_boundaries(self):
        first, second = self.add_clips(100.0, 5.0)
        self.assert_boundaries_align()
        strip = self.window.strip
        rect = strip.visualItemRect(strip.item(1))
        QTest.mouseClick(
            strip.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
        )
        self.assertEqual(self.window._selected_clip_uid, second.uid)
        self.assertGreater(
            strip.visualItemRect(strip.item(0)).width(), rect.width()
        )
        self.assertEqual(self.window._clips.order, [first.uid, second.uid])

    def test_short_clip_remains_selectable_after_shared_scroll(self):
        _, second = self.add_clips(120.0, 0.5)
        scroll = self.window.sequence_track_area.horizontalScrollBar()
        self.assertGreater(scroll.maximum(), 0)
        scroll.setValue(scroll.maximum())
        self.app.processEvents()
        self.assert_boundaries_align()
        strip = self.window.strip
        rect = strip.visualItemRect(strip.item(1))
        self.assertGreaterEqual(rect.width(), 32)
        QTest.mouseClick(
            strip.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
        )
        self.assertEqual(self.window._selected_clip_uid, second.uid)
        timeline = self.window.sequence_timeline
        QTest.mouseClick(
            timeline, Qt.MouseButton.LeftButton,
            pos=QPoint(timeline.width() - 10, 15),
        )
        self.assertGreater(self.window._sequence_cursor, 120.0)

    def test_empty_sequence_and_thumbnail_drag_stay_available(self):
        self.window._refresh_clip_views()
        self.assertEqual(self.window.strip.count(), 0)
        self.assertTrue(self.window.strip.dragEnabled())
        first, second = self.add_clips(8.0, 2.0)
        item = self.window.strip.takeItem(0)
        self.window.strip.insertItem(1, item)
        self.window.strip.order_changed.emit()
        self.assertEqual(
            self.window._clips.order, [second.uid, first.uid]
        )
        self.assert_boundaries_align()


if __name__ == "__main__":
    unittest.main()
