import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class EditorInsertOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()
        self.image = VideoInfo(
            Path("still.png"), 5.0, 800, 600, 30.0, is_image=True
        )
        self.video = VideoInfo(
            Path("video.mp4"), 30.0, 640, 360, 30.0, has_audio=True
        )
        self.patches = [
            patch.object(self.window, name)
            for name in (
                "_request_thumbnail",
                "_request_frame",
                "_request_media_thumbnail",
                "_set_source_playback_media",
                "_refresh_waveforms",
            )
        ]
        for item in self.patches:
            item.start()
        self.window._media_loaded(self.image)
        self.window._media_loaded(self.video)

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        for item in self.patches:
            item.stop()

    def add_video_range(self):
        self.window._select_media_path(self.video.path)
        self.window._mark_in = 3.0
        self.window._mark_out = 8.0
        self.window._update_mark_labels()
        self.window.add_clip_button.click()

    def test_dragged_image_remains_before_next_video_range(self):
        self.window._media_dropped_on_strip(str(self.image.path), 0)
        self.add_video_range()

        clips = self.window._clips.clips_in_order()
        self.assertEqual(
            [clip.source_path for clip in clips],
            [self.image.path, self.video.path],
        )
        self.assertEqual((clips[1].start, clips[1].end), (3.0, 8.0))

    def test_image_added_with_button_remains_before_next_video_range(self):
        self.window._select_media_path(self.image.path)
        self.window.add_clip_button.click()
        self.add_video_range()

        self.assertEqual(
            [clip.source_path for clip in self.window._clips.clips_in_order()],
            [self.image.path, self.video.path],
        )

    def test_explicit_cursor_position_still_controls_insertion(self):
        self.window._media_dropped_on_strip(str(self.image.path), 0)
        self.window._set_sequence_cursor(0.0)
        self.add_video_range()

        self.assertEqual(
            [clip.source_path for clip in self.window._clips.clips_in_order()],
            [self.video.path, self.image.path],
        )

    def test_cursor_follows_dragged_clip_inserted_between_existing_clips(self):
        self.window._media_dropped_on_strip(str(self.video.path), 0)
        self.window._media_dropped_on_strip(str(self.video.path), 1)
        self.window._media_dropped_on_strip(str(self.image.path), 1)
        self.add_video_range()

        self.assertEqual(
            [clip.source_path for clip in
             self.window._clips.clips_in_order()],
            [
                self.video.path, self.image.path,
                self.video.path, self.video.path,
            ],
        )
        self.assertEqual(
            [clip.duration for clip in self.window._clips.clips_in_order()],
            [30.0, 5.0, 5.0, 30.0],
        )

    def test_cursor_uses_final_order_after_opening_card_is_pinned(self):
        self.window._clips.add(
            0.0, 3.0, source_path=self.window._opening_title_path,
            is_image=True,
        )
        self.window._media_dropped_on_strip(str(self.image.path), 0)
        self.add_video_range()

        self.assertEqual(
            [clip.source_path for clip in self.window._clips.clips_in_order()],
            [self.window._opening_title_path, self.image.path, self.video.path],
        )


if __name__ == "__main__":
    unittest.main()
