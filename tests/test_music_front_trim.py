import math
import os
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from lib_editor.audio_peaks import extract_clip_peaks
from lib_editor.audio_track import MusicClip
from lib_editor.clip_manager import Clip
from lib_editor.ffmpeg_sequence import export_sequence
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


class MusicFrontTrimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()
        self.window.audio_controls.music_peaks_needed.disconnect()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_left_edge_drag_trims_and_restores_front_of_music(self):
        controls = self.window.audio_controls
        controls.add_music_clips([MusicClip(Path("song.mp3"), 20.0)])
        bar = controls.lane_bar
        bar.set_video_duration(20.0)
        bar.resize(200, 80)  # 10px = 1초

        # 왼쪽 가장자리(x=2)를 잡고 60px(6.0초)로 끌어 앞부분 6초 제거
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, 2.0, 20.0)
        )
        bar.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 60.0, 20.0))
        bar.mouseReleaseEvent(
            _mouse(QEvent.Type.MouseButtonRelease, 60.0, 20.0, held=False)
        )

        trimmed = controls.music_clips[0]
        self.assertEqual(trimmed.offset, 6.0)
        self.assertEqual(trimmed.start, 6.0)
        self.assertEqual(trimmed.play_duration, 14.0)
        self.assertIn("⏭+6.0s", controls.track_list.item(0).text())

        # 왼쪽 가장자리를 다시 왼쪽(40px=4.0초)으로 끌면 앞부분이 복원됨
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, 60.0, 20.0)
        )
        bar.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 40.0, 20.0))
        bar.mouseReleaseEvent(
            _mouse(QEvent.Type.MouseButtonRelease, 40.0, 20.0, held=False)
        )
        restored = controls.music_clips[0]
        self.assertEqual(restored.offset, 4.0)
        self.assertEqual(restored.start, 4.0)
        self.assertEqual(restored.play_duration, 16.0)

        # 몸통 가운데(x=120)를 끌어 0초 위치로 당기면 앞자름(4초)은 유지
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, 120.0, 20.0)
        )
        bar.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 80.0, 20.0))
        bar.mouseReleaseEvent(
            _mouse(QEvent.Type.MouseButtonRelease, 80.0, 20.0, held=False)
        )
        moved = controls.music_clips[0]
        self.assertEqual(moved.start, 0.0)
        self.assertEqual(moved.offset, 4.0)
        self.assertEqual(moved.play_duration, 16.0)

        # 다시 오른쪽 끝(x=160)도 10초로 줄이면 4~14초 구간(10초)만 남음
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, 160.0, 20.0)
        )
        bar.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 100.0, 20.0))
        bar.mouseReleaseEvent(
            _mouse(QEvent.Type.MouseButtonRelease, 100.0, 20.0, held=False)
        )
        both = controls.music_clips[0]
        self.assertEqual(both.offset, 4.0)
        self.assertEqual(both.length, 10.0)
        self.assertEqual(both.play_duration, 10.0)

    def test_front_trimmed_music_skips_silent_intro_in_export(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            still = root / "still.png"
            Image.new("RGB", (128, 72), "black").save(still)
            intro_wav = root / "intro_then_tone.wav"
            rate = 8000
            # 앞 1.2초는 완전 무음, 1.2~3.0초는 큰 440Hz 소리
            frames = bytearray()
            for idx in range(rate * 3):
                sec = idx / rate
                amp = (
                    0
                    if sec < 1.2
                    else int(math.sin(2 * math.pi * 440 * sec) * 26000)
                )
                frames.extend(struct.pack("<h", amp))
            with wave.open(str(intro_wav), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(bytes(frames))

            clips = [Clip(1, 0.0, 1.0, source_path=still, is_image=True)]
            placed_out = root / "placed.mp4"
            seq_out = root / "sequential.mp4"
            placed_song = MusicClip(
                intro_wav, 3.0, volume=1.5, start=0.0, offset=1.4
            )
            seq_song = MusicClip(
                intro_wav, 3.0, volume=1.5, start=None, offset=1.4
            )
            export_sequence(
                clips, placed_out, preview=True,
                music_paths=[placed_song], music_volume=1.0,
            )
            export_sequence(
                clips, seq_out, preview=True,
                music_paths=[seq_song], music_volume=1.0,
            )

            placed_early = extract_clip_peaks(
                placed_out, 0.0, 0.5, buckets=10
            )
            seq_early = extract_clip_peaks(
                seq_out, 0.0, 0.5, buckets=10
            )

        self.assertGreater(max(placed_early), 0.25)
        self.assertGreater(max(seq_early), 0.25)

    def test_preview_all_includes_added_music_and_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            still = root / "still.png"
            Image.new("RGB", (128, 72), "black").save(still)
            music_wav = root / "bgm.wav"
            rate = 8000
            samples = struct.pack(
                f"<{rate * 2}h",
                *(int(math.sin(i * 0.25) * 24000) for i in range(rate * 2)),
            )
            with wave.open(str(music_wav), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(samples)

            self.window._clips.add(
                0.0, 1.0, source_path=still, is_image=True
            )
            clips = self.window._clips.clips_in_order()
            key_without_music = self.window._sequence_cache_key(
                clips, "all", 0.0
            )
            self.window.audio_controls.add_music_clips(
                [MusicClip(music_wav, 2.0, volume=1.5)]
            )
            row0 = self.window.audio_controls.lane_headers.rows[0]
            row0.volume_spin.setValue(100)
            key_with_music = self.window._sequence_cache_key(
                clips, "all", 0.0
            )
            self.assertNotEqual(key_without_music, key_with_music)

            self.window._source_player = Mock()
            captured = {}

            def run_sync(_title, task, on_completed, **_kwargs):
                captured["result"] = task()
                on_completed(captured["result"])

            with patch.object(
                self.window, "_start_task", side_effect=run_sync
            ):
                self.window._preview_all()

            preview_mp4, _temp_dir = captured["result"]
            preview_peaks = extract_clip_peaks(
                preview_mp4, 0.0, 0.8, buckets=12
            )

        self.assertGreater(max(preview_peaks), 0.2)

    def test_back_trim_shrinks_block_visually_and_leaves_silence_tail(self):
        controls = self.window.audio_controls
        controls.add_music_clips([
            MusicClip(Path("first.mp3"), 20.0),
            MusicClip(Path("second.mp3"), 20.0),
        ])
        bar = controls.lane_bar
        bar.resize(200, 80)  # 총 40초 -> 5px = 1초
        # 첫 곡 오른쪽 끝(20초=100px)을 8초(40px)로 줄여도 둘째 곡은 20초에 고정되어 빈 구간 유지
        bar.mousePressEvent(
            _mouse(QEvent.Type.MouseButtonPress, 98.0, 20.0)
        )
        bar.mouseMoveEvent(_mouse(QEvent.Type.MouseMove, 40.0, 20.0))
        bar.mouseReleaseEvent(
            _mouse(QEvent.Type.MouseButtonRelease, 40.0, 20.0, held=False)
        )
        self.assertEqual(controls.music_clips[0].play_duration, 8.0)
        self.assertEqual(controls.music_clips[1].start, 20.0)
        self.assertIsNone(bar._block_at(70.0, 20.0))

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            still = root / "still.png"
            Image.new("RGB", (128, 72), "black").save(still)
            tone_wav = root / "tone.wav"
            rate = 8000
            samples = struct.pack(
                f"<{rate * 2}h",
                *(int(math.sin(i * 0.25) * 24000) for i in range(rate * 2)),
            )
            with wave.open(str(tone_wav), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(samples)
            out_mp4 = root / "no_tail_music.mp4"
            export_sequence(
                [Clip(1, 0.0, 1.8, source_path=still, is_image=True)],
                out_mp4,
                preview=True,
                music_paths=[MusicClip(tone_wav, 2.0, length=0.6)],
                music_volume=1.0,
            )
            early = extract_clip_peaks(out_mp4, 0.0, 0.4, buckets=8)
            tail = extract_clip_peaks(out_mp4, 1.0, 0.6, buckets=8)

        self.assertGreater(max(early), 0.2)
        self.assertLess(max(tail), 0.01)


if __name__ == "__main__":
    unittest.main()
