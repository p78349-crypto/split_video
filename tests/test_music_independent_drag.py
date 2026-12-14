import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from lib_editor.audio_track import MusicClip
from lib_editor.qt_editor_music_lane import LANE_GAP, LANE_HEIGHT
from lib_editor.qt_editor_window import EditorWindow


def _mouse(kind, x: float, y: float, held: bool = True) -> QMouseEvent:
    button = (
        Qt.MouseButton.LeftButton
        if kind != QEvent.Type.MouseMove
        else Qt.MouseButton.NoButton
    )
    buttons = (
        Qt.MouseButton.LeftButton if held else Qt.MouseButton.NoButton
    )
    return QMouseEvent(
        kind, QPointF(x, y), button, buttons, Qt.KeyboardModifier.NoModifier
    )


class MusicIndependentDragTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()
        self.window.audio_controls.music_peaks_needed.disconnect()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def _bounds_by_index(self) -> dict[int, tuple[int, int]]:
        bar = self.window.audio_controls.lane_bar
        return {
            idx: bar.block_pixel_bounds(start, end)
            for idx, start, end, _lane in bar._blocks
        }

    def _lane_y(self, index: int) -> float:
        bar = self.window.audio_controls.lane_bar
        for idx, _s, _e, lane in bar._blocks:
            if idx == index:
                return float(3 + lane * (LANE_HEIGHT + LANE_GAP) + 12)
        raise AssertionError(f"missing block {index}")

    def test_dragging_or_trimming_one_clip_keeps_others_stationary(self):
        controls = self.window.audio_controls
        bar = controls.lane_bar
        bar.set_video_duration(60.0)
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 20.0, start=10.0),
            MusicClip(Path("b.mp3"), 20.0, start=40.0),
            MusicClip(Path("c.mp3"), 15.0, start=0.0),
        ])
        self.app.processEvents()

        initial = self._bounds_by_index()
        a_px = initial[0]
        c_px = initial[2]

        # 1. b.mp3를 화면 끝 너머(70~90초)로 끌어도 a, c 픽셀 위치는 불변
        b_mid = sum(initial[1]) / 2
        b_y = self._lane_y(1)
        shift_px = bar.block_pixel_bounds(0.0, 30.0)[1]
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, b_mid, b_y)
        )
        bar.mouseMoveEvent(
            _mouse(QEvent.Type.MouseMove, b_mid + shift_px, b_y)
        )
        bar.mouseReleaseEvent(
            _mouse(
                QEvent.Type.MouseButtonRelease,
                b_mid + shift_px,
                b_y,
                held=False,
            )
        )
        self.app.processEvents()

        after_right_drag = self._bounds_by_index()
        self.assertAlmostEqual(controls.music_clips[1].start, 70.0, delta=0.2)
        self.assertGreater(
            controls.lane_scroll.horizontalScrollBar().maximum(), 0
        )
        self.assertEqual(after_right_drag[0], a_px)
        self.assertEqual(after_right_drag[2], c_px)

        # 2. b.mp3를 왼쪽(15초, a와 겹침)으로 끌어도 a, c 가로 픽셀은 불변
        b_now_mid = sum(after_right_drag[1]) / 2
        b_y = self._lane_y(1)
        left_shift = bar.block_pixel_bounds(0.0, 55.0)[1]
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, b_now_mid, b_y)
        )
        bar.mouseMoveEvent(
            _mouse(QEvent.Type.MouseMove, b_now_mid - left_shift, b_y)
        )
        bar.mouseReleaseEvent(
            _mouse(
                QEvent.Type.MouseButtonRelease,
                b_now_mid - left_shift,
                b_y,
                held=False,
            )
        )
        self.app.processEvents()
        after_overlap = self._bounds_by_index()
        self.assertEqual(after_overlap[0], a_px)
        self.assertEqual(after_overlap[2], c_px)

        # 3. b.mp3를 삭제해도 a, c 가로 픽셀 위치는 그대로 유지
        controls.track_list.setCurrentRow(1)
        controls.remove_selected_music()
        self.app.processEvents()
        remaining = self._bounds_by_index()
        self.assertEqual(remaining[0], a_px)
        self.assertEqual(remaining[1], c_px)

    def test_auto_added_songs_do_not_drag_each_other(self):
        controls = self.window.audio_controls
        bar = controls.lane_bar
        controls.add_music_clips([
            MusicClip(Path("first.mp3"), 20.0),
            MusicClip(Path("second.mp3"), 20.0),
        ])
        self.app.processEvents()
        before = self._bounds_by_index()
        second_px = before[1]

        first_mid = sum(before[0]) / 2
        y = self._lane_y(0)
        move_px = bar.block_pixel_bounds(0.0, 5.0)[1]
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, first_mid, y)
        )
        bar.mouseMoveEvent(
            _mouse(QEvent.Type.MouseMove, first_mid + move_px, y)
        )
        bar.mouseReleaseEvent(
            _mouse(
                QEvent.Type.MouseButtonRelease,
                first_mid + move_px,
                y,
                held=False,
            )
        )
        self.app.processEvents()

        after = self._bounds_by_index()
        self.assertAlmostEqual(controls.music_clips[0].start, 5.0, delta=0.2)
        self.assertEqual(controls.music_clips[1].start, 20.0)
        self.assertEqual(after[1], second_px)


if __name__ == "__main__":
    unittest.main()
