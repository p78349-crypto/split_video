import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog

from lib_editor.clip_manager import Clip
from lib_editor.qt_editor_subtitle_dialog import SubtitleCorrectionDialog
from lib_editor.qt_editor_window import EditorWindow
from lib_editor.subtitle_cues import SubtitleCue, cues_to_srt, parse_srt
from lib_editor.video_speech_audio import build_speech_extract
from lib_editor.video_subtitle_job import create_video_subtitle_task


class VideoSubtitleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_srt_round_trip_keeps_edited_text(self):
        original = [
            SubtitleCue(1.25, 2.5, "첫 문장"),
            SubtitleCue(3.0, 4.0, "둘째\n문장"),
        ]
        parsed = parse_srt(cues_to_srt(original))
        self.assertEqual(parsed, original)

    def test_speech_extract_keeps_image_time_without_its_audio(self):
        clips = [
            Clip(1, 1.0, 3.0, source_path=Path("a.mp4"), has_audio=True),
            Clip(2, 0.0, 2.0, source_path=Path("still.png"), is_image=True),
        ]
        command, graph = build_speech_extract(
            clips, Path("speech.wav"), ffmpeg="ffmpeg"
        )
        self.assertIn("atrim=1.000:3.000", graph)
        self.assertIn("anullsrc=r=16000:cl=mono", command)
        self.assertNotIn("still.png", command)
        self.assertIn("concat=n=2:v=0:a=1", graph)

    def test_job_sends_extracted_wav_to_whisper_worker(self):
        clip = Clip(1, 0.0, 1.0, source_path=Path("a.mp4"), has_audio=True)
        with tempfile.TemporaryDirectory() as folder:
            seen = {}

            def fake_run(command, **_kwargs):
                seen["command"] = command
                Path(command[5]).write_text("1\n", encoding="utf-8")
                return type("Result", (), {
                    "returncode": 0, "stderr": ""
                })()

            with (
                patch(
                    "lib_editor.video_subtitle_job.subtitle_directory",
                    return_value=Path(folder),
                ),
                patch(
                    "lib_editor.video_subtitle_job.extract_sequence_speech"
                ) as extract,
                patch(
                    "lib_editor.video_subtitle_job.subprocess.run",
                    side_effect=fake_run,
                ),
            ):
                task, named = create_video_subtitle_task(
                    [clip], None, Path("python"), Path("model"), "ffmpeg"
                )
                self.assertEqual(task(), named)
            wav_path = Path(seen["command"][3])
            self.assertEqual(wav_path.name, "speech.wav")
            self.assertEqual(seen["command"][2], "--wav")
            self.assertEqual(seen["command"][4], "--output")
            self.assertEqual(Path(seen["command"][5]), named)
            extract.assert_called_once()

    def test_correction_dialog_applies_only_edited_cues(self):
        dialog = SubtitleCorrectionDialog([
            SubtitleCue(0.0, 1.0, "원문"),
            SubtitleCue(1.0, 2.0, "삭제"),
        ])
        dialog.table.item(0, 2).setText("고친 문장")
        dialog.table.selectRow(1)
        dialog._delete_selected()
        self.assertEqual(dialog.cues(), [SubtitleCue(0.0, 1.0, "고친 문장")])
        dialog.table.item(0, 1).setText("0")
        with patch(
            "lib_editor.qt_editor_subtitle_dialog.QMessageBox.warning"
        ):
            dialog._accept_if_valid()
        self.assertFalse(dialog.result())

    def test_generated_subtitles_require_popup_acceptance(self):
        window = EditorWindow()
        raw = Path(tempfile.mkdtemp()) / "raw.srt"
        raw.write_text(
            cues_to_srt([SubtitleCue(0.0, 1.0, "인식")]),
            encoding="utf-8",
        )
        with patch(
            "lib_editor.qt_editor_subtitle_actions.SubtitleCorrectionDialog"
        ) as dialog_type:
            dialog_type.return_value.exec.return_value = (
                QDialog.DialogCode.Rejected
            )
            window._video_subtitles_ready(raw)
        self.assertIsNone(window._subtitle_path)

        with (
            patch(
                "lib_editor.qt_editor_subtitle_actions."
                "SubtitleCorrectionDialog"
            ) as dialog_type,
            patch(
                "lib_editor.qt_editor_subtitle_actions.subtitle_directory",
                return_value=raw.parent,
            ),
        ):
            dialog_type.return_value.exec.return_value = (
                QDialog.DialogCode.Accepted
            )
            dialog_type.return_value.cues.return_value = [
                SubtitleCue(0.0, 1.2, "교정")
            ]
            window._video_subtitles_ready(raw)
        self.assertEqual(
            parse_srt(window._subtitle_path.read_text(encoding="utf-8")),
            [SubtitleCue(0.0, 1.2, "교정")],
        )
        self.assertIn("corrected", window._subtitle_path.name)
        window.close()


if __name__ == "__main__":
    unittest.main()
