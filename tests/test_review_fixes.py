import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from lib_editor.frame_extractor import extract_frame
from lib_editor.qt_editor_narration_dialog import NarrationDialog
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.whisper_worker import load_whisper_model, transcribe_wav_segments


class ReviewFixesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_subtitle_sync_shifts_srt_without_shifting_video_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "clip.mp4"
            src.write_bytes(b"v")
            srt = root / "sub.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:02,000\n안녕\n\n",
                encoding="utf-8",
            )
            out_mp4 = root / "result.mp4"
            self.window._info = None
            self.window._clips.add(0.0, 2.0, source_path=src)
            self.window._subtitle_path = srt
            self.window.sync_spin.setValue(2.0)

            called = {}

            def fake_export(clips, output, **kwargs):
                del clips
                called.update(kwargs)
                output.write_bytes(b"mp4")
                return output

            def run_sync(_title, task, on_completed, **_kw):
                on_completed(task())

            with (
                patch(
                    "lib_editor.qt_editor_playback.QFileDialog."
                    "getSaveFileName",
                    return_value=(str(out_mp4), ""),
                ),
                patch(
                    "lib_editor.qt_editor_playback.export_sequence",
                    side_effect=fake_export,
                ),
                patch.object(
                    self.window, "_start_task", side_effect=run_sync
                ),
                patch(
                    "lib_editor.qt_editor_playback.QMessageBox.information"
                ),
            ):
                self.window._export_video()

            self.assertEqual(called["sync_offset"], 0.0)
            out_srt = out_mp4.with_suffix(".srt").read_text(
                encoding="utf-8"
            )
            self.assertIn("00:00:03,000 --> 00:00:04,000", out_srt)

    def test_timeline_and_strip_show_consistent_playback_rank(self):
        first = self.window._clips.add(
            0.0, 3.0, source_path=Path("a.mp4")
        )
        second = self.window._clips.add(
            0.0, 5.0, source_path=Path("b.mp4")
        )
        self.window._clips.set_order([second.uid, first.uid])
        self.window._refresh_clip_views()

        self.assertTrue(self.window.strip.item(0).text().startswith("#1 "))
        self.assertTrue(self.window.strip.item(1).text().startswith("#2 "))
        self.assertNotIn("\n", self.window.strip.item(0).text())

    def test_narration_busy_state_locks_audio_and_delete_shortcuts(self):
        dialog = NarrationDialog(self.window)
        dialog._set_busy_state(True)
        self.assertFalse(self.window.audio_controls.isEnabled())
        self.assertFalse(self.window.waveform_bar.isEnabled())
        self.assertTrue(
            all(not sc.isEnabled() for sc in self.window._track_shortcuts)
        )
        dialog._set_busy_state(False)
        self.assertTrue(self.window.audio_controls.isEnabled())
        self.assertTrue(self.window.waveform_bar.isEnabled())
        self.assertTrue(
            all(sc.isEnabled() for sc in self.window._track_shortcuts)
        )
        dialog.close()

    def test_whisper_loader_reports_cuda_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            model_dir = Path(folder)
            (model_dir / "model.bin").write_bytes(b"bin")
            calls = []

            def fake_whisper(path, device, compute_type, **_kw):
                calls.append((path, device, compute_type))
                if device == "cuda":
                    raise RuntimeError("CUDA not available")
                return "cpu-model"

            fake_mod = types.SimpleNamespace(WhisperModel=fake_whisper)
            with (
                patch.dict(sys.modules, {"faster_whisper": fake_mod}),
                patch.dict(
                    os.environ,
                    {"VIDEO_EDITOR_WHISPER_DEVICE": ""},
                    clear=False,
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "CUDA not available"):
                    load_whisper_model(model_dir)

        self.assertEqual(calls[0][1], "cuda")
        self.assertEqual(len(calls), 1)

    def test_whisper_explicit_cuda_library_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            model_dir = Path(folder)
            (model_dir / "model.bin").touch()
            calls = []

            def fake_whisper(path, device, compute_type, **_kw):
                calls.append((device, compute_type))
                if device == "cuda":
                    raise OSError("CUDA library unavailable")
                return "cpu-model"

            with patch.dict(
                sys.modules, {"faster_whisper": types.SimpleNamespace(WhisperModel=fake_whisper)}
            ), patch.dict(os.environ, {"VIDEO_EDITOR_WHISPER_DEVICE": "cuda"}):
                with self.assertRaisesRegex(RuntimeError, "CUDA library unavailable"):
                    load_whisper_model(model_dir)
        self.assertEqual(calls, [("cuda", "int8_float16")])

    def test_whisper_lazy_gpu_failure_does_not_retry_on_cpu(self):
        calls = []
        gpu = MagicMock()
        gpu.model.device = "cuda"
        cpu = MagicMock()
        cpu.model.device = "cpu"

        def broken():
            yield "partial"
            raise RuntimeError("CUDA decode failed")

        gpu.transcribe.return_value = (broken(), None)
        cpu.transcribe.return_value = (iter(["complete"]), None)
        audio = MagicMock()
        audio.size = 10
        with patch("lib_editor.whisper_worker.read_pcm16_wav", return_value=audio), patch(
            "lib_editor.whisper_worker.load_whisper_model",
            side_effect=lambda path, force_cpu=False: calls.append(force_cpu) or cpu,
        ), patch.dict(os.environ, {"VIDEO_EDITOR_WHISPER_DEVICE": "cuda"}):
            with self.assertRaisesRegex(RuntimeError, "CUDA decode failed"):
                transcribe_wav_segments(gpu, Path("model"), Path("test.wav"))
        self.assertEqual(calls, [])

    def test_extract_frame_removes_temp_file_when_ffmpeg_fails(self):
        created = []
        real_named = tempfile.NamedTemporaryFile

        def track_temp(*args, **kwargs):
            handle = real_named(*args, **kwargs)
            created.append(Path(handle.name))
            return handle

        failed = MagicMock(returncode=1)
        with (
            patch(
                "lib_editor.frame_extractor.tempfile.NamedTemporaryFile",
                side_effect=track_temp,
            ),
            patch(
                "lib_editor.frame_extractor.subprocess.run",
                return_value=failed,
            ),
        ):
            with self.assertRaises(RuntimeError):
                extract_frame("broken.mp4", 1.0)

        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists())

    def test_source_play_label_and_larger_preview_all_button(self):
        self.window.show()
        self.app.processEvents()
        self.window._clips.add(0.0, 2.0, source_path=Path("a.mp4"))
        self.window._source_player = MagicMock()
        with patch.object(self.window, "_start_task"):
            self.window._preview_all()

        self.assertEqual(
            self.window.source_play_button.text(), "▶ 원본 재생"
        )
        self.assertGreater(
            self.window.preview_all_button.width(),
            self.window.play_selected_button.width(),
        )
        self.assertGreater(
            self.window.preview_all_button.height(),
            self.window.play_selected_button.height(),
        )
        del_btn = self.window.strip_remove_button
        norm_btn = self.window.normalize_button
        all_btn = self.window.preview_all_button
        one_btn = self.window.play_selected_button
        self.assertLess(del_btn.x(), norm_btn.x())
        self.assertLess(norm_btn.x(), all_btn.x())
        self.assertLess(all_btn.x(), one_btn.x())
        gap = norm_btn.x() - (del_btn.x() + del_btn.width())
        self.assertGreaterEqual(gap, 18)


if __name__ == "__main__":
    unittest.main()
