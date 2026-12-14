import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, QUrl, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class SourcePlaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_original_play_button_plays_and_pauses_active_video(self):
        player = Mock()
        player.playbackState.return_value = (
            QMediaPlayer.PlaybackState.StoppedState
        )
        self.window._source_player = player
        self.window._info = VideoInfo(
            Path("source.mp4"), 30.0, 640, 360, 30.0
        )
        self.window.source_play_button.setEnabled(True)

        QTest.mouseClick(
            self.window.source_play_button, Qt.MouseButton.LeftButton
        )

        player.setPosition.assert_called_once_with(0)
        player.play.assert_called_once()
        self.assertIs(
            self.window.preview_stack.currentWidget(),
            self.window.video_widget,
        )

        player.playbackState.return_value = (
            QMediaPlayer.PlaybackState.PlayingState
        )
        QTest.mouseClick(
            self.window.source_play_button, Qt.MouseButton.LeftButton
        )
        player.pause.assert_called_once()

    def test_sequence_preview_uses_shared_viewer_and_switches_to_source(self):
        info = VideoInfo(Path("source.mp4"), 30.0, 640, 360, 30.0)
        player = Mock()
        player.playbackState.return_value = (
            QMediaPlayer.PlaybackState.StoppedState
        )
        self.window._source_player = player
        self.window._info = info
        self.window._preview_mode = "sequence"
        self.window._preview_kind = "all"
        self.window._preview_generation = 2
        output = Path("preview.mp4")
        cache_key = self.window._sequence_cache_key([], "all", 0.0)
        self.window._sequence_preview_active_key = cache_key

        self.window._sequence_preview_ready(
            2, cache_key, (output, Mock())
        )

        player.setSource.assert_called_once_with(
            QUrl.fromLocalFile(str(output))
        )
        player.play.assert_called_once()
        self.assertIs(
            self.window.preview_stack.currentWidget(),
            self.window.video_widget,
        )
        self.window.source_play_button.setEnabled(True)
        QTest.mouseClick(
            self.window.source_play_button, Qt.MouseButton.LeftButton
        )

        player.setSource.assert_any_call(
            QUrl.fromLocalFile(str(info.path))
        )
        self.assertEqual(self.window._preview_mode, "source")
        self.assertTrue(self.window.slider.isEnabled())

    def test_sequence_preview_can_switch_back_to_still_image(self):
        self.window._info = VideoInfo(
            Path("still.png"), 5.0, 800, 600, 30.0, is_image=True
        )
        self.window._source_player = Mock()
        self.window._preview_mode = "sequence"
        self.window._preview_kind = "all"
        self.window._preview_generation = 1
        self.window.source_play_button.setEnabled(True)

        with patch.object(self.window, "_request_frame") as request_frame:
            QTest.mouseClick(
                self.window.source_play_button, Qt.MouseButton.LeftButton
            )

        self.assertEqual(self.window._preview_mode, "source")
        self.assertIs(
            self.window.preview_stack.currentWidget(),
            self.window.preview,
        )
        request_frame.assert_called_once_with(0.0)

    def test_lower_sequence_button_pauses_shared_preview(self):
        self.window._info = VideoInfo(
            Path("source.mp4"), 30.0, 640, 360, 30.0
        )
        self.window._clips.add(0.0, 2.0)
        player = Mock()
        player.playbackState.return_value = (
            QMediaPlayer.PlaybackState.PlayingState
        )
        self.window._source_player = player
        self.window._preview_mode = "sequence"
        self.window._preview_kind = "all"
        self.window._sequence_ready = True
        self.window._sequence_preview_active_key = (
            self.window._sequence_cache_key(
                self.window._clips.clips_in_order(),
                "all",
                self.window.sync_spin.value(),
            )
        )

        self.window._preview_all()

        player.pause.assert_called_once()

    def test_returning_to_sequence_reuses_cached_preview(self):
        info = VideoInfo(Path("source.mp4"), 30.0, 640, 360, 30.0)
        clip = self.window._clips.add(
            0.0, 2.0, source_path=info.path
        )
        self.window._info = info
        temp_dir = tempfile.TemporaryDirectory()
        output = Path(temp_dir.name) / "preview.mp4"
        output.touch()
        clips = [clip]
        cache_key = self.window._sequence_cache_key(
            clips, "all", 0.0
        )
        self.window._sequence_preview_cache_key = cache_key
        self.window._sequence_preview_cache_path = output
        self.window._sequence_preview_cache_temp_dir = temp_dir
        self.window._source_player = Mock()

        with (
            patch.object(
                self.window, "_ensure_source_player", return_value=True
            ),
            patch.object(self.window, "_start_task") as start_task,
            patch("lib_editor.qt_editor_sequence_playback.export_sequence"),
        ):
            self.window._start_sequence_preview(clips, "all", 0.0)
            clip.end = 3.0
            self.window._start_sequence_preview(clips, "all", 0.0)
            task = start_task.call_args.args[1]
            _, pending_temp_dir = task()
            pending_temp_dir.cleanup()

        start_task.assert_called_once()
        self.window._source_player.setSource.assert_any_call(
            QUrl.fromLocalFile(str(output))
        )
        self.window._source_player.play.assert_called_once()

    def test_sequence_timeline_click_seeks_without_moving_insert_cursor(self):
        clips = [
            self.window._clips.add(0.0, 4.0),
            self.window._clips.add(0.0, 6.0),
        ]
        self.window._sequence_cursor = 1.0
        self.window._preview_mode = "sequence"
        self.window._preview_kind = "all"
        self.window._sequence_ready = True
        self.window._sequence_duration = 10.0
        self.window._source_player = Mock()
        self.window.sequence_timeline.set_state(clips, 0.0)
        self.window.sequence_timeline.set_scrubbing_enabled(True)
        self.window.show()
        self.app.processEvents()

        timeline = self.window.sequence_timeline
        position = QPoint(timeline.width() * 3 // 4, timeline.height() // 2)
        expected = round(
            position.x() / timeline.width() * 10.0 * 1000
        )
        QTest.mouseClick(
            timeline, Qt.MouseButton.LeftButton, pos=position
        )

        self.window._source_player.setPosition.assert_called_once_with(
            expected
        )
        drag_position = QPointF(
            timeline.width() // 4, timeline.height() // 2
        )
        drag_event = QMouseEvent(
            QEvent.Type.MouseMove,
            drag_position,
            drag_position,
            drag_position,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        self.app.sendEvent(timeline, drag_event)

        dragged_to = round(
            drag_position.x() / timeline.width() * 10.0 * 1000
        )
        self.window._source_player.setPosition.assert_called_with(
            dragged_to
        )
        self.assertEqual(self.window._sequence_cursor, 1.0)

    def test_selected_clip_scrubbing_uses_its_position_in_sequence(self):
        first = self.window._clips.add(0.0, 4.0)
        selected = self.window._clips.add(0.0, 6.0)
        clips = self.window._clips.clips_in_order()
        self.window._preview_mode = "sequence"
        self.window._preview_kind = "selected"
        self.window._sequence_ready = True
        self.window._sequence_duration = selected.duration
        self.window._sequence_preview_offset = first.duration
        self.window._source_player = Mock()
        self.window.sequence_timeline.set_state(clips, first.duration)
        self.window.sequence_timeline.set_scrubbing_enabled(True)
        self.window.show()
        self.app.processEvents()

        timeline = self.window.sequence_timeline
        position = QPoint(timeline.width() * 3 // 4, timeline.height() // 2)
        expected = round(
            (position.x() / timeline.width() * 10.0 - first.duration)
            * 1000
        )
        QTest.mouseClick(
            timeline, Qt.MouseButton.LeftButton, pos=position
        )

        self.window._source_player.setPosition.assert_called_once_with(
            expected
        )

    def test_media_pool_switches_source_without_clearing_sequence(self):
        clip = self.window._clips.add(1.0, 3.0)
        first = VideoInfo(Path("first.mp4"), 10.0, 640, 360, 30.0)
        second = VideoInfo(
            Path("second.png"), 5.0, 720, 1280, 30.0, is_image=True
        )
        initial_size = self.window.size()
        with (
            patch.object(self.window, "_request_frame"),
            patch.object(self.window, "_request_media_thumbnail"),
            patch.object(self.window, "_set_source_playback_media"),
        ):
            self.window._media_loaded(first)
            self.assertEqual(self.window.size(), initial_size)
            self.window._media_loaded(second)
            self.window.media_pool_list.setCurrentItem(
                self.window.media_pool_list.item(1)
            )
            self.assertEqual(self.window._info, second)
            self.assertTrue(self.window.image_duration_spin.isEnabled())
            self.assertEqual(self.window.size(), initial_size)
            self.window.media_pool_list.setCurrentItem(
                self.window.media_pool_list.item(0)
            )

        self.assertEqual(self.window._info, first)
        self.assertFalse(self.window.image_duration_spin.isEnabled())
        self.assertEqual(self.window._clips.order, [clip.uid])
        self.assertEqual(self.window.size(), initial_size)


if __name__ == "__main__":
    unittest.main()
