import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class SeekSliderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_clicking_slider_track_jumps_to_clicked_position(self):
        self.window._info = VideoInfo(
            Path("source.mp4"), 60.0, 640, 360, 30.0
        )
        self.window.slider.setEnabled(True)
        self.window.slider.setRange(0, 60000)
        self.window.show()
        self.app.processEvents()

        slider = self.window.slider
        QTest.mouseClick(
            slider,
            Qt.MouseButton.LeftButton,
            pos=QPoint(round(slider.width() * 0.75), slider.height() // 2),
        )

        self.assertAlmostEqual(slider.value(), 45000, delta=2500)
        self.window._frame_timer.stop()


if __name__ == "__main__":
    unittest.main()
