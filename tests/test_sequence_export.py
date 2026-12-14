import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from lib_editor.audio_normalize import (
    gain_for_target,
    measure_mean_volume,
)
from lib_editor.audio_peaks import extract_clip_peaks
from lib_editor.audio_track import MusicClip
from lib_editor.clip_manager import Clip
from lib_editor.ffmpeg_audio import prepare_music_track
from lib_editor.ffmpeg_paths import find_ffmpeg
from lib_editor.ffmpeg_sequence import export_sequence
from lib_editor.frame_extractor import extract_frame
from lib_editor.video_probe import probe, probe_image


class SequenceExportTests(unittest.TestCase):
    def test_image_probe_and_frame_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "still.png"
            Image.new("RGB", (800, 600), "blue").save(path)

            info = probe_image(path)
            frame = extract_frame(path, 0.0, 200, 100)

        self.assertTrue(info.is_image)
        self.assertEqual((info.width, info.height), (800, 600))
        self.assertEqual((frame.width, frame.height), (133, 100))

    def test_preview_caps_resolution_without_changing_final_export(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            final = root / "final.mp4"
            preview = root / "preview.mp4"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "color=c=red:s=1920x1080:r=25:d=1",
                    "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )
            clip = Clip(1, 0.0, 0.5, source_path=source)

            export_sequence([clip], final)
            export_sequence([clip], preview, preview=True)
            final_info = probe(final)
            preview_info = probe(preview)

        self.assertEqual((final_info.width, final_info.height), (1920, 1080))
        self.assertEqual(
            (preview_info.width, preview_info.height), (1280, 720)
        )

    def test_export_normalizes_video_and_still_image_to_mp4(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            still = root / "still.png"
            output = root / "sequence.mp4"
            Image.new("RGB", (80, 60), "blue").save(still)
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=red:s=64x48:r=25:d=1",
                    "-f", "lavfi", "-i", "color=c=blue:s=64x48:r=25:d=1",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[outv]",
                    "-map", "[outv]",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )
            clips = [
                Clip(1, 1.0, 1.8, source_path=source),
                Clip(2, 0.0, 0.7, source_path=still, is_image=True),
            ]

            export_sequence(clips, output)
            info = probe(output)
            first_frame = extract_frame(output, 0.2, 64, 48)
            output_created = output.is_file()

        self.assertTrue(output_created)
        self.assertEqual((info.width, info.height), (64, 48))
        self.assertTrue(info.has_audio)
        red, green, blue = first_frame.getpixel((32, 24))
        self.assertGreater(blue, red)
        self.assertGreater(info.duration, 1.3)
        self.assertLess(info.duration, 1.8)

    def test_short_music_loops_to_fill_the_export(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "silent.mp4"
            music = root / "music.wav"
            second_music = root / "second_music.wav"
            output = root / "with_music.mp4"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "color=c=black:s=64x48:r=25:d=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=48000:duration=0.2",
                    "-c:a", "pcm_s16le", "-y", str(music),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=660:sample_rate=48000:duration=0.3",
                    "-c:a", "pcm_s16le", "-y", str(second_music),
                ],
                check=True,
                capture_output=True,
            )

            export_sequence(
                [Clip(1, 0.0, 1.0, source_path=source)],
                output,
                music_paths=[music, second_music],
                source_volume=0.0,
                music_volume=0.5,
            )
            info = probe(output)
            tail = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-ss", "0.8", "-i", str(output), "-t", "0.1",
                    "-map", "0:a:0", "-ac", "1", "-f", "s16le",
                    "pipe:1",
                ],
                check=True,
                capture_output=True,
            ).stdout
            samples = struct.unpack(
                f"<{len(tail) // 2}h", tail[:len(tail) // 2 * 2]
            )

        self.assertTrue(info.has_audio)
        self.assertAlmostEqual(info.duration, 1.0, delta=0.1)
        self.assertGreater(max(abs(sample) for sample in samples), 100)

    def test_music_tracks_join_with_a_crossfade(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            music_paths = [root / "first.wav", root / "second.wav"]
            for path, frequency in zip(music_paths, (440, 880)):
                subprocess.run(
                    [
                        ffmpeg, "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i",
                        f"sine=frequency={frequency}:sample_rate=48000:"
                        "duration=0.6",
                        "-c:a", "pcm_s16le", "-y", str(path),
                    ],
                    check=True,
                    capture_output=True,
                )
            joined = root / "joined.m4a"

            prepare_music_track(
                ffmpeg,
                music_paths,
                joined,
                crossfade_duration=0.5,
            )
            info = probe(joined)

        self.assertTrue(info.has_audio)
        self.assertAlmostEqual(info.duration, 0.7, delta=0.1)

    def test_source_volume_can_mute_original_audio(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            output = root / "muted.mp4"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "color=c=black:s=64x48:r=25:d=0.6",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )

            export_sequence(
                [Clip(1, 0.0, 0.6, source_path=source, has_audio=True)],
                output,
                source_volume=0.0,
            )
            decoded = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-i", str(output), "-map", "0:a:0", "-ac", "1",
                    "-f", "s16le", "pipe:1",
                ],
                check=True,
                capture_output=True,
            ).stdout
            samples = struct.unpack(
                f"<{len(decoded) // 2}h",
                decoded[:len(decoded) // 2 * 2],
            )

        self.assertTrue(samples)
        self.assertLess(max(abs(sample) for sample in samples), 100)

    def test_clip_volume_can_mute_single_clip(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            output = root / "clip_muted.mp4"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "color=c=black:s=64x48:r=25:d=0.6",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )

            export_sequence(
                [
                    Clip(
                        1, 0.0, 0.6,
                        source_path=source,
                        has_audio=True,
                        volume=0.0,
                    ),
                ],
                output,
            )
            decoded = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-i", str(output), "-map", "0:a:0", "-ac", "1",
                    "-f", "s16le", "pipe:1",
                ],
                check=True,
                capture_output=True,
            ).stdout
            samples = struct.unpack(
                f"<{len(decoded) // 2}h",
                decoded[:len(decoded) // 2 * 2],
            )

        self.assertTrue(samples)
        self.assertLess(max(abs(sample) for sample in samples), 100)

    def test_clip_volume_outside_range_is_rejected(self):
        clip = Clip(
            1, 0.0, 1.0,
            source_path=Path("source.mp4"),
            has_audio=True,
            volume=2.5,
        )
        with self.assertRaises(ValueError):
            export_sequence([clip], Path("unused.mp4"))

    def test_music_clip_volume_applies_when_joining(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            music = root / "tone.m4a"
            track = root / "track.m4a"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.6",
                    "-c:a", "aac", "-y", str(music),
                ],
                check=True,
                capture_output=True,
            )

            prepare_music_track(
                ffmpeg,
                [MusicClip(music, 0.6, volume=0.0)],
                track,
                0.5,
            )
            decoded = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-i", str(track), "-map", "0:a:0", "-ac", "1",
                    "-f", "s16le", "pipe:1",
                ],
                check=True,
                capture_output=True,
            ).stdout
            samples = struct.unpack(
                f"<{len(decoded) // 2}h",
                decoded[:len(decoded) // 2 * 2],
            )

        self.assertTrue(samples)
        self.assertLess(max(abs(sample) for sample in samples), 100)

    def test_normalization_gain_math(self):
        self.assertAlmostEqual(
            gain_for_target(-26.0, -20.0), 2.0, places=2
        )
        self.assertAlmostEqual(
            gain_for_target(-14.0, -20.0), 0.5, places=2
        )
        self.assertAlmostEqual(
            gain_for_target(-20.0, -20.0), 1.0, places=2
        )
        self.assertEqual(gain_for_target(-60.0, -20.0), 2.0)

    def test_mean_volume_measurement_on_real_audio(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tone = root / "tone.m4a"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.6",
                    "-c:a", "aac", "-y", str(tone),
                ],
                check=True,
                capture_output=True,
            )
            mean = measure_mean_volume(tone, 0.0, 0.6)
            missing = measure_mean_volume(
                root / "missing.mp4", 0.0, 0.6
            )

        self.assertIsNotNone(mean)
        self.assertLess(mean, 0.0)
        self.assertIsNone(missing)

    def test_placed_music_starts_at_requested_time(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "silent.mp4"
            music = root / "tone.m4a"
            output = root / "placed.mp4"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "color=c=black:s=64x48:r=25:d=1.2",
                    "-f", "lavfi", "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=48000",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", "-y", str(source),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.5",
                    "-c:a", "aac", "-y", str(music),
                ],
                check=True,
                capture_output=True,
            )

            export_sequence(
                [Clip(1, 0.0, 1.2, source_path=source, has_audio=True)],
                output,
                music_paths=[
                    MusicClip(music, 0.5, volume=1.0, start=0.6),
                ],
                music_volume=1.0,
            )
            decoded = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-i", str(output), "-map", "0:a:0", "-ac", "1",
                    "-ar", "48000", "-f", "s16le", "pipe:1",
                ],
                check=True,
                capture_output=True,
            ).stdout
            samples = struct.unpack(
                f"<{len(decoded) // 2}h",
                decoded[:len(decoded) // 2 * 2],
            )

        head = samples[:int(48000 * 0.4)]
        tail = samples[int(48000 * 0.7):int(48000 * 1.0)]
        self.assertTrue(head)
        self.assertTrue(tail)
        self.assertLess(max(abs(s) for s in head), 100)
        self.assertGreater(max(abs(s) for s in tail), 500)

    def test_audio_peaks_reflect_signal_level(self):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            loud = root / "loud.m4a"
            silent = root / "silent.m4a"
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=0.6",
                    "-c:a", "aac", "-y", str(loud),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=48000",
                    "-t", "0.6", "-c:a", "aac", "-y", str(silent),
                ],
                check=True,
                capture_output=True,
            )

            loud_peaks = extract_clip_peaks(loud, 0.0, 0.6, buckets=20)
            silent_peaks = extract_clip_peaks(
                silent, 0.0, 0.6, buckets=20
            )
            missing = extract_clip_peaks(
                root / "missing.mp4", 0.0, 0.6
            )

        self.assertTrue(loud_peaks)
        self.assertGreater(max(loud_peaks), 0.1)
        self.assertTrue(silent_peaks)
        self.assertLess(max(silent_peaks), 0.01)
        self.assertEqual(missing, [])
