# encoding: utf-8
"""Music-track file actions (add/replace/remove) for the editor."""

from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QMessageBox

from .audio_track import MusicClip
from .video_probe import probe

AUDIO_FILE_FILTER = (
    "오디오 파일 (*.mp3 *.m4a *.aac *.wav *.flac *.ogg *.opus *.wma);;"
    "전체 파일 (*.*)"
)


class AudioActions:
    def _add_music(self):
        initial = str(self._info.path.parent) if self._info else ""
        paths, _ = QFileDialog.getOpenFileNames(
            self, "음악 파일 추가", initial, AUDIO_FILE_FILTER
        )
        if not paths:
            return
        self._add_music_paths(paths)

    def _add_music_paths(self, paths: list[str]):
        clips = self._probe_music_files(paths)
        if clips is None:
            return
        self.audio_controls.add_music_clips(clips)
        self.statusBar().showMessage(
            f"음악 {len(clips)}개를 트랙 끝에 추가했습니다.", 5000
        )

    def _replace_music(self):
        if self.audio_controls.selected_music_index < 0:
            return
        initial = str(self._info.path.parent) if self._info else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "선택한 음악 교체", initial, AUDIO_FILE_FILTER
        )
        if not path:
            return
        clips = self._probe_music_files([path])
        if clips is None:
            return
        self.audio_controls.replace_selected_music(clips[0])
        self.statusBar().showMessage(
            f"음악을 교체했습니다: {Path(path).name}", 5000
        )

    def _remove_music(self):
        self.audio_controls.remove_selected_music()

    def _move_music_up(self):
        self.audio_controls.move_selected_music(-1)

    def _move_music_down(self):
        self.audio_controls.move_selected_music(1)

    def _clear_music(self):
        self.audio_controls.clear_music()

    def _probe_music_files(
        self,
        paths: list[str],
    ) -> list[MusicClip] | None:
        clips = []
        for path in paths:
            music_path = Path(path)
            try:
                info = probe(music_path)
            except (OSError, RuntimeError, ValueError) as exc:
                QMessageBox.warning(
                    self, "음악 파일 오류", f"{music_path.name}: {exc}"
                )
                return None
            if not info.has_audio or info.duration <= 0:
                QMessageBox.warning(
                    self,
                    "오디오 없음",
                    f"{music_path.name}: 재생 가능한 오디오가 없습니다.",
                )
                return None
            clips.append(MusicClip(music_path, info.duration))
        return clips
