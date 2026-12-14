import os
from pathlib import Path
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtWidgets import QMessageBox

from lib_editor.gpu_work_lock import exclusive_gpu_work
from lib_editor.qt_editor_narration_dialog import NarrationDialog
from lib_editor.qt_editor_whisper_session import WhisperSession
from lib_editor.qt_editor_window import EditorWindow


_FAKE_WHISPER = """
import os
from types import SimpleNamespace

class WhisperModel:
    def __init__(self, path, device, compute_type, **kwargs):
        if device == "cuda" and os.environ.get("TEST_GPU_LOAD_FAILURE"):
            raise RuntimeError("GPU unavailable")
        self.model = SimpleNamespace(device=device)

    def transcribe(self, audio, **kwargs):
        device = self.model.device
        def segments():
            if len(audio) < 16000 and device == "cuda":
                yield SimpleNamespace(start=0.0, end=0.5, text="partial")
                raise RuntimeError("GPU inference failed")
            if len(audio) < 16000:
                yield SimpleNamespace(start=0.0, end=1.0, text="complete")
        return segments(), SimpleNamespace(language="ko")
"""

_FAKE_NUMPY = """
float32 = object()
int16 = object()
class Array:
    def __init__(self, size):
        self.size = size
    def __len__(self):
        return self.size
    def astype(self, dtype):
        return self
    def __truediv__(self, value):
        return self
def zeros(size, dtype=None):
    return Array(size)
def frombuffer(data, dtype=None):
    return Array(len(data) // 2)
"""


class WhisperSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "faster_whisper.py").write_text(_FAKE_WHISPER, encoding="utf-8")
        (self.root / "numpy.py").write_text(_FAKE_NUMPY, encoding="utf-8")
        self.model = self.root / "model"
        self.model.mkdir()
        (self.model / "model.bin").touch()
        self.wav = self.root / "input.wav"
        with wave.open(str(self.wav), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(b"\0\0" * 3200)
        self.env = patch.dict(os.environ, {
            "PYTHONPATH": str(self.root),
            "VIDEO_EDITOR_WHISPER_DEVICE": "",
            "TEST_GPU_LOAD_FAILURE": "",
        })
        self.env.start()
        self.session = WhisperSession(Path(__file__).resolve().parents[1])

    def tearDown(self):
        self.session.stop()
        self.env.stop()
        self.temp.cleanup()

    def test_gpu_load_failure_does_not_start_cpu(self):
        os.environ["TEST_GPU_LOAD_FAILURE"] = "1"
        with self.assertRaisesRegex(RuntimeError, "GPU unavailable"):
            self.session.start(Path(sys.executable), self.model)
        self.assertIsNone(self.session.process)
        self.assertIsNone(self.session.device)

    def test_explicit_cpu_still_works(self):
        os.environ["VIDEO_EDITOR_WHISPER_DEVICE"] = "cpu"
        self.session.start(Path(sys.executable), self.model)
        self.assertEqual(self.session.device, "cpu")

    def test_gpu_inference_failure_does_not_retry_on_cpu(self):
        self.session.start(Path(sys.executable), self.model)
        self.assertEqual(self.session.device, "cuda")
        if os.name == "nt":
            with exclusive_gpu_work("another task"):
                pass
        output = self.root / "out.srt"
        with self.assertRaisesRegex(RuntimeError, "GPU inference failed"):
            self.session.run({"action": "video", "wav": str(self.wav), "output": str(output)})
        self.assertIsNone(self.session.device)
        self.assertFalse(output.exists())
        if os.name == "nt":
            with exclusive_gpu_work("another task"):
                pass

    def test_buttons_require_model_and_display_status(self):
        window = EditorWindow()
        try:
            self.assertEqual(window.whisper_status.text(), "Whisper: 꺼짐")
            with patch("lib_editor.qt_editor_window.QMessageBox.information") as info:
                window._generate_video_subtitles()
                window._open_narration_dialog()
            self.assertEqual(info.call_count, 2)
            self.assertIn("모델 실행", info.call_args.args[2])
            window._whisper_state_changed("cuda", "")
            self.assertEqual(window.whisper_status.text(), "Whisper: GPU 준비")
            self.assertEqual(window.whisper_button.text(), "모델 종료")
        finally:
            window.close()

    def test_failed_narration_remains_available_for_retry(self):
        window = EditorWindow()
        dialog = NarrationDialog(window)
        dialog._session_dir = tempfile.TemporaryDirectory()
        folder = Path(dialog._session_dir.name)
        (folder / "recording.raw").write_bytes(b"audio")
        dialog._pending_segments = [object()]
        try:
            with patch("lib_editor.qt_editor_narration_dialog.QMessageBox.critical"):
                dialog._transcription_failed("failed")
            self.assertTrue((folder / "recording.raw").is_file())
            self.assertFalse(dialog.retry_button.isHidden())
            with patch(
                "lib_editor.qt_editor_narration_lifecycle.QMessageBox.question",
                return_value=QMessageBox.StandardButton.No,
            ):
                self.assertFalse(dialog.close())
            self.assertTrue((folder / "recording.raw").is_file())
            with patch(
                "lib_editor.qt_editor_narration_lifecycle.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Yes,
            ):
                self.assertTrue(dialog.close())
            self.assertFalse(folder.exists())
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
