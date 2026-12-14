# encoding: utf-8
"""Clip audio waveform bar shown under the thumbnail strip."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .clip_manager import Clip

CLIP_COLORS = ["#2980b9", "#8e44ad", "#d35400", "#16a085"]
CLIP_BG_COLORS = ["#122638", "#231530", "#2c1a10", "#102a25"]
WAVE_COLORS = ["#4fc3f7", "#e082ff", "#ffb74d", "#4df0c5"]
WAVE_CORE_COLORS = ["#b3e5fc", "#f5d0ff", "#ffe0b2", "#c2fff0"]


class ClipWaveformBar(QWidget):
    """Per-clip audio waveform aligned with the sequence timeline."""

    clip_clicked = pyqtSignal(int)
    position_clicked = pyqtSignal(int, float)
    clip_menu_requested = pyqtSignal(int, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._clips: list[Clip] = []
        self._peaks: dict[int, list[float]] = {}
        self._selected_uid: int | None = None
        self._duration = 0.0
        self.setMinimumHeight(44)
        self.setMaximumHeight(52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            "클립별 소리 트랙 — 클릭해 클립을 선택한 뒤 "
            "「선택 클립 음량」으로 조절하세요."
        )

    def set_state(
        self,
        clips: list[Clip],
        peaks: dict[int, list[float]],
        selected_uid: int | None,
    ):
        self._clips = list(clips)
        self._peaks = peaks
        self._selected_uid = selected_uid
        self._duration = sum(clip.duration for clip in clips)
        self.update()

    def _clip_bounds(self, width: int) -> list[tuple[Clip, int, int]]:
        bounds = []
        elapsed = 0.0
        for clip in self._clips:
            left = round(elapsed / self._duration * width)
            elapsed += clip.duration
            right = round(elapsed / self._duration * width)
            bounds.append((clip, left, right))
        return bounds

    def _draw_clip_wave(
        self, painter, clip, peaks, left, span, middle, palette_idx, rect
    ):
        wave_pen = QPen(QColor(WAVE_COLORS[palette_idx]), 1)
        core_pen = QPen(QColor(WAVE_CORE_COLORS[palette_idx]), 1)
        first = max(left + 1, rect.left())
        last = min(left + span - 1, rect.right() + 1)
        count = len(peaks)
        max_half = max(2.0, middle - 4)
        for x in range(first, last):
            pos = (x - left) / max(1, span) * (count - 1)
            sample = peaks[min(count - 1, max(0, round(pos)))]
            level = min(1.0, sample * clip.volume)
            half = max(0.6, level * max_half)
            painter.setPen(wave_pen)
            painter.drawLine(
                x, round(middle - half), x, round(middle + half)
            )
            if half >= 3.0:
                core = half * 0.38
                painter.setPen(core_pen)
                painter.drawLine(
                    x, round(middle - core), x, round(middle + core)
                )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0d151c"))
        if self._duration <= 0:
            return
        width = max(1, self.width())
        height = self.height()
        middle = height / 2
        for index, (clip, left, right) in enumerate(
            self._clip_bounds(width)
        ):
            span = max(2, right - left)
            palette_idx = index % len(CLIP_COLORS)
            bg = (
                QColor("#1a222b")
                if clip.is_image or not clip.has_audio
                else QColor(CLIP_BG_COLORS[palette_idx])
            )
            painter.fillRect(left, 2, span, height - 4, bg)
            painter.setPen(QColor("#243646"))
            painter.drawLine(
                left, round(middle), left + span - 1, round(middle)
            )
            peaks = self._peaks.get(clip.uid)
            if peaks and clip.has_audio and not clip.is_image:
                self._draw_clip_wave(
                    painter, clip, peaks, left, span,
                    middle, palette_idx, event.rect(),
                )
            else:
                painter.setPen(QColor("#5d6d7e"))
                painter.drawLine(
                    left + 1, round(middle), left + span - 1, round(middle)
                )
            border = QColor(CLIP_COLORS[palette_idx])
            painter.setPen(QPen(border, 1))
            painter.drawRect(left, 2, span - 1, height - 5)
            if clip.uid == self._selected_uid:
                painter.setPen(QPen(QColor("#f1c40f"), 2))
                painter.drawRect(left + 1, 1, span - 2, height - 2)

    def mousePressEvent(self, event):
        if (
            event.button()
            in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton)
            and self._duration > 0
        ):
            width = max(1, self.width())
            x = event.position().x()
            for clip, left, right in self._clip_bounds(width):
                if left <= x < max(left + 2, right):
                    if event.button() == Qt.MouseButton.LeftButton:
                        seq_sec = max(
                            0.0, min(self._duration, x / width * self._duration)
                        )
                        self.clip_clicked.emit(clip.uid)
                        self.position_clicked.emit(clip.uid, seq_sec)
                    else:
                        self.clip_menu_requested.emit(
                            clip.uid,
                            event.globalPosition().toPoint(),
                        )
                    event.accept()
                    return
        super().mousePressEvent(event)
