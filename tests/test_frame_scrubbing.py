import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from lib_editor.qt_editor_frame_scrub import locate_sequence_clip
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class FrameScrubbingTests(unittest.TestCase):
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

    def test_locate_sequence_clip_maps_cut_clip_offset(self):
        c1 = self.window._clips.add(
            10.0, 20.0, source_path=Path("a.mp4")
        )
        c2 = self.window._clips.add(
            5.0, 15.0, source_path=Path("b.mp4")
        )
        clips = [c1, c2]
        clip_a, sec_a = locate_sequence_clip(clips, 4.0)
        clip_b, sec_b = locate_sequence_clip(clips, 13.0)
        self.assertEqual((clip_a.uid, sec_a), (c1.uid, 14.0))
        self.assertEqual((clip_b.uid, sec_b), (c2.uid, 8.0))

    def test_clicking_and_dragging_timeline_previews_frame_without_play(self):
        with tempfile.TemporaryDirectory() as folder:
            src_a = Path(folder) / "a.mp4"
            src_b = Path(folder) / "b.mp4"
            src_a.write_bytes(b"a")
            src_b.write_bytes(b"b")
            self.window._clips.add(10.0, 20.0, source_path=src_a)
            self.window._clips.add(30.0, 40.0, source_path=src_b)
            self.window._refresh_clip_views()
            self.app.processEvents()

            seen = []

            def fake_extract(path, seconds, _w, _h):
                seen.append((Path(path), round(seconds, 1)))
                return Image.new("RGB", (32, 18), "blue")

            def run_sync(_title, task, on_completed, **_kw):
                on_completed(task())

            timeline = self.window.sequence_timeline
            with (
                patch(
                    "lib_editor.qt_editor_frame_scrub.extract_frame",
                    side_effect=fake_extract,
                ),
                patch.object(
                    self.window, "_start_task", side_effect=run_sync
                ),
            ):
                # 1. 재생 전 바로 클릭 -> 첫 클립(10~20초) 중간인 15초 추출
                QTest.mouseClick(
                    timeline,
                    Qt.MouseButton.LeftButton,
                    pos=QPoint(timeline.width() // 4, 15),
                )
                # 2. 드래그 이동 -> 둘째 클립(30~40초) 중간인 35초 추출
                self.window._scrub_timer.stop()
                drag_pt = QPointF(timeline.width() * 3 // 4, 15)
                drag = QMouseEvent(
                    QEvent.Type.MouseMove,
                    drag_pt,
                    drag_pt,
                    drag_pt,
                    Qt.MouseButton.NoButton,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                )
                self.app.sendEvent(timeline, drag)

        self.assertEqual(seen[0], (src_a, 15.0))
        self.assertEqual(seen[1], (src_b, 35.0))

    def test_clicking_upper_bar_or_other_clip_works_after_sequence_play(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "v.mp4"
            src.write_bytes(b"v")
            info = VideoInfo(src, 30.0, 640, 360, 30.0)
            self.window._info = info
            self.window._media_infos[src] = info
            self.window.slider.setRange(0, 30000)
            c1 = self.window._clips.add(0.0, 5.0, source_path=src)
            c2 = self.window._clips.add(10.0, 15.0, source_path=src)
            self.window._refresh_clip_views()

            # 클립 재생 모드 진입 시뮬레이션
            self.window._preview_mode = "sequence"
            self.window._preview_kind = "selected"
            self.window._sequence_ready = True
            self.window._sequence_duration = 5.0
            self.window._sequence_preview_offset = 0.0
            self.window._source_player = Mock()

            # 1. 다른 클립 클릭 시 sequence 모드가 즉시 풀리고 프레임 탐색 동작
            with patch.object(self.window, "_request_frame") as req:
                self.window._select_clip(c2.uid, seek=True)
                self.window._frame_timer.timeout.emit()
            self.assertEqual(self.window._preview_mode, "source")
            self.assertTrue(self.window.slider.isEnabled())
            req.assert_called_with(10.0)

            # 2. 다시 sequence 모드에서도 상단 프레임 바 클릭(_seek_seconds) 즉시 반응
            self.window._preview_mode = "sequence"
            self.window.slider.setEnabled(False)
            with patch.object(self.window, "_request_frame") as req2:
                self.window._seek_seconds(18.0)
                self.window._frame_timer.timeout.emit()
            self.assertEqual(self.window._preview_mode, "source")
            self.assertTrue(self.window.slider.isEnabled())
            req2.assert_called_with(18.0)
            del c1


if __name__ == "__main__":
    unittest.main()
