import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from lib_editor.qt_editor_window import EditorWindow
from lib_editor.qt_editor_widgets import TimelineBar
from lib_editor.video_probe import VideoInfo


class EditorWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_clear_marks_cancels_range_selection(self):
        self.window._mark_in = 12.0
        self.window._mark_out = 24.0
        self.window._update_mark_labels()

        QTest.mouseClick(
            self.window.clear_marks_button, Qt.MouseButton.LeftButton
        )

        self.assertIsNone(self.window._mark_in)
        self.assertIsNone(self.window._mark_out)
        self.assertFalse(self.window.add_clip_button.isEnabled())

    def test_in_mark_shows_colored_range_to_playhead(self):
        self.window._info = VideoInfo(
            Path("sample.mp4"), 60.0, 1920, 1080, 30.0
        )
        self.window.slider.setEnabled(True)
        self.window.slider.setRange(0, 60000)
        self.window.in_button.setEnabled(True)
        self.window.show()
        self.app.processEvents()
        self.window.slider.setValue(10000)
        QTest.mouseClick(
            self.window.in_button, Qt.MouseButton.LeftButton
        )
        self.window.slider.setValue(40000)
        self.window._frame_timer.stop()
        self.window._update_timeline()

        timeline = self.window.timeline
        width = timeline.width()
        height = timeline.height()
        image = QImage(width, height, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        timeline.render(image)

        selected = image.pixelColor(round(width * 25 / 60), height // 2)
        unselected = image.pixelColor(round(width * 5 / 60), height // 2)
        in_marker = image.pixelColor(round(width * 10 / 60), height // 2)
        self.assertNotEqual(selected, unselected)
        self.assertGreater(selected.red(), selected.blue())
        self.assertGreater(in_marker.green(), in_marker.red())

    def test_keyboard_controls_seek_mark_add_and_clear(self):
        self.window._info = VideoInfo(
            Path("sample.mp4"), 60.0, 1920, 1080, 30.0
        )
        self.window.slider.setEnabled(True)
        self.window.slider.setRange(0, 60000)
        self.window.show()
        self.app.processEvents()
        self.window.slider.setFocus()
        self.window.slider.setValue(10000)

        QTest.keyClick(self.window.slider, Qt.Key.Key_I)
        self.assertEqual(self.window._mark_in, 10.0)
        QTest.keyClick(self.window.slider, Qt.Key.Key_Right)
        self.assertEqual(self.window.slider.value(), 11000)
        QTest.keyClick(
            self.window.slider,
            Qt.Key.Key_Right,
            Qt.KeyboardModifier.ShiftModifier,
        )
        self.assertEqual(self.window.slider.value(), 21000)
        QTest.keyClick(self.window.slider, Qt.Key.Key_O)
        self.assertEqual(self.window._mark_out, 21.0)

        with patch.object(self.window, "_request_thumbnail"):
            QTest.keyClick(self.window.slider, Qt.Key.Key_Return)
        self.assertEqual(len(self.window._clips), 0)
        with patch.object(self.window, "_request_thumbnail"):
            QTest.keyClick(self.window.slider, Qt.Key.Key_F9)
        self.assertEqual(len(self.window._clips), 1)
        self.assertEqual(
            (self.window._clips.get(1).start, self.window._clips.get(1).end),
            (10.0, 21.0),
        )

        QTest.keyClick(self.window.slider, Qt.Key.Key_Escape)
        self.assertIsNone(self.window._mark_in)
        self.assertIsNone(self.window._mark_out)
        self.window._frame_timer.stop()

    def test_adding_range_inserts_at_sequence_cursor_and_splits_clip(self):
        self.window._info = VideoInfo(
            Path("sample.mp4"), 60.0, 1920, 1080, 30.0
        )
        self.window._clips.add(0.0, 5.0)
        self.window._sequence_cursor = 2.5
        self.window._mark_in = 30.0
        self.window._mark_out = 35.0

        with patch.object(self.window, "_request_thumbnail"):
            self.window._add_clip()

        self.assertEqual(self.window._clips.order, [1, 2, 3])
        self.assertEqual(self.window._selected_clip_uid, 2)
        left, inserted, right = self.window._clips.clips_in_order()
        self.assertEqual((left.start, left.end), (0.0, 2.5))
        self.assertEqual((inserted.start, inserted.end), (30.0, 35.0))
        self.assertEqual((right.start, right.end), (2.5, 5.0))

    def test_image_source_adds_adjustable_still_clip(self):
        self.window._info = VideoInfo(
            Path("still.png"), 5.0, 800, 600, 30.0, is_image=True
        )
        self.window.image_duration_spin.setValue(2.5)
        self.window._update_mark_labels()

        with patch.object(self.window, "_request_thumbnail"):
            self.window._add_clip()

        clip = self.window._clips.get(1)
        self.assertTrue(clip.is_image)
        self.assertEqual(clip.source_path, Path("still.png"))
        self.assertEqual(clip.duration, 2.5)
        self.assertTrue(self.window.add_clip_button.isEnabled())

    def test_loading_media_keeps_existing_sequence(self):
        existing = self.window._clips.add(1.0, 3.0)
        info = VideoInfo(
            Path("next.mp4"), 10.0, 640, 360, 30.0, has_audio=True
        )
        with (
            patch.object(self.window, "_request_frame"),
            patch.object(self.window, "_request_media_thumbnail"),
            patch.object(self.window, "_set_source_playback_media"),
        ):
            self.window._media_loaded(info)

        self.assertEqual(self.window._clips.order, [existing.uid])
        self.assertEqual(self.window._info, info)
        self.assertEqual(self.window.media_pool_list.count(), 1)
        self.assertEqual(
            self.window.media_pool_list.currentItem().text(), "next.mp4"
        )

    def test_clicking_sequence_timeline_sets_insertion_cursor(self):
        self.window._clips.add(0.0, 2.0)
        self.window._clips.add(5.0, 8.0)
        self.window._refresh_clip_views()
        self.window.show()
        self.app.processEvents()
        timeline = self.window.sequence_timeline

        QTest.mouseClick(
            timeline,
            Qt.MouseButton.LeftButton,
            pos=QPoint(timeline.width() // 2, timeline.height() // 2),
        )

        self.assertAlmostEqual(self.window._sequence_cursor, 2.5, delta=0.1)

    def test_mark_selection_supports_multiple_undo_and_redo_steps(self):
        self.window._info = VideoInfo(
            Path("sample.mp4"), 60.0, 1920, 1080, 30.0
        )
        self.window.slider.setRange(0, 60000)
        self.window.in_button.setEnabled(True)
        self.window.out_button.setEnabled(True)
        self.window._mark_in = 0.0
        self.window._mark_out = 60.0
        self.window._update_mark_labels()

        self.window.slider.setValue(10000)
        QTest.mouseClick(
            self.window.in_button, Qt.MouseButton.LeftButton
        )
        self.window.slider.setValue(30000)
        QTest.mouseClick(
            self.window.out_button, Qt.MouseButton.LeftButton
        )
        self.window.slider.setValue(20000)
        QTest.mouseClick(
            self.window.in_button, Qt.MouseButton.LeftButton
        )

        QTest.mouseClick(
            self.window.undo_mark_button, Qt.MouseButton.LeftButton
        )
        self.assertEqual((self.window._mark_in, self.window._mark_out),
                         (10.0, 30.0))
        QTest.mouseClick(
            self.window.undo_mark_button, Qt.MouseButton.LeftButton
        )
        self.assertEqual((self.window._mark_in, self.window._mark_out),
                         (10.0, 60.0))
        QTest.mouseClick(
            self.window.redo_mark_button, Qt.MouseButton.LeftButton
        )
        self.assertEqual((self.window._mark_in, self.window._mark_out),
                         (10.0, 30.0))

        self.window.slider.setValue(40000)
        QTest.mouseClick(
            self.window.out_button, Qt.MouseButton.LeftButton
        )
        self.assertFalse(self.window.redo_mark_button.isEnabled())

        QTest.mouseClick(
            self.window.clear_marks_button, Qt.MouseButton.LeftButton
        )
        QTest.mouseClick(
            self.window.undo_mark_button, Qt.MouseButton.LeftButton
        )
        self.assertEqual((self.window._mark_in, self.window._mark_out),
                         (10.0, 40.0))
        QTest.mouseClick(
            self.window.redo_mark_button, Qt.MouseButton.LeftButton
        )
        self.assertEqual((self.window._mark_in, self.window._mark_out),
                         (None, None))
        self.window._frame_timer.stop()

    def test_clicking_thumbnail_selects_clip_for_playback(self):
        self.window._info = VideoInfo(
            Path("sample.mp4"), 60.0, 1920, 1080, 30.0
        )
        self.window.slider.setRange(0, 60000)
        clip = self.window._clips.add(10.0, 20.0)
        self.window._refresh_clip_views()
        self.window.show()
        self.app.processEvents()
        rect = self.window.strip.visualItemRect(self.window.strip.item(0))

        QTest.mouseClick(
            self.window.strip.viewport(),
            Qt.MouseButton.LeftButton,
            pos=rect.center(),
        )
        self.app.processEvents()

        self.assertEqual(self.window._selected_clip_uid, clip.uid)
        self.assertEqual(self.window.slider.value(), 10000)
        with patch.object(
            self.window, "_start_sequence_preview"
        ) as play_clip:
            QTest.mouseClick(
                self.window.play_selected_button,
                Qt.MouseButton.LeftButton,
            )
        play_clip.assert_called_once_with([clip], "selected", 0.0)

    def test_clip_reorder_keeps_right_panel_visible(self):
        self.window._clips.add(0.0, 5.0)
        selected = self.window._clips.add(10.0, 15.0)
        self.window._clips.add(20.0, 25.0)
        self.window._refresh_clip_views()
        self.window._select_clip(selected.uid, seek=False)
        self.window._move_clip(-1)
        self.window.show()
        self.app.processEvents()

        self.assertEqual(self.window._clips.order, [2, 1, 3])
        self.assertGreaterEqual(self.window.clip_panel.minimumWidth(), 300)
        self.assertTrue(self.window.clip_panel.isVisible())

    def test_strip_remove_button_deletes_selected_clip(self):
        kept = self.window._clips.add(0.0, 5.0)
        removed = self.window._clips.add(10.0, 15.0)
        self.window._refresh_clip_views()
        self.window._select_clip(removed.uid, seek=False)

        with patch(
            "lib_editor.qt_editor_actions.QMessageBox.question",
            return_value=QMessageBox.StandardButton.No,
        ):
            QTest.mouseClick(
                self.window.strip_remove_button,
                Qt.MouseButton.LeftButton,
            )
        self.assertEqual(
            self.window._clips.order, [kept.uid, removed.uid]
        )

        with patch(
            "lib_editor.qt_editor_actions.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ) as ask:
            QTest.mouseClick(
                self.window.strip_remove_button,
                Qt.MouseButton.LeftButton,
            )
        ask.assert_called_once()
        self.app.processEvents()

        self.assertEqual(self.window._clips.order, [kept.uid])
        self.assertIsNone(self.window._selected_clip_uid)

    def test_delete_key_removes_selected_clip(self):
        kept = self.window._clips.add(0.0, 5.0)
        removed = self.window._clips.add(10.0, 15.0)
        self.window._refresh_clip_views()
        self.window._select_clip(removed.uid, seek=False)
        self.window.show()
        self.app.processEvents()
        self.window.strip.setFocus()
        self.app.processEvents()

        QTest.keyClick(self.window.strip, Qt.Key.Key_Delete)
        self.app.processEvents()

        self.assertEqual(self.window._clips.order, [kept.uid])

    def test_strip_drag_reorder_updates_clip_order(self):
        first = self.window._clips.add(0.0, 5.0)
        second = self.window._clips.add(10.0, 15.0)
        third = self.window._clips.add(20.0, 25.0)
        self.window._refresh_clip_views()

        item = self.window.strip.takeItem(0)
        self.window.strip.insertItem(2, item)
        self.window.strip.order_changed.emit()

        self.assertEqual(
            self.window._clips.order,
            [second.uid, third.uid, first.uid],
        )

    def test_clip_volume_spin_updates_selected_clip(self):
        clip = self.window._clips.add(0.0, 5.0, has_audio=True)
        other = self.window._clips.add(10.0, 15.0, has_audio=True)
        self.window._refresh_clip_views()

        self.assertFalse(self.window.clip_volume_spin.isEnabled())

        self.window._select_clip(clip.uid, seek=False)
        self.assertTrue(self.window.clip_volume_spin.isEnabled())
        self.assertEqual(self.window.clip_volume_spin.value(), 100.0)

        self.window.clip_volume_spin.setValue(50.0)
        self.assertEqual(clip.volume, 0.5)
        self.assertEqual(other.volume, 1.0)
        self.assertEqual(self.window.clip_volume_slider.value(), 50)
        self.assertIn("🔊50%", self.window.clip_list.item(0).text())

        self.window.clip_volume_slider.setValue(150)
        self.assertEqual(clip.volume, 1.5)
        self.assertEqual(self.window.clip_volume_spin.value(), 150.0)

        self.window._select_clip(other.uid, seek=False)
        self.assertEqual(self.window.clip_volume_spin.value(), 100.0)
        self.assertEqual(self.window.clip_volume_slider.value(), 100)
        self.window._select_clip(clip.uid, seek=False)
        self.assertEqual(self.window.clip_volume_spin.value(), 150.0)
        self.assertEqual(self.window.clip_volume_slider.value(), 150)

    def test_waveform_bar_click_selects_clip(self):
        first = self.window._clips.add(0.0, 5.0, has_audio=True)
        second = self.window._clips.add(10.0, 15.0, has_audio=True)
        self.window._waveforms = {
            first.uid: [0.5] * 10,
            second.uid: [0.5] * 10,
        }
        self.window._refresh_clip_views()
        self.window.show()
        self.app.processEvents()

        bar = self.window.waveform_bar
        QTest.mouseClick(
            bar,
            Qt.MouseButton.LeftButton,
            pos=QPoint(round(bar.width() * 0.75), bar.height() // 2),
        )
        self.app.processEvents()

        self.assertEqual(self.window._selected_clip_uid, second.uid)

    def test_explorer_drop_adds_supported_media(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.write_bytes(b"")
            text = Path(folder) / "note.txt"
            text.write_text("x")

            with (
                patch.object(self.window, "_load_media") as load,
                patch.object(
                    self.window, "_remember_media_folder"
                ) as remember,
            ):
                self.window._add_dropped_media(
                    [str(video), str(text)]
                )

            load.assert_called_once_with(video)
            remember.assert_called_once_with(video.parent)

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(video))])
        dropped = []
        self.window.media_pool_list.files_dropped.connect(
            dropped.append
        )
        event = QDropEvent(
            QPointF(5.0, 5.0),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        self.window.media_pool_list.dropEvent(event)
        self.assertEqual(len(dropped), 1)
        self.assertEqual(
            [Path(p) for p in dropped[0]], [video]
        )

    def test_window_level_file_drop_adds_media(self):
        with patch.object(self.window, "_add_dropped_media") as add:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile("C:/media/a.mp4")])
            event = QDropEvent(
                QPointF(5.0, 5.0),
                Qt.DropAction.CopyAction,
                mime,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            self.window.dropEvent(event)
        add.assert_called_once()

    def test_music_lane_accepts_pool_music_drop(self):
        music = VideoInfo(
            Path("song.mp3"), 12.0, 0, 0, 0.0, has_audio=True
        )
        self.window._media_infos[music.path] = music

        # 레인이 비어 있으면 자동 배치
        self.window._music_dropped_on_lane(str(music.path), -1.0)
        clips = self.window.audio_controls.music_clips
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0].path, music.path)
        self.assertIsNone(clips[0].start)

        # 드롭 위치 시각에 겹침 배치
        self.window._music_dropped_on_lane(str(music.path), 5.0)
        clips = self.window.audio_controls.music_clips
        self.assertEqual(len(clips), 2)
        self.assertEqual(clips[1].start, 5.0)

    def test_music_lane_drop_rejects_lane_overflow(self):
        music = VideoInfo(
            Path("song.mp3"), 10.0, 0, 0, 0.0, has_audio=True
        )
        self.window._media_infos[music.path] = music
        from lib_editor.audio_track import MAX_MUSIC_LANES, MusicClip

        self.window.audio_controls.add_music_clips([
            MusicClip(music.path, 10.0, start=0.0)
            for _ in range(MAX_MUSIC_LANES)
        ])

        self.window._music_dropped_on_lane(str(music.path), 5.0)

        self.assertEqual(
            len(self.window.audio_controls.music_clips), MAX_MUSIC_LANES
        )

if __name__ == "__main__":
    unittest.main()
