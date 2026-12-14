import math
import os
import struct
import tempfile
import unittest
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from lib_editor.audio_peaks import (
    DEFAULT_BUCKETS,
    _normalize_envelope,
    extract_clip_peaks,
)
from lib_editor.audio_track import MusicClip
from lib_editor.clip_manager import Clip
from lib_editor.ffmpeg_sequence import export_sequence
from lib_editor.qt_editor_music_lane import MusicLaneBar
from lib_editor.qt_editor_waveform import ClipWaveformBar
from lib_editor.video_probe import probe


class WaveformDisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_compressed_audio_keeps_dynamic_contrast(self):
        compressed = [0.30, 0.34, 0.52, 0.60, 0.31, 0.58, 0.40, 0.62]
        scaled = _normalize_envelope(compressed)
        self.assertLess(min(scaled), 0.35)
        self.assertGreater(max(scaled), 0.80)
        self.assertLess(max(scaled), 0.96)

    def test_quiet_speech_is_boosted_while_silence_stays_flat(self):
        quiet = [0.0, 0.0, 0.08, 0.16, 0.0, 0.12]
        scaled = _normalize_envelope(quiet)
        self.assertEqual(scaled[0], 0.0)
        self.assertGreater(max(scaled), 0.45)
        self.assertEqual(_normalize_envelope([0.002, 0.001]), [0.0, 0.0])

    def test_brickwall_wav_extracts_default_fine_buckets(self):
        with tempfile.TemporaryDirectory() as folder:
            wav_path = Path(folder) / "mastered.wav"
            rate = 8000
            frames = bytearray()
            for idx in range(rate * 4):
                sec = 0.55 if idx < rate * 2 else 1.0
                val = math.sin(2 * math.pi * 220 * idx / rate) * 0.6 * sec
                if idx % 150 == 0:
                    val = 0.99
                frames.extend(struct.pack("<h", int(val * 32000)))
            with wave.open(str(wav_path), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(bytes(frames))

            peaks = extract_clip_peaks(wav_path, 0.0, 4.0)

        self.assertEqual(len(peaks), DEFAULT_BUCKETS)
        self.assertLess(min(peaks), 0.45)
        self.assertGreater(max(peaks) - min(peaks), 0.35)

    def test_clip_and_music_bars_render_high_contrast_waveforms(self):
        clip = Clip(1, 0.0, 4.0, has_audio=True)
        clip_bar = ClipWaveformBar()
        clip_bar.resize(240, 48)
        clip_bar.set_state([clip], {1: [0.1, 0.85] * 20}, 1)
        clip_img = QImage(clip_bar.size(), QImage.Format.Format_ARGB32)
        clip_bar.render(clip_img)
        top_bg = clip_img.pixelColor(40, 5).lightness()
        mid_wave = clip_img.pixelColor(40, 24).lightness()
        self.assertGreater(mid_wave - top_bg, 80)

        music_bar = MusicLaneBar()
        music_bar.resize(300, 80)
        song = MusicClip(Path("노래_제목.mp3"), 10.0)
        music_bar.set_state([song], 0, {str(song.path): [0.15, 0.85] * 20})
        music_img = QImage(music_bar.size(), QImage.Format.Format_ARGB32)
        music_bar.render(music_img)
        lane_top_bg = music_img.pixelColor(220, 6).lightness()
        lane_mid_wave = music_img.pixelColor(220, 20).lightness()
        self.assertGreater(lane_mid_wave - lane_top_bg, 80)

    def test_music_lane_uses_video_duration_and_allows_overflow(self):
        bar = MusicLaneBar()
        bar.resize(200, 80)
        bar.set_video_duration(20.0)
        long_song = MusicClip(Path("long.mp3"), 60.0)
        bar.set_state([long_song], 0, {})
        self.assertEqual(bar._total_duration(), 60.0)

        shortened = long_song.with_length(30.0)
        bar.set_state([shortened], 0, {})
        self.assertEqual(bar._total_duration(), 60.0)
        self.assertIsNotNone(bar._block_at(50, 20))
        self.assertIsNone(bar._block_at(150, 20))

    def test_long_music_is_cut_to_video_length_on_export(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            still = root / "still.png"
            Image.new("RGB", (128, 72), "navy").save(still)
            music_wav = root / "long_music.wav"
            rate = 8000
            samples = struct.pack(
                f"<{rate * 4}h",
                *(int(math.sin(i * 0.2) * 12000) for i in range(rate * 4)),
            )
            with wave.open(str(music_wav), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes(samples)
            out_mp4 = root / "out.mp4"
            clips = [Clip(1, 0.0, 0.8, source_path=still, is_image=True)]
            music = [MusicClip(music_wav, 4.0, start=0.0)]
            export_sequence(
                clips, out_mp4, preview=True, music_paths=music
            )
            info = probe(out_mp4)

        self.assertAlmostEqual(info.duration, 0.8, delta=0.2)


if __name__ == "__main__":
    unittest.main()
