import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt
from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PyQt6.QtWidgets import QApplication, QListWidgetItem

from lib_editor.audio_track import MusicClip
from lib_editor.qt_editor_music_lane import LANE_GAP, LANE_HEIGHT
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class PoolSource:
    def source(self):
        return self.pool


class PoolDragEnter(PoolSource, QDragEnterEvent):
    pass


class PoolDragMove(PoolSource, QDragMoveEvent):
    pass


class PoolDrop(PoolSource, QDropEvent):
    pass


class MusicLaneSpaceTests(unittest.TestCase):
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

    def assert_lanes(self, count):
        bar = self.window.audio_controls.lane_bar
        self.assertEqual(bar.height(), 6 + count * (LANE_HEIGHT + LANE_GAP))

    def test_default_two_lanes_and_manual_third_lane_toggle(self):
        controls = self.window.audio_controls
        self.assert_lanes(2)
        for count in (1, 2):
            controls.add_music_clips([
                MusicClip(Path(f"{count}.wav"), 10.0, start=0.0)
            ])
            self.app.processEvents()
            self.assert_lanes(2)

        # 수동 추가 버튼으로만 3번째 줄(A3)이 열림
        controls.lane_headers.extra_lane_button.click()
        self.app.processEvents()
        self.assert_lanes(3)

        # A3가 비어 있을 때는 다시 닫을 수 있음
        controls.lane_headers.extra_lane_button.click()
        self.app.processEvents()
        self.assert_lanes(2)

    def test_third_lane_cannot_close_while_occupied(self):
        controls = self.window.audio_controls
        controls.lane_headers.extra_lane_button.click()
        controls.add_music_clips([
            MusicClip(Path(f"{i}.wav"), 10.0, start=0.0)
            for i in range(3)
        ])
        self.app.processEvents()
        self.assert_lanes(3)
        self.assertFalse(
            controls.lane_headers.extra_lane_button.isEnabled()
        )
        controls.lane_headers.rows[2].delete_button.click()
        self.app.processEvents()
        self.assertTrue(
            controls.lane_headers.extra_lane_button.isEnabled()
        )
        controls.lane_headers.extra_lane_button.click()
        self.app.processEvents()
        self.assert_lanes(2)

    def test_pool_drop_respects_two_lane_default_until_a3_opened(self):
        controls = self.window.audio_controls
        music = VideoInfo(
            Path("song.wav"), 10.0, 0, 0, 0.0, has_audio=True
        )
        self.window._media_infos[music.path] = music
        item = QListWidgetItem("song.wav")
        item.setData(Qt.ItemDataRole.UserRole, str(music.path))
        pool = self.window.media_pool_list
        pool.addItem(item)
        pool.setCurrentItem(item)
        controls.add_music_clips([MusicClip(music.path, 10.0)])
        self.app.processEvents()
        bar = controls.lane_bar
        mime = QMimeData()
        mime.setData("application/x-qabstractitemmodeldatalist", b"x")
        actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

        def drop_on_lane(lane_idx: int):
            total = bar._total_duration()
            x = round(bar.width() * 5.0 / total)
            pos = QPoint(x, 3 + lane_idx * (LANE_HEIGHT + LANE_GAP) + 5)
            for ev in (
                PoolDragEnter(
                    pos, actions, mime, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                ),
                PoolDragMove(
                    pos, actions, mime, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                ),
                PoolDrop(
                    QPointF(pos), actions, mime, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                ),
            ):
                ev.pool = pool
                self.app.sendEvent(bar, ev)
            self.app.processEvents()

        # 2번째 겹침(A2)은 허용, A3 닫힌 상태에서 3번째 겹침은 차단
        drop_on_lane(1)
        self.assertEqual(len(controls.music_clips), 2)
        drop_on_lane(1)
        self.assertEqual(len(controls.music_clips), 2)

        # ＋ A3 트랙 추가를 열면 3번째 겹침 허용, 4번째는 차단
        controls.lane_headers.extra_lane_button.click()
        self.app.processEvents()
        drop_on_lane(2)
        self.assertEqual(len(controls.music_clips), 3)
        drop_on_lane(2)
        self.assertEqual(len(controls.music_clips), 3)
        self.assertEqual(pool.count(), 1)


if __name__ == "__main__":
    unittest.main()
