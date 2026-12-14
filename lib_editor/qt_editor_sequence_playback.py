# encoding: utf-8
"""Playback of the edited sequence in the shared preview."""

import subprocess
import tempfile
from functools import partial
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QMessageBox

from .audio_track import MUSIC_CROSSFADE_SECONDS
from .clip_manager import Clip, _fmt
from .ffmpeg_concat import _find_ffmpeg
from .ffmpeg_sequence import export_sequence
from .qt_editor_labels import PREPARING_ICON
from .qt_editor_multimedia import QMediaPlayer


class SequencePlaybackActions:
    def _sequence_timeline_position_requested(self, position: float):
        if self._preview_mode != "sequence":
            self._set_sequence_cursor(position)
            self._scrub_sequence_frame(position)
            return
        if not self._sequence_ready or self._source_player is None:
            return
        seek_position = position
        if self._preview_kind == "selected":
            start = self._sequence_preview_offset
            end = start + self._sequence_duration
            if not start <= position <= end:
                self._exit_sequence_to_source()
                self._set_sequence_cursor(position)
                self._scrub_sequence_frame(position)
                return
            seek_position -= start
        else:
            seek_position = max(0.0, min(self._sequence_duration, position))
        direct = getattr(self, "_direct_preview_clip", None)
        player_sec = (
            direct.start + seek_position
            if direct is not None else seek_position
        )
        self._source_player.setPosition(round(player_sec * 1000))
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(), position
        )

    def _play_selected_clip(self):
        clip = self._clips.get(self._selected_clip_uid)
        if clip is None:
            QMessageBox.warning(self, "클립 미선택", "재생할 클립을 클릭하세요.")
            return
        self._start_sequence_preview([clip], "selected", 0.0)

    def _preview_all(self):
        clips = self._clips.clips_in_order()
        if not clips or (
            self._info is None
            and any(clip.source_path is None for clip in clips)
        ):
            QMessageBox.warning(self, "클립 없음", "먼저 클립을 추가하세요.")
            return
        self._start_sequence_preview(clips, "all", 0.0)

    def _preview_audio_kwargs(self, kind: str) -> dict:
        controls = self.audio_controls
        return {
            "music_paths": (
                controls.effective_music_clips if kind == "all" else []
            ),
            "source_volume": controls.source_gain,
            "music_volume": controls.music_gain,
            "crossfade_duration": MUSIC_CROSSFADE_SECONDS,
        }

    def _can_direct_play(
        self, clips: list[Clip], kind: str
    ) -> tuple[bool, Path | None]:
        if len(clips) != 1:
            return False, None
        clip = clips[0]
        if clip.is_image or clip.volume != 1.0:
            return False, None
        source = clip.source_path or (
            self._info.path if self._info else None
        )
        if source is None or not Path(source).is_file():
            return False, None
        if kind == "all":
            if self.audio_controls.effective_music_clips:
                return False, None
            if self.audio_controls.source_gain != 1.0:
                return False, None
            if self._has_overlay_title():
                return False, None
        return True, Path(source)

    def _start_sequence_preview(
        self,
        clips: list[Clip],
        kind: str,
        sync_offset: float,
        on_failed=None,
    ):
        if self._info is None and any(
            clip.source_path is None for clip in clips
        ):
            return
        cache_key = self._sequence_cache_key(
            clips, kind, sync_offset
        )
        direct_ok, direct_source = self._can_direct_play(clips, kind)
        if (
            self._preview_mode == "sequence"
            and self._preview_kind == kind
            and self._sequence_preview_active_key == cache_key
        ):
            if not self._sequence_ready:
                return
            if (
                self._source_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            ):
                self._source_player.pause()
            else:
                direct = getattr(self, "_direct_preview_clip", None)
                if direct is not None:
                    start_ms = round(direct.start * 1000)
                    end_ms = round(direct.end * 1000)
                    if self._source_player.position() >= end_ms - 50:
                        self._source_player.setPosition(start_ms)
                elif (
                    self._sequence_duration > 0
                    and self._source_player.position()
                    >= self._sequence_duration * 1000
                ):
                    self._source_player.setPosition(0)
                self._source_player.play()
            return

        if not self._ensure_source_player():
            self._play_sequence_external(clips, sync_offset, kind)
            return

        self._preview_generation += 1
        generation = self._preview_generation
        self._preview_mode = "sequence"
        self._preview_kind = kind
        self._sequence_preview_active_key = cache_key
        self._sequence_ready = False
        self._sequence_duration = sum(clip.duration for clip in clips)
        self._sequence_preview_offset = 0.0
        if kind == "selected":
            for clip in self._clips.clips_in_order():
                if clip.uid == clips[0].uid:
                    break
                self._sequence_preview_offset += clip.duration
        self.sequence_timeline.set_scrubbing_enabled(True)
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(),
            self._sequence_preview_offset,
        )
        self._source_player.stop()
        self._source_player.setSource(QUrl())
        self.slider.setEnabled(False)
        self.preview_stack.setCurrentWidget(self.video_widget)
        self.source_play_button.setEnabled(True)
        self.source_play_button.setText("▶ 원본 재생")
        self._reset_sequence_button_text()
        if kind == "selected":
            self.play_selected_button.setText(PREPARING_ICON)
        else:
            self.preview_all_button.setText(PREPARING_ICON)
        self.time_label.setText(
            f"00:00:00 / {_fmt(self._sequence_duration)}"
        )

        if direct_ok and direct_source is not None:
            self._direct_preview_clip = clips[0]
            self._direct_preview_source = direct_source
            self._sequence_ready = True
            self._source_player.setSource(
                QUrl.fromLocalFile(str(direct_source))
            )
            self._source_player.setPosition(round(clips[0].start * 1000))
            self._source_player.play()
            return

        self._direct_preview_clip = None
        self._direct_preview_source = None
        if (
            self._sequence_preview_cache_key == cache_key
            and self._sequence_preview_cache_path is not None
            and self._sequence_preview_cache_path.is_file()
        ):
            self._sequence_ready = True
            self._source_player.setSource(
                QUrl.fromLocalFile(
                    str(self._sequence_preview_cache_path)
                )
            )
            self._source_player.play()
            return

        prefix = "video_clip_" if kind == "selected" else "video_preview_"
        filename = "clip.mp4" if kind == "selected" else "preview.mp4"
        temp_dir = tempfile.TemporaryDirectory(prefix=prefix)
        output = Path(temp_dir.name) / filename
        source = self._info.path if self._info else None
        audio_kwargs = self._preview_audio_kwargs(kind)
        title_overlay = (
            self._prepare_title_overlay() if kind == "all" else None
        )

        def task():
            try:
                export_sequence(
                    clips,
                    output,
                    default_source=source,
                    sync_offset=sync_offset,
                    log=lambda _: None,
                    preview=True,
                    title_overlay=title_overlay,
                    **audio_kwargs,
                )
            except Exception:
                temp_dir.cleanup()
                raise
            return output, temp_dir

        title = "선택 클립 미리보기" if kind == "selected" else "편집 순서 미리보기"
        failure_callback = (
            partial(
                self._sequence_preview_failed,
                generation, title, on_failed,
            )
            if on_failed is not None else None
        )
        self._start_task(
            title, task,
            partial(
                self._sequence_preview_ready, generation, cache_key
            ),
            on_failed=failure_callback,
        )

    def _sequence_preview_failed(
        self, generation, title, on_failed, message
    ):
        if generation != self._preview_generation:
            return
        self._task_failed(title, True, message)
        on_failed(message)

    def _sequence_cache_key(
        self, clips: list[Clip], kind: str, sync_offset: float
    ) -> tuple:
        default_path = str(self._info.path) if self._info else ""
        controls = self.audio_controls
        music_sig = (
            tuple(
                (
                    str(m.path), m.duration, m.volume,
                    m.start, m.length, m.offset,
                )
                for m in controls.effective_music_clips
            )
            if kind == "all" else ()
        )
        return (
            kind, default_path, sync_offset,
            self._title_card_revision, controls.source_gain,
            controls.music_gain if kind == "all" else 0.0,
            self._prepare_title_overlay() if kind == "all" else None,
            music_sig,
            tuple(
                (
                    str(c.source_path or default_path),
                    c.start, c.end, c.is_image, c.has_audio, c.volume,
                )
                for c in clips
            ),
        )

    def _sequence_preview_ready(self, generation, cache_key, result):
        if (
            generation != self._preview_generation
            or cache_key != self._sequence_preview_active_key
        ):
            _, temp_dir = result
            temp_dir.cleanup()
            return
        output, temp_dir = result
        if self._sequence_preview_cache_temp_dir is not None:
            self._sequence_preview_cache_temp_dir.cleanup()
        self._sequence_preview_cache_key = cache_key
        self._sequence_preview_cache_path = output
        self._sequence_preview_cache_temp_dir = temp_dir
        self._sequence_ready = True
        self.slider.setEnabled(False)
        self.sequence_timeline.set_scrubbing_enabled(True)
        self.preview_stack.setCurrentWidget(self.video_widget)
        self._source_player.setSource(QUrl.fromLocalFile(str(output)))
        self._source_player.play()

    def _play_sequence_external(
        self, clips: list[Clip], sync_offset: float, kind: str
    ):
        ffmpeg = _find_ffmpeg()
        ffplay_path = Path(ffmpeg).with_name("ffplay.exe")
        ffplay = str(ffplay_path) if ffplay_path.is_file() else "ffplay"
        prefix = "video_clip_" if kind == "selected" else "video_preview_"
        filename = "clip.mp4" if kind == "selected" else "preview.mp4"
        title = "선택 클립 재생" if kind == "selected" else "전체 순서 미리보기"
        source = self._info.path if self._info else None
        audio_kwargs = self._preview_audio_kwargs(kind)

        def task():
            folder = Path(tempfile.mkdtemp(prefix=prefix))
            output = folder / filename
            export_sequence(
                clips, output, default_source=source,
                sync_offset=sync_offset, log=lambda _: None,
                preview=True, **audio_kwargs,
            )
            subprocess.Popen(
                [ffplay, "-autoexit", str(output)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return output

        self._start_task(
            title, task, partial(self._task_succeeded, title)
        )
