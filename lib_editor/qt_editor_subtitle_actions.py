# encoding: utf-8
"""Generate subtitles from sequence speech and apply user corrections."""

import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import QDialog, QMessageBox

from .ffmpeg_paths import find_ffmpeg
from .qt_editor_narration_support import (
    resolve_model,
    resolve_python,
    subtitle_directory,
)
from .qt_editor_subtitle_dialog import SubtitleCorrectionDialog
from .subtitle_cues import cues_to_srt, parse_srt
from .video_subtitle_job import (
    create_video_subtitle_task,
    resolve_voice_separation_dir,
)


class VideoSubtitleActions:
    def _set_video_subtitle_busy(self, busy: bool):
        self._video_subtitle_running = busy
        self._set_whisper_work_active(busy)
        if hasattr(self, "video_subtitle_button"):
            self.video_subtitle_button.setEnabled(not busy)
            self.video_subtitle_button.setText(
                "⏳ 자막 생성 중..." if busy else "영상 자막"
            )

    def _generate_video_subtitles(self):
        if getattr(self, "_video_subtitle_running", False):
            QMessageBox.information(
                self,
                "영상 자막",
                "영상 자막을 생성하고 있습니다. 잠시만 기다려 주세요.",
            )
            return
        if not self._ensure_whisper_ready():
            return
        clips = self._clips.clips_in_order()
        if not clips:
            QMessageBox.warning(
                self, "클립 없음", "먼저 영상 클립을 추가하세요."
            )
            return
        app_root = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1]
        )
        try:
            model_path = resolve_model(app_root)
            python_path = resolve_python(app_root)
            ffmpeg_path = find_ffmpeg()
        except (FileNotFoundError, RuntimeError) as exc:
            QMessageBox.warning(self, "Whisper 준비 필요", str(exc))
            return
        voice_sep_dir = resolve_voice_separation_dir(app_root)
        separate_vocals = (
            hasattr(self, "separate_vocals_checkbox")
            and self.separate_vocals_checkbox.isChecked()
            and voice_sep_dir is not None
        )
        task, _output = create_video_subtitle_task(
            clips,
            self._info.path if self._info else None,
            python_path,
            model_path,
            ffmpeg_path,
            separate_vocals=separate_vocals,
            voice_sep_dir=voice_sep_dir,
            whisper_session=self._whisper_session,
        )
        self._set_video_subtitle_busy(True)
        self._start_task(
            "영상 자막",
            task,
            self._video_subtitles_ready,
            on_failed=self._video_subtitle_failed,
        )
        self.statusBar().showMessage(
            "영상 자막 생성 중... (배경음 분리 → 음성 인식)"
            if separate_vocals
            else "영상 자막 생성 중... 완료되면 자막 교정 창이 열립니다."
        )

    def _video_subtitle_failed(self, message: str):
        self._set_video_subtitle_busy(False)
        self._task_failed("영상 자막", True, message)

    def _video_subtitles_ready(self, output_path: Path):
        self._set_video_subtitle_busy(False)
        cues = parse_srt(Path(output_path).read_text(encoding="utf-8"))
        dialog = SubtitleCorrectionDialog(cues, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            self.statusBar().showMessage("자막 적용을 취소했습니다.", 5000)
            return
        corrected = subtitle_directory() / (
            f"video_speech_corrected_"
            f"{datetime.now():%Y%m%d_%H%M%S_%f}.srt"
        )
        corrected.parent.mkdir(parents=True, exist_ok=True)
        corrected.write_text(
            cues_to_srt(dialog.cues()), encoding="utf-8"
        )
        self._subtitle_path = corrected
        self.subtitle_label.setText(corrected.name)
        self.statusBar().showMessage(
            f"교정한 자막을 현재 자막으로 연결했습니다: {corrected.name}",
            8000,
        )
