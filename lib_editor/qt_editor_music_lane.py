# encoding: utf-8
"""Music lane bar: placed music shown as waveform blocks on lanes."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from .audio_track import (
    DEFAULT_MUSIC_LANES,
    MAX_MUSIC_LANES,
    MusicClip,
    assign_lanes,
    effective_starts,
)
from .music_lane_gesture import MusicLaneGesture, edge_side
from .music_timeline_scale import MusicTimelineScale
from .qt_editor_music_lane_drop import MusicLaneDrop
from .qt_editor_music_lane_paint import BLOCK_COLORS, paint_music_lanes

LANE_HEIGHT = 34
LANE_GAP = 2


class MusicLaneBar(MusicLaneDrop, QWidget):
    """리졸브 A트랙처럼 음악을 레인별 파형 블록으로 표시."""

    music_clicked = pyqtSignal(int)
    music_move_requested = pyqtSignal(int, float)
    music_reset_requested = pyqtSignal(int)
    music_menu_requested = pyqtSignal(int, QPoint)
    # (경로, 드롭 위치 시각(초), 레인이 비었으면 -1=자동)
    music_file_dropped = pyqtSignal(str, float)
    files_dropped = pyqtSignal(list)
    music_resize_requested = pyqtSignal(int, float)
    music_front_trim_requested = pyqtSignal(int, object)

    RESIZE_GRIP = 10  # 블록 양쪽 가장자리 잡기 폭(px)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._clips: list[MusicClip] = []
        self._selected = -1
        self._blocks: list[tuple[int, float, float, int]] = []
        self._peaks: dict[str, list[float]] = {}
        self._scale = MusicTimelineScale()
        self._gesture = MusicLaneGesture()
        self._scroll_viewport_width = 0
        self._lane_count = 2
        self._lane_factors = (1.0,) * MAX_MUSIC_LANES
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFixedHeight(6 + 2 * (LANE_HEIGHT + LANE_GAP))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            "음악 배치 레인 — 블록을 끌어 배치하고, 왼쪽·오른쪽 "
            "가장자리를 끌어 앞·뒤 길이를 조절합니다. 더블클릭하면 "
            "「자동」으로 돌아갑니다. 우클릭/Del로 삭제, 영상보다 "
            "길면 최종 출력 시 영상 끝에서 잘립니다."
        )

    def set_state(
        self,
        clips: list[MusicClip],
        selected: int,
        peaks: dict[str, list[float]] | None = None,
        lane_factors: tuple[float, ...] | None = None,
        lane_limit: int = DEFAULT_MUSIC_LANES,
    ):
        self._clips = list(clips)
        self._selected = selected
        if peaks is not None:
            self._peaks = peaks
        if lane_factors is not None:
            self._lane_factors = lane_factors
        self._blocks = []
        lanes = assign_lanes(self._clips, max_lanes=MAX_MUSIC_LANES)
        if lanes is not None:
            starts = effective_starts(self._clips)
            for index, clip in enumerate(self._clips):
                self._blocks.append((
                    index,
                    starts[index],
                    starts[index] + clip.play_duration,
                    lanes[index],
                ))
        used_lanes = max(
            (block[3] + 1 for block in self._blocks), default=0
        )
        self._lane_count = max(
            DEFAULT_MUSIC_LANES,
            min(MAX_MUSIC_LANES, max(lane_limit, used_lanes)),
        )
        self.setFixedHeight(
            6 + self._lane_count * (LANE_HEIGHT + LANE_GAP)
        )
        self._scale.sync_clips(len(self._clips), self._max_span_end())
        self._sync_canvas_width()
        self.update()

    @property
    def lane_count(self) -> int:
        return self._lane_count

    @property
    def occupied_lanes(self) -> set[int]:
        return {block[3] for block in self._blocks}

    def lane_factor(self, lane: int) -> float:
        if 0 <= lane < len(self._lane_factors):
            return self._lane_factors[lane]
        return 1.0

    @property
    def _video_duration(self) -> float:
        return self._scale.video_duration

    def set_video_duration(self, duration: float):
        self._scale.set_video_duration(duration, self._max_span_end())
        self._sync_canvas_width()
        self.update()

    def set_viewport_width(self, width: int):
        self._scroll_viewport_width = max(0, width)
        self._sync_canvas_width()
        self.update()

    def _vp_width(self) -> int:
        if self._scroll_viewport_width > 0:
            return self._scroll_viewport_width
        return max(1, self.width())

    def _max_span_end(self) -> float:
        untrimmed = max(
            (
                start
                + max(
                    0.5,
                    self._clips[idx].duration - self._clips[idx].offset,
                )
                for idx, start, _end, _lane in self._blocks
            ),
            default=0.0,
        )
        active = max(
            (end for _i, _s, end, _l in self._blocks), default=0.0
        )
        return max(untrimmed, active)

    def _sync_canvas_width(self):
        if self._scroll_viewport_width <= 0:
            return
        self.setFixedWidth(
            self._scale.canvas_width(
                self._scroll_viewport_width, self._max_span_end()
            )
        )

    def _total_duration(self) -> float:
        pps = self._scale.px_per_sec(self._vp_width())
        if pps <= 0:
            return 0.0
        return round(self.width() / pps, 4)

    def block_pixel_bounds(
        self, start: float, end: float
    ) -> tuple[int, int]:
        vp = self._vp_width()
        return (
            self._scale.sec_to_px(start, vp),
            self._scale.sec_to_px(end, vp),
        )

    def pixel_to_seconds(self, x: float) -> float:
        return self._scale.px_to_sec(x, self._vp_width())

    def paintEvent(self, event):
        del event
        painter = QPainter(self)
        paint_music_lanes(self, painter, LANE_HEIGHT, LANE_GAP)

    def _block_at(self, x: float, y: float) -> tuple | None:
        if self._total_duration() <= 0:
            return None
        near = None
        for index, start, end, lane in self._blocks:
            left, right = self.block_pixel_bounds(start, end)
            top = 3 + lane * (LANE_HEIGHT + LANE_GAP)
            if not top <= y < top + LANE_HEIGHT:
                continue
            if left <= x < max(left + 2, right):
                return index, start, end, lane
            if near is None and left - 2 <= x <= right + 2:
                near = (index, start, end, lane)
        return near

    def _edge_side(self, block, x: float) -> str | None:
        if self._total_duration() <= 0:
            return None
        left, right = self.block_pixel_bounds(block[1], block[2])
        return edge_side(left, right, x, self.RESIZE_GRIP)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            block = self._block_at(
                event.position().x(), event.position().y()
            )
            if block is not None:
                self.music_menu_requested.emit(
                    block[0], event.globalPosition().toPoint()
                )
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton:
            block = self._block_at(
                event.position().x(), event.position().y()
            )
            if block is not None:
                index, start, _end, _lane = block
                self.music_clicked.emit(index)
                px = event.position().x()
                self._gesture.begin(
                    index,
                    self._clips[index],
                    start,
                    self.pixel_to_seconds(px),
                    self._edge_side(block, px),
                )
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not event.buttons() & Qt.MouseButton.LeftButton:
            block = self._block_at(
                event.position().x(), event.position().y()
            )
            side = (
                self._edge_side(block, event.position().x())
                if block is not None else None
            )
            self.setCursor(
                Qt.CursorShape.SizeHorCursor
                if side is not None
                else Qt.CursorShape.PointingHandCursor
            )
            super().mouseMoveEvent(event)
            return
        action = self._gesture.update(
            self.pixel_to_seconds(event.position().x())
        )
        if action is not None and self._total_duration() > 0:
            kind, index, value = action
            if kind == "left":
                self.music_front_trim_requested.emit(index, value)
            elif kind == "right":
                self.music_resize_requested.emit(index, value)
            else:
                self.music_move_requested.emit(index, value)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._gesture.clear()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            block = self._block_at(
                event.position().x(), event.position().y()
            )
            if block is not None:
                self._gesture.clear()
                self.music_reset_requested.emit(block[0])
                event.accept()
                return
        super().mouseDoubleClickEvent(event)
