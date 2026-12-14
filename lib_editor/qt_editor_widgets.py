# encoding: utf-8
"""Reusable PyQt6 widgets for the video editor."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QLabel,
    QSlider,
    QSizePolicy,
    QStyle,
    QStyleOptionSlider,
    QWidget,
)

from .clip_manager import Clip


class ClickableSlider(QSlider):
    def mousePressEvent(self, event):
        if (
            event.button() != Qt.MouseButton.LeftButton
            or self.orientation() != Qt.Orientation.Horizontal
        ):
            super().mousePressEvent(event)
            return

        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self,
        )
        if handle.contains(event.position().toPoint()):
            super().mousePressEvent(event)
            return

        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderGroove,
            self,
        )
        slider_min = groove.x()
        slider_max = groove.right() - handle.width() + 1
        span = slider_max - slider_min
        if span <= 0:
            super().mousePressEvent(event)
            return
        position = round(
            event.position().x() - handle.width() / 2 - slider_min
        )
        value = QStyle.sliderValueFromPosition(
            self.minimum(),
            self.maximum(),
            position,
            span,
            option.upsideDown,
        )
        self.setValue(value)
        event.accept()


class PreviewLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._source_pixmap = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(320, 180)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.setStyleSheet("background: #111; color: #777;")
        self.setText("영상 파일을 열어주세요")

    def set_frame(self, image_data: bytes):
        pixmap = QPixmap()
        if not pixmap.loadFromData(image_data):
            raise ValueError("미리보기 프레임을 읽을 수 없습니다.")
        self._source_pixmap = pixmap
        self._fit_frame()

    def clear_frame(self):
        self._source_pixmap = QPixmap()
        self.setPixmap(QPixmap())
        self.setText("영상 파일을 열어주세요")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_frame()

    def _fit_frame(self):
        if self._source_pixmap.isNull():
            return
        size = self.contentsRect().size()
        if size.width() <= 1 or size.height() <= 1:
            return
        scaled = self._source_pixmap.scaled(
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setText("")
        self.setPixmap(scaled)


class TimelineBar(QWidget):
    seek_requested = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._duration = 0.0
        self._clips = []
        self._mark_in = None
        self._mark_out = None
        self._position = 0.0
        self.setMinimumHeight(28)
        self.setMaximumHeight(32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(
        self,
        duration: float,
        clips: list,
        mark_in: float | None,
        mark_out: float | None,
        position: float,
    ):
        self._duration = max(0.0, duration)
        self._clips = list(clips)
        self._mark_in = mark_in
        self._mark_out = mark_out
        self._position = position
        self.update()

    def paintEvent(self, event):
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#1a252f"))
        if self._duration <= 0:
            return

        width = max(1, self.width())
        height = self.height()
        colors = ["#2980b9", "#8e44ad", "#d35400", "#16a085"]
        for index, clip in enumerate(self._clips):
            left = round(clip.start / self._duration * width)
            right = round(clip.end / self._duration * width)
            painter.fillRect(
                left,
                4,
                max(2, right - left),
                height - 8,
                QColor(colors[index % len(colors)]),
            )

        if self._mark_in is not None or self._mark_out is not None:
            start = (
                self._mark_in
                if self._mark_in is not None else self._position
            )
            end = (
                self._mark_out
                if self._mark_out is not None else self._position
            )
            left = round(min(start, end) / self._duration * width)
            right = round(max(start, end) / self._duration * width)
            painter.fillRect(
                left, 1, max(2, right - left), height - 2,
                QColor(255, 193, 7, 110),
            )

        current = round(self._position / self._duration * width)
        painter.setPen(QColor("white"))
        painter.drawLine(current, 0, current, height)
        if self._mark_in is not None:
            mark_in = round(self._mark_in / self._duration * width)
            painter.setPen(QPen(QColor("#00e676"), 2))
            painter.drawLine(mark_in, 0, mark_in, height)
        if self._mark_out is not None:
            mark_out = round(self._mark_out / self._duration * width)
            painter.setPen(QPen(QColor("#ff5252"), 2))
            painter.drawLine(mark_out, 0, mark_out, height)

    def mousePressEvent(self, event):
        if self._duration > 0:
            position = event.position().x() / max(1, self.width())
            self.seek_requested.emit(
                max(0.0, min(self._duration, position * self._duration))
            )
        super().mousePressEvent(event)


class SequenceTimelineBar(QWidget):
    position_requested = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._clips: list[Clip] = []
        self._duration = 0.0
        self._position = 0.0
        self._scrubbing_enabled = True
        self.setMinimumHeight(30)
        self.setMaximumHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(self, clips: list[Clip], position: float):
        self._clips = list(clips)
        self._duration = sum(clip.duration for clip in clips)
        self._position = max(0.0, min(self._duration, position))
        self.update()

    def set_scrubbing_enabled(self, enabled: bool):
        self._scrubbing_enabled = enabled

    def paintEvent(self, event):
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#1a252f"))
        if self._duration <= 0:
            painter.setPen(QColor("#bdc3c7"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "F9로 구간을 추가하세요")
            return

        width = max(1, self.width())
        height = self.height()
        colors = ["#2980b9", "#8e44ad", "#d35400", "#16a085"]
        elapsed = 0.0
        for index, clip in enumerate(self._clips):
            left = round(elapsed / self._duration * width)
            elapsed += clip.duration
            right = round(elapsed / self._duration * width)
            color = "#27ae60" if clip.is_image else colors[index % len(colors)]
            painter.fillRect(left, 3, max(2, right - left), height - 6,
                             QColor(color))
            if right - left > 34:
                painter.setPen(QColor("white"))
                painter.drawText(
                    left + 3, 0, right - left - 6, height,
                    Qt.AlignmentFlag.AlignCenter,
                    f"#{index + 1}",
                )

        current = round(self._position / self._duration * width)
        painter.setPen(QPen(QColor("#f1c40f"), 2))
        painter.drawLine(current, 0, current, height)

    def _emit_position(self, event):
        if self._duration > 0:
            ratio = event.position().x() / max(1, self.width())
            self.position_requested.emit(
                max(0.0, min(self._duration, ratio * self._duration))
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._emit_position(event)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self._scrubbing_enabled
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self._emit_position(event)
            event.accept()
            return
        super().mouseMoveEvent(event)
