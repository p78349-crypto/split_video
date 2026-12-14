# encoding: utf-8
"""Instant frame preview when clicking or dragging the edit timeline."""

from __future__ import annotations

from functools import partial
from io import BytesIO
from pathlib import Path

from PyQt6.QtCore import QTimer

from .clip_manager import Clip, _fmt
from .frame_extractor import extract_frame


def locate_sequence_clip(
    clips: list[Clip], position: float
) -> tuple[Clip, float] | None:
    """편집 타임라인 시각(초)에 해당하는 (클립, 원본 내 시각) 반환."""
    if not clips:
        return None
    clamped = max(0.0, position)
    elapsed = 0.0
    for index, clip in enumerate(clips):
        end = elapsed + clip.duration
        if clamped <= end or index == len(clips) - 1:
            offset = max(0.0, min(clip.duration, clamped - elapsed))
            local_sec = 0.0 if clip.is_image else clip.start + offset
            return clip, local_sec
        elapsed = end
    return None


class SequenceFrameScrubActions:
    def _ensure_scrub_timer(self) -> QTimer:
        timer = getattr(self, "_scrub_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(45)
            timer.timeout.connect(self._flush_scrub_frame)
            self._scrub_timer = timer
        return timer

    def _scrub_sequence_frame(self, position: float) -> None:
        clips = self._clips.clips_in_order()
        located = locate_sequence_clip(clips, position)
        if located is None:
            return
        clip, local_sec = located
        source = clip.source_path or (
            self._info.path if self._info is not None else None
        )
        if source is None:
            return
        self._pending_scrub_target = (Path(source), local_sec, position)
        self.preview_stack.setCurrentWidget(self.preview)
        timer = self._ensure_scrub_timer()
        if not timer.isActive():
            self._flush_scrub_frame()
        timer.start()

    def _flush_scrub_frame(self) -> None:
        target = getattr(self, "_pending_scrub_target", None)
        if target is None:
            return
        self._pending_scrub_target = None
        source, local_sec, seq_pos = target
        if source in {
            self._opening_title_path,
            self._closing_title_path,
        } and source.is_file():
            self.preview.set_frame(source.read_bytes())
            return
        if not source.is_file():
            return
        info = self._media_infos.get(source)
        width = min(max(1, info.width if info else 1280), 1920)
        height = min(max(1, info.height if info else 720), 1080)
        self._frame_request_id += 1
        request_id = self._frame_request_id

        def task():
            image = extract_frame(source, local_sec, width, height)
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()

        self._start_task(
            "타임라인 프레임",
            task,
            partial(self._frame_ready, request_id),
            show_error=False,
        )
        self.statusBar().showMessage(
            f"편집 위치 {_fmt(seq_pos)} — {source.name} ({_fmt(local_sec)})",
            3000,
        )

    def _on_waveform_position_clicked(
        self, uid: int, seq_position: float
    ) -> None:
        if self._preview_mode == "sequence":
            self._exit_sequence_to_source()
        self._select_clip(uid, seek=False)
        self._set_sequence_cursor(seq_position)
        self._scrub_sequence_frame(seq_position)
