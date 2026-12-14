import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from lib_editor.audio_track import MusicClip
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class EditorAudioHelpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_music_controls_have_independent_volume_levels(self):
        controls = self.window.audio_controls
        self.assertIs(
            controls.parentWidget(),
            self.window.sequence_track_area.parentWidget(),
        )
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0, start=0.0),
            MusicClip(Path("b.mp3"), 10.0, start=0.0),
        ])
        controls.lane_headers.rows[0].volume_spin.setValue(60)
        controls.lane_headers.rows[1].volume_spin.setValue(125)

        effective = controls.effective_music_clips
        self.assertEqual(effective[0].volume, 0.6)
        self.assertEqual(effective[1].volume, 1.25)

    def test_multiple_music_files_append_in_selection_order(self):
        paths = [Path("first.wav"), Path("second.wav")]
        infos = [
            VideoInfo(path, 1.0, 0, 0, 0.0, has_audio=True)
            for path in paths
        ]
        with (
            patch(
                "lib_editor.qt_editor_audio_actions."
                "QFileDialog.getOpenFileNames",
                return_value=([str(path) for path in paths], ""),
            ),
            patch(
                "lib_editor.qt_editor_audio_actions.probe",
                side_effect=infos,
            ),
        ):
            self.window._add_music()

        self.assertEqual(
            [clip.path for clip in self.window.audio_controls.music_clips],
            paths,
        )

    def test_music_add_signal_opens_picker_and_appends_files(self):
        paths = [Path("first.wav"), Path("second.wav")]
        infos = [
            VideoInfo(path, 1.0, 0, 0, 0.0, has_audio=True)
            for path in paths
        ]
        with (
            patch(
                "lib_editor.qt_editor_audio_actions."
                "QFileDialog.getOpenFileNames",
                return_value=([str(path) for path in paths], ""),
            ),
            patch(
                "lib_editor.qt_editor_audio_actions.probe",
                side_effect=infos,
            ),
        ):
            self.window.audio_controls.add_music_requested.emit()

        self.assertEqual(
            [clip.path for clip in self.window.audio_controls.music_clips],
            paths,
        )

    def test_music_selection_rejects_files_without_audio(self):
        music_path = Path("silent.mp4")
        info = VideoInfo(music_path, 1.0, 64, 48, 25.0)
        with (
            patch(
                "lib_editor.qt_editor_audio_actions."
                "QFileDialog.getOpenFileNames",
                return_value=([str(music_path)], ""),
            ),
            patch(
                "lib_editor.qt_editor_audio_actions.probe",
                return_value=info,
            ),
            patch(
                "lib_editor.qt_editor_audio_actions.QMessageBox.warning"
            ),
        ):
            self.window._add_music()

        self.assertEqual(self.window.audio_controls.music_clips, [])

    def test_selected_music_volume_updates_only_selected_clip(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0),
            MusicClip(Path("b.mp3"), 20.0),
        ])
        controls.set_music_volume(0, 0.4)

        clips = controls.music_clips
        self.assertEqual(clips[0].volume, 0.4)
        self.assertEqual(clips[1].volume, 1.0)
        self.assertIn("🔊40%", controls.track_list.item(0).text())

    def test_apply_normalized_volumes_updates_clips_and_music(self):
        clip = self.window._clips.add(0.0, 5.0, has_audio=True)
        controls = self.window.audio_controls
        controls.add_music_clips([MusicClip(Path("a.mp3"), 10.0)])

        self.window._apply_normalized_volumes(
            {clip.uid: 1.6}, {0: 0.7}
        )

        self.assertEqual(clip.volume, 1.6)
        self.assertEqual(controls.music_clips[0].volume, 0.7)
        self.assertTrue(self.window.normalize_button.isEnabled())

    def test_music_start_time_and_lane_limit(self):
        controls = self.window.audio_controls
        controls.set_extra_lane_enabled(True)
        controls.add_music_clips([
            MusicClip(Path(f"m{i}.mp3"), 3.0, start=0.0)
            for i in range(3)
        ] + [MusicClip(Path("m3.mp3"), 10.0)])

        self.assertTrue(controls._apply_music_start(3, 5.0))
        self.assertEqual(controls.music_clips[3].start, 5.0)
        self.assertIn("⏱5.0s", controls.track_list.item(3).text())

        self.assertFalse(controls._apply_music_start(3, 0.0))
        self.assertEqual(controls.music_clips[3].start, 5.0)

    def test_lane_bar_click_selects_music(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0, start=0.0),
            MusicClip(Path("b.mp3"), 10.0, start=5.0),
        ])

        controls.lane_bar.music_clicked.emit(1)

        self.assertEqual(controls.selected_music_index, 1)

    def test_music_lane_shows_waveform_and_hides_name_list(self):
        controls = self.window.audio_controls
        requests = []
        controls.music_peaks_needed.connect(
            lambda path, duration: requests.append((path, duration))
        )
        music = MusicClip(Path("a.mp3"), 10.0)
        controls.add_music_clips([music])

        self.assertIn((str(music.path), 10.0), requests)
        controls.set_music_peaks(str(music.path), [0.5] * 10)
        self.assertEqual(
            controls.lane_bar._peaks[str(music.path)], [0.5] * 10
        )
        self.assertTrue(controls.track_list.isHidden())

    def test_lane_drag_moves_long_music_file(self):
        controls = self.window.audio_controls
        controls.set_extra_lane_enabled(True)
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 82.0, start=0.0),
            MusicClip(Path("b.mp3"), 125.0, start=0.0),
            MusicClip(Path("long.mp3"), 600.0),
        ])
        controls.track_list.setCurrentRow(2)
        bar = controls.lane_bar
        bar.resize(725, 80)
        # long.mp3: 자동 배치 → 125초부터, 총 길이 725초 → 1px=1초

        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(400.0, 20.0),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        bar.mousePressEvent(press)
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(335.0, 20.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        bar.mouseMoveEvent(move)

        self.assertEqual(controls.music_clips[2].start, 60.0)

    def test_lane_block_drag_moves_music_start(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0, start=0.0),
            MusicClip(Path("b.mp3"), 10.0, start=20.0),
        ])
        controls.track_list.setCurrentRow(1)
        bar = controls.lane_bar
        bar.resize(300, 40)

        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(250.0, 10.0),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        bar.mousePressEvent(press)
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(150.0, 10.0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        bar.mouseMoveEvent(move)

        self.assertEqual(controls.music_clips[1].start, 10.0)
        self.assertIn("⏱10.0s", controls.track_list.item(1).text())

    def test_lane_block_double_click_resets_to_auto(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0, start=0.0),
            MusicClip(Path("b.mp3"), 10.0, start=20.0),
        ])
        controls.track_list.setCurrentRow(1)

        controls._on_lane_block_reset(1)

        self.assertIsNone(controls.music_clips[1].start)

    def test_lane_block_resize_trims_music_length(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0, start=0.0),
        ])

        controls._on_lane_block_resized(0, 4.0)

        clip = controls.music_clips[0]
        self.assertEqual(clip.length, 4.0)
        self.assertEqual(clip.play_duration, 4.0)
        self.assertIn("✂4.0s", controls.track_list.item(0).text())

        # 파일 길이보다 길게 늘리면 전체 길이로 복귀
        controls._on_lane_block_resized(0, 50.0)
        self.assertIsNone(controls.music_clips[0].length)

    def test_lane_block_drag_ignores_lane_overflow(self):
        controls = self.window.audio_controls
        controls.set_extra_lane_enabled(True)
        controls.add_music_clips([
            MusicClip(Path(f"m{i}.mp3"), 10.0, start=0.0)
            for i in range(3)
        ] + [MusicClip(Path("m3.mp3"), 10.0, start=20.0)])

        controls._on_lane_block_moved(3, 0.0)

        self.assertEqual(controls.music_clips[3].start, 20.0)

    def test_media_pool_drop_routes_video_and_music(self):
        window = self.window
        video = VideoInfo(
            Path("clip.mp4"), 8.0, 640, 360, 30.0, has_audio=True
        )
        music = VideoInfo(
            Path("song.mp3"), 12.0, 0, 0, 0.0, has_audio=True
        )
        window._media_infos[video.path] = video
        window._media_infos[music.path] = music
        existing = window._clips.add(0.0, 3.0)

        window._media_dropped_on_strip(str(video.path), 0)
        self.assertEqual(len(window._clips), 2)
        dropped_uid = window._clips.order[0]
        self.assertNotEqual(dropped_uid, existing.uid)
        dropped = window._clips.get(dropped_uid)
        self.assertEqual(dropped.source_path, video.path)
        self.assertEqual(dropped.end, 8.0)

        window._media_dropped_on_strip(str(music.path), 1)
        clips = window.audio_controls.music_clips
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0].path, music.path)
        self.assertEqual(len(window._clips), 2)

        window._media_dropped_on_music(str(video.path), 0)
        self.assertEqual(len(window.audio_controls.music_clips), 1)
        window._media_dropped_on_music(str(music.path), 0)
        self.assertEqual(len(window.audio_controls.music_clips), 2)

    def test_music_drag_reorder_updates_track_order(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("a.mp3"), 10.0),
            MusicClip(Path("b.mp3"), 20.0),
            MusicClip(Path("c.mp3"), 30.0),
        ])

        item = controls.track_list.takeItem(0)
        controls.track_list.insertItem(2, item)
        controls.track_list.order_changed.emit()

        self.assertEqual(
            [clip.path.name for clip in controls.music_clips],
            ["b.mp3", "c.mp3", "a.mp3"],
        )

    def test_replacing_and_reordering_only_changes_selected_clip(self):
        controls = self.window.audio_controls
        paths = [Path("first.wav"), Path("second.wav")]
        clips = [
            MusicClip(path, 2.0)
            for path in paths
        ]
        controls.add_music_clips(clips)
        controls.track_list.setCurrentRow(0)

        replacement = Path("replacement.wav")
        info = VideoInfo(replacement, 3.0, 0, 0, 0.0, has_audio=True)
        with (
            patch(
                "lib_editor.qt_editor_audio_actions."
                "QFileDialog.getOpenFileName",
                return_value=(str(replacement), ""),
            ),
            patch(
                "lib_editor.qt_editor_audio_actions.probe",
                return_value=info,
            ),
        ):
            self.window._replace_music()

        controls.move_selected_music(1)
        self.assertEqual(
            [clip.path for clip in controls.music_clips],
            [paths[1], replacement],
        )
        controls.remove_selected_music()
        self.assertEqual(
            [clip.path for clip in controls.music_clips],
            [paths[1]],
        )

    def test_help_button_opens_the_usage_guide(self):
        with (
            patch("lib_editor.qt_editor_help.QDialog.exec"),
            patch(
                "lib_editor.qt_editor_help.QPlainTextEdit.setPlainText"
            ) as set_text,
        ):
            self.window._show_help()

        self.assertIn("음악 트랙", set_text.call_args.args[0])


if __name__ == "__main__":
    unittest.main()

