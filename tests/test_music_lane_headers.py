import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QApplication

from lib_editor.audio_track import MusicClip
from lib_editor.qt_editor_music_lane import LANE_GAP, LANE_HEIGHT
from lib_editor.qt_editor_window import EditorWindow


class MusicLaneHeaderTests(unittest.TestCase):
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

    def test_resolve_headers_align_vertically_with_lanes(self):
        controls = self.window.audio_controls
        rows = controls.lane_headers.rows
        self.assertEqual(
            [row.badge.text() for row in rows], ["A1", "A2", "A3"]
        )
        self.assertTrue(rows[0].isVisible())
        self.assertTrue(rows[1].isVisible())
        self.assertFalse(rows[2].isVisible())

        controls.lane_headers.extra_lane_button.click()
        controls.add_music_clips([
            MusicClip(Path(f"{i}.mp3"), 10.0, start=0.0)
            for i in range(3)
        ])
        self.app.processEvents()
        self.assertTrue(all(row.isVisible() for row in rows))

        bar = controls.lane_bar
        for lane, row in enumerate(rows):
            row_top = row.mapTo(self.window, QPoint(0, 0)).y()
            lane_top = bar.mapTo(
                self.window,
                QPoint(0, 3 + lane * (LANE_HEIGHT + LANE_GAP)),
            ).y()
            self.assertEqual(row_top, lane_top)

    def test_solo_mute_volume_and_delete_work_independently_per_lane(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a1.mp3"), 12.0, start=0.0),
            MusicClip(Path("a2.mp3"), 12.0, start=0.0),
            MusicClip(Path("a3.mp3"), 12.0, start=0.0),
        ])
        rows = controls.lane_headers.rows
        rows[0].volume_spin.setValue(50)
        rows[1].volume_spin.setValue(120)

        # 1. 기본 상태: A1=50%, A2=120%, A3=100%
        vols = [c.volume for c in controls.effective_music_clips]
        self.assertEqual(vols, [0.5, 1.2, 1.0])

        # 2. A2 솔로(S) 켜면 A2만 들리고 A1, A3는 0.0
        clip = self.window._clips.add(
            0.0, 5.0, source_path=Path("v.mp4")
        )
        before_key = self.window._sequence_cache_key([clip], "all", 0.0)
        rows[1].solo_button.click()
        after_key = self.window._sequence_cache_key([clip], "all", 0.0)
        self.assertNotEqual(before_key, after_key)
        self.assertEqual(
            [c.volume for c in controls.effective_music_clips],
            [0.0, 1.2, 0.0],
        )

        # 3. 솔로 끄고 A3 음소거(M) 켜면 A3만 0.0
        rows[1].solo_button.click()
        rows[2].mute_button.click()
        self.assertEqual(
            [c.volume for c in controls.effective_music_clips],
            [0.5, 1.2, 0.0],
        )

        # 4. A2 삭제(🗑) 누르면 a2.mp3만 삭제되고 a1, a3는 유지
        rows[1].delete_button.click()
        self.assertEqual(
            [c.path.name for c in controls.music_clips],
            ["a1.mp3", "a3.mp3"],
        )


if __name__ == "__main__":
    unittest.main()
