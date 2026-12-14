# encoding: utf-8
"""Shared scrolling and time scale for sequence track rows."""

import math

from PyQt6.QtCore import QEvent, QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from .clip_manager import Clip
from .qt_editor_track_drop import TrackDropFilter

MIN_CLIP_WIDTH = 32
MAX_TRACK_WIDTH = 1_000_000


class SequenceTrackArea(QScrollArea):
    media_dropped = pyqtSignal(str, int)

    def __init__(self, timeline, strip, waveform, parent=None):
        super().__init__(parent)
        self._clips: list[Clip] = []
        self.strip = strip
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setFixedHeight(224)

        self._content = QWidget()
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(timeline)
        layout.addWidget(strip)
        layout.addWidget(waveform)
        self.setWidget(self._content)
        self.viewport().installEventFilter(self)
        drop_filter = TrackDropFilter(self, self)
        drop_filter.media_dropped.connect(self.media_dropped)
        for widget in (self, self._content, timeline, strip, waveform):
            drop_filter.watch(widget)
        self._drop_tip = (
            "영상·사진을 색상 바, 썸네일, 파형 위에 놓으면 "
            "그 위치에 추가됩니다."
        )
        self.setToolTip(self._drop_tip)

    def set_clips(self, clips: list[Clip]):
        self._clips = list(clips)
        self._update_widths()

    def eventFilter(self, watched, event):
        if watched is self.viewport() and event.type() == QEvent.Type.Resize:
            self._update_widths()
        return super().eventFilter(watched, event)

    def _update_widths(self):
        total = sum(clip.duration for clip in self._clips)
        if total <= 0:
            self._content.setFixedWidth(max(1, self.viewport().width()))
            return
        durations = [
            clip.duration for clip in self._clips if clip.duration > 0
        ]
        required = math.ceil(MIN_CLIP_WIDTH * total / min(durations))
        width = max(
            self.viewport().width(), min(MAX_TRACK_WIDTH, required)
        )
        self._content.setFixedWidth(width)
        self.setToolTip(
            "아주 짧은 클립은 표시 폭 제한으로 선택하기 어려울 수 "
            "있습니다." if required > MAX_TRACK_WIDTH else self._drop_tip
        )
        elapsed = 0.0
        for index, clip in enumerate(self._clips):
            left = round(elapsed / total * width)
            elapsed += clip.duration
            right = round(elapsed / total * width)
            item = self.strip.item(index)
            if item is not None:
                item.setSizeHint(QSize(max(1, right - left), 118))
        self.strip.doItemsLayout()

    def row_at_global(self, point: QPoint) -> int:
        x = self._content.mapFromGlobal(point).x()
        clips = self._clips
        if not clips:
            return 0
        total = sum(clip.duration for clip in clips)
        width = max(1, self._content.width())
        if total <= 0:
            return len(clips)
        moment = max(0.0, min(total, x / width * total))
        elapsed = 0.0
        for index, clip in enumerate(clips):
            if moment < elapsed + clip.duration:
                return index
            elapsed += clip.duration
        return len(clips)
