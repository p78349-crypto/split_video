import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QApplication

from lib_editor.narration_audio import CaptureSegment
from lib_editor.qt_editor_narration_dialog import NarrationDialog
from lib_editor.qt_editor_narration_recording import (
    NarrationRecordingSession,
)
from lib_editor.qt_editor_narration_support import MODEL_ENV, resolve_model
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.whisper_worker import build_srt


class FakePlayer:
    def __init__(self):
        self.position_ms = 0
        self.playing = False

    def position(self):
        return self.position_ms

    def play(self):
        self.playing = True

    def pause(self):
        self.playing = False


class FakeCapture:
    def __init__(self, device, parent):
        del device, parent
        self.start_seconds = 0.0
        self.paths = []

    def start_segment(self, raw_path, start_seconds):
        self.paths.append(raw_path)
        self.start_seconds = start_seconds

    def finish_segment(self):
        return CaptureSegment(
            self.paths[-1],
            self.start_seconds,
            48000,
            1,
            "s16",
            "le",
            1024,
        )

    def close(self):
        pass


class NarrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pause_resume_segments_keep_sequence_offsets(self):
        player = FakePlayer()
        parent = QObject()
        with tempfile.TemporaryDirectory() as folder:
            with patch(
                "lib_editor.qt_editor_narration_recording.MicrophoneCapture",
                FakeCapture,
            ):
                session = NarrationRecordingSession(
                    object(), player, Path(folder), parent
                )
                player.position_ms = 2750
                session.pause()
                player.position_ms = 4900
                session.resume()
                segments = session.stop()

        self.assertEqual(
            [segment.start_seconds for segment in segments],
            [0.0, 4.9],
        )
        self.assertFalse(player.playing)

    def test_srt_sorts_cues_and_clamps_empty_duration(self):
        text = build_srt(
            [
                {"start": 2.2, "end": 2.0, "text": " 두 번째 "},
                {"start": -1.0, "end": 0.0, "text": " 첫 번째 "},
                {"start": 3.0, "end": 4.0, "text": "   "},
            ]
        )
        self.assertEqual(
            text,
            "1\n00:00:00,000 --> 00:00:00,100\n첫 번째\n\n"
            "2\n00:00:02,200 --> 00:00:02,300\n두 번째\n\n",
        )

    def test_model_resolution_prefers_app_local_deployment_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            app_root = Path(folder) / "VideoEditor"
            model_path = Path(folder) / "faster-whisper-large-v3-turbo"
            model_path.mkdir()
            for name in (
                "model.bin",
                "tokenizer.json",
                "vocabulary.json",
                "preprocessor_config.json",
            ):
                (model_path / name).touch()
            with patch.dict(os.environ, {MODEL_ENV: ""}):
                selected = resolve_model(app_root)

        self.assertEqual(selected, model_path)

    def test_explicit_model_override_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            app_root = Path(folder) / "VideoEditor"
            model_path = Path(folder) / "custom-model"
            model_path.mkdir()
            for name in (
                "model.bin",
                "tokenizer.json",
                "vocabulary.json",
                "preprocessor_config.json",
            ):
                (model_path / name).touch()
            with patch.dict(os.environ, {MODEL_ENV: str(model_path)}):
                selected = resolve_model(app_root)
        self.assertEqual(selected, model_path)

    def test_missing_turbo_does_not_fall_back_to_old_model(self):
        with tempfile.TemporaryDirectory() as folder:
            app_root = Path(folder) / "VideoEditor"
            old_model = Path(folder) / "faster-whisper-large-v3"
            old_model.mkdir()
            for name in (
                "model.bin",
                "tokenizer.json",
                "vocabulary.json",
                "preprocessor_config.json",
            ):
                (old_model / name).touch()
            with patch.dict(os.environ, {MODEL_ENV: ""}), patch(
                "lib_editor.qt_editor_narration_support._DEV_USB_WHISPER",
                Path(folder) / "missing-turbo",
            ):
                with self.assertRaises(FileNotFoundError):
                    resolve_model(app_root)

    def test_generated_subtitle_does_not_replace_manual_file(self):
        window = EditorWindow()
        dialog = NarrationDialog(window)
        with tempfile.TemporaryDirectory() as folder:
            manual = Path(folder) / "manual.srt"
            generated = Path(folder) / "generated.srt"
            manual.write_text("manual", encoding="utf-8")
            generated.write_text("generated", encoding="utf-8")

            dialog._transcription_ready(generated)

            self.assertEqual(manual.read_text(encoding="utf-8"), "manual")
            self.assertEqual(window._subtitle_path, generated)
            self.assertEqual(
                window.subtitle_label.text(), generated.name
            )
        dialog.close()
        window.close()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
