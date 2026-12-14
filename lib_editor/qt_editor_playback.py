# encoding: utf-8
"""Playback, subtitle, and export actions for the editor."""

from functools import partial
from pathlib import Path

from PyQt6.QtCore import QSignalBlocker, QUrl
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from .audio_track import MUSIC_CROSSFADE_SECONDS
from .clip_manager import _fmt
from .ffmpeg_concat import shift_subtitles
from .ffmpeg_sequence import export_sequence
from .qt_editor_labels import (
    PAUSE_ALL_ICON,
    PAUSE_SELECTED_ICON,
    PLAY_SELECTED_ICON,
    PREVIEW_ALL_ICON,
)
from .qt_editor_multimedia import (
    QAudioOutput,
    MULTIMEDIA_ERROR,
    QMediaPlayer,
)
from .video_probe import VideoInfo


class PlaybackActions:
    def _ensure_source_player(self) -> bool:
        if self._source_player is not None:
            return True
        if QMediaPlayer is None or QAudioOutput is None:
            return False
        self._source_player = QMediaPlayer(self)
        self._source_audio = QAudioOutput(self._source_player)
        self._source_player.setAudioOutput(self._source_audio)
        self._source_player.setVideoOutput(self.video_widget)
        self._source_player.positionChanged.connect(
            self._source_position_changed
        )
        self._source_player.playbackStateChanged.connect(
            self._source_playback_state_changed
        )
        self._source_player.errorOccurred.connect(
            self._source_playback_error
        )
        return True

    def _exit_sequence_to_source(self):
        self._preview_generation += 1
        if self._source_player is not None:
            self._source_player.stop()
            self._source_player.setSource(QUrl())
            if self._info is not None and not self._info.is_image:
                self._source_player.setSource(
                    QUrl.fromLocalFile(str(self._info.path))
                )
        self._preview_mode = "source"
        self._preview_kind = None
        self._sequence_ready = False
        self._direct_preview_clip = None
        self._direct_preview_source = None
        self.sequence_timeline.set_scrubbing_enabled(True)
        self.slider.setEnabled(self._info is not None)
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(), self._sequence_cursor
        )
        self.preview_stack.setCurrentWidget(self.preview)
        self.source_play_button.setText("▶ 원본 재생")
        self._reset_sequence_button_text()

    def _set_source_playback_media(self, info: VideoInfo):
        self._preview_generation += 1
        self._preview_mode = "source"
        self._preview_kind = None
        self._sequence_ready = False
        self._direct_preview_clip = None
        self._direct_preview_source = None
        self.sequence_timeline.set_scrubbing_enabled(True)
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(), self._sequence_cursor
        )
        self._reset_sequence_button_text()
        if not self._ensure_source_player():
            self.source_play_button.setEnabled(info.is_image)
            self.source_play_button.setText("▶ 원본 재생")
            self.source_play_button.setToolTip(MULTIMEDIA_ERROR)
            self.statusBar().showMessage(
                f"원본 재생 모듈을 사용할 수 없습니다: {MULTIMEDIA_ERROR}"
            )
            return
        self._source_player.stop()
        self._source_player.setSource(QUrl())
        self.preview_stack.setCurrentWidget(self.preview)
        self.source_play_button.setEnabled(True)
        self.source_play_button.setText("▶ 원본 재생")
        if not info.is_image:
            self._source_player.setSource(
                QUrl.fromLocalFile(str(info.path))
            )

    def _toggle_source_playback(self):
        if self._info is None:
            return
        if self._info.is_image:
            if self._preview_mode == "sequence":
                self._exit_sequence_to_source()
                self.time_label.setText(
                    f"{_fmt(self.slider.value() / 1000)} / "
                    f"{_fmt(self._info.duration)}"
                )
                self._request_frame(self.slider.value() / 1000)
            return
        if not self._ensure_source_player():
            self.statusBar().showMessage(
                f"원본 재생을 사용할 수 없습니다: {MULTIMEDIA_ERROR}"
            )
            return
        if self._preview_mode == "sequence":
            self._exit_sequence_to_source()
        if (
            self._source_player.playbackState()
            == QMediaPlayer.PlaybackState.PlayingState
        ):
            self._source_player.pause()
            return
        position = self.slider.value()
        if self._info.duration > 0 and position >= self._info.duration * 1000:
            position = 0
        self._frame_timer.stop()
        self._source_player.setPosition(position)
        if position != self.slider.value():
            blocker = QSignalBlocker(self.slider)
            self.slider.setValue(position)
            del blocker
        self.preview_stack.setCurrentWidget(self.video_widget)
        self._source_player.play()

    def _source_is_playing(self) -> bool:
        return (
            self._preview_mode == "source"
            and self._source_player is not None
            and QMediaPlayer is not None
            and self._source_player.playbackState()
            == QMediaPlayer.PlaybackState.PlayingState
        )

    def _source_position_changed(self, position: int):
        if self._preview_mode == "sequence":
            direct = getattr(self, "_direct_preview_clip", None)
            if direct is not None:
                start_ms = round(direct.start * 1000)
                end_ms = round(direct.end * 1000)
                if (
                    position >= end_ms
                    and self._source_player is not None
                    and self._source_player.playbackState()
                    == QMediaPlayer.PlaybackState.PlayingState
                ):
                    self._source_player.pause()
                    self._source_player.setPosition(end_ms)
                    position = end_ms
                rel_sec = max(
                    0.0,
                    min(self._sequence_duration, (position - start_ms) / 1000),
                )
            else:
                rel_sec = position / 1000
            self.time_label.setText(
                f"{_fmt(rel_sec)} / "
                f"{_fmt(self._sequence_duration)}"
            )
            timeline_position = self._sequence_preview_offset + rel_sec
            self.sequence_timeline.set_state(
                self._clips.clips_in_order(), timeline_position
            )
            return
        blocker = QSignalBlocker(self.slider)
        self.slider.setValue(position)
        del blocker
        duration = self._info.duration if self._info else 0.0
        self.time_label.setText(
            f"{_fmt(position / 1000)} / {_fmt(duration)}"
        )
        self._update_timeline()

    def _source_playback_state_changed(
        self, state
    ):
        if QMediaPlayer is None:
            return
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        if self._preview_mode == "sequence":
            self.source_play_button.setText("▶ 원본 재생")
            if self._preview_kind == "selected":
                self.play_selected_button.setText(
                    PAUSE_SELECTED_ICON
                    if playing else PLAY_SELECTED_ICON
                )
            else:
                self.preview_all_button.setText(
                    PAUSE_ALL_ICON
                    if playing else PREVIEW_ALL_ICON
                )
            return
        self.source_play_button.setText(
            "⏸ 원본 일시정지"
            if playing and not (self._info and self._info.is_image)
            else "▶ 원본 재생"
        )
        self.preview_all_button.setText(PREVIEW_ALL_ICON)
        self.play_selected_button.setText(PLAY_SELECTED_ICON)

    def _source_playback_error(
        self, error: QMediaPlayer.Error, message: str
    ):
        del error
        title = (
            "편집 순서 재생 오류"
            if self._preview_mode == "sequence" else "원본 재생 오류"
        )
        self.statusBar().showMessage(f"{title}: {message}")
        QMessageBox.warning(self, title, message)

    def _reset_sequence_button_text(self):
        self.preview_all_button.setText(PREVIEW_ALL_ICON)
        self.play_selected_button.setText(PLAY_SELECTED_ICON)

    def _choose_subtitle(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "자막 파일 선택", "",
            "자막 (*.srt *.vtt *.ass);;전체 파일 (*.*)",
        )
        if path:
            self._subtitle_path = Path(path)
            self.subtitle_label.setText(self._subtitle_path.name)

    def _primary_export_source(self, clips) -> Path | None:
        if not clips or (
            self._info is None
            and any(clip.source_path is None for clip in clips)
        ):
            return None
        if self._info is not None and self._info.width > 0:
            return self._info.path
        for clip in clips:
            if clip.source_path is not None:
                return clip.source_path
        return self._info.path if self._info is not None else None

    def _export_video(self):
        clips = self._clips.clips_in_order()
        base_source = self._primary_export_source(clips)
        if base_source is None:
            QMessageBox.warning(
                self, "클립 없음", "출력할 클립을 먼저 추가하세요."
            )
            return
        default_path = base_source.with_name(f"{base_source.stem}_edited.mp4")
        path, _ = QFileDialog.getSaveFileName(
            self, "편집 영상 저장", str(default_path),
            "MP4 (*.mp4);;전체 파일 (*.*)",
        )
        if not path:
            return
        source = self._info.path if self._info is not None else None
        subtitle = self._subtitle_path
        sub_offset = self.sync_spin.value()
        music_paths = self.audio_controls.effective_music_clips
        source_gain = self.audio_controls.source_gain
        music_gain = self.audio_controls.music_gain
        title_overlay = self._prepare_title_overlay()
        output = Path(path)

        def task():
            export_sequence(
                clips, output, default_source=source, sync_offset=0.0,
                music_paths=music_paths, source_volume=source_gain,
                music_volume=music_gain,
                crossfade_duration=MUSIC_CROSSFADE_SECONDS,
                title_overlay=title_overlay,
            )
            if subtitle:
                subtitle_output = output.with_suffix(subtitle.suffix)
                shift_subtitles(subtitle, subtitle_output, sub_offset)
            return output

        self._start_task(
            "영상 출력", task,
            partial(self._export_completed, output, subtitle),
        )

    def _export_completed(self, output: Path, subtitle: Path | None, result):
        del result
        message = f"출력 완료:\n{output}"
        if subtitle:
            message += (
                f"\n\n자막 저장 완료:\n{output.with_suffix(subtitle.suffix)}"
            )
        self.statusBar().showMessage("영상 출력이 완료되었습니다.", 5000)
        QMessageBox.information(self, "출력 완료", message)
