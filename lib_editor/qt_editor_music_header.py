# encoding: utf-8
"""DaVinci Resolve-style per-lane audio track headers (A1 ~ A4)."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .audio_track import DEFAULT_MUSIC_LANES, MAX_MUSIC_LANES
from .qt_editor_labels import TRACK_HEADER_WIDTH

_ROW_STYLE = (
    "MusicLaneHeaderRow {"
    " background: #18222c; border: 1px solid #263544; border-radius: 3px;"
    "}"
)
_BADGE_STYLE = (
    "background: #3d1e24; color: #f5e6e8; border: 1px solid #8c3b47;"
    " border-radius: 3px; font-weight: bold; font-size: 11px;"
    " padding: 1px 4px;"
)
_TOGGLE_OFF = (
    "QPushButton { background: #263340; color: #bdc3c7;"
    " border: 1px solid #34495e; border-radius: 3px;"
    " font-weight: bold; font-size: 10px; padding: 0px; }"
)
_SOLO_ON = (
    "QPushButton { background: #d68910; color: #ffffff;"
    " border: 1px solid #f5b041; border-radius: 3px;"
    " font-weight: bold; font-size: 10px; padding: 0px; }"
)
_MUTE_ON = (
    "QPushButton { background: #c0392b; color: #ffffff;"
    " border: 1px solid #ec7063; border-radius: 3px;"
    " font-weight: bold; font-size: 10px; padding: 0px; }"
)
_DEL_STYLE = (
    "QPushButton { background: #2c3e50; color: #ecf0f1;"
    " border-radius: 3px; font-size: 11px; padding: 0px; }"
    "QPushButton:disabled { background: #1d2731; color: #566573; }"
)
_SPIN_STYLE = (
    "QSpinBox { background: #101820; color: #ecf0f1;"
    " border: 1px solid #2e4053; border-radius: 3px;"
    " padding: 1px 2px; font-size: 11px; }"
)
_EXTRA_BTN_STYLE = (
    "QPushButton { background: #1e2d3b; color: #cbd5e1;"
    " border: 1px dashed #3d566e; border-radius: 3px;"
    " font-size: 11px; padding: 2px 6px; }"
    "QPushButton:disabled { background: #16202a; color: #566573; }"
)


@dataclass
class LaneAudioConfig:
    volume: int = 100
    muted: bool = False
    solo: bool = False


class MusicLaneHeaderRow(QFrame):
    solo_toggled = pyqtSignal(int, bool)
    mute_toggled = pyqtSignal(int, bool)
    volume_changed = pyqtSignal(int, int)
    delete_clicked = pyqtSignal(int)
    lane_selected = pyqtSignal(int)

    def __init__(self, lane: int, height: int, parent=None):
        super().__init__(parent)
        self.lane = lane
        self.setFixedSize(TRACK_HEADER_WIDTH, height)
        self.setStyleSheet(_ROW_STYLE)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 4, 2)
        row.setSpacing(3)

        stripe = QFrame()
        stripe.setFixedWidth(3)
        stripe.setStyleSheet("background: #2ecc71; border: 0;")
        row.addWidget(stripe)

        self.badge = QLabel(f"A{lane + 1}")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(28, 22)
        self.badge.setStyleSheet(_BADGE_STYLE)
        self.badge.setToolTip(f"음악 트랙 A{lane + 1}")
        row.addWidget(self.badge)

        self.solo_button = QPushButton("S")
        self.solo_button.setCheckable(True)
        self.solo_button.setFixedSize(22, 22)
        self.solo_button.setToolTip(
            f"A{lane + 1} 솔로 — 켜면 S가 켜진 트랙만 재생됩니다."
        )
        self.solo_button.toggled.connect(self._on_solo)
        row.addWidget(self.solo_button)

        self.mute_button = QPushButton("M")
        self.mute_button.setCheckable(True)
        self.mute_button.setFixedSize(22, 22)
        self.mute_button.setToolTip(f"A{lane + 1} 음소거")
        self.mute_button.toggled.connect(self._on_mute)
        row.addWidget(self.mute_button)

        self.volume_spin = QSpinBox()
        self.volume_spin.setRange(0, 200)
        self.volume_spin.setSingleStep(5)
        self.volume_spin.setSuffix("%")
        self.volume_spin.setValue(100)
        self.volume_spin.setFixedHeight(22)
        self.volume_spin.setStyleSheet(_SPIN_STYLE)
        self.volume_spin.setToolTip(
            f"A{lane + 1} 트랙 개별 음량 (0%=음소거, 100%=원래 음량)"
        )
        self.volume_spin.valueChanged.connect(
            lambda val: self.volume_changed.emit(self.lane, val)
        )
        row.addWidget(self.volume_spin, 1)

        self.delete_button = QPushButton("🗑")
        self.delete_button.setFixedSize(22, 22)
        self.delete_button.setEnabled(False)
        self.delete_button.setStyleSheet(_DEL_STYLE)
        self.delete_button.setToolTip(f"A{lane + 1} 트랙 음악 삭제")
        self.delete_button.clicked.connect(
            lambda _checked=False: self.delete_clicked.emit(self.lane)
        )
        row.addWidget(self.delete_button)
        self._refresh_toggle_styles()

    def _refresh_toggle_styles(self):
        self.solo_button.setStyleSheet(
            _SOLO_ON if self.solo_button.isChecked() else _TOGGLE_OFF
        )
        self.mute_button.setStyleSheet(
            _MUTE_ON if self.mute_button.isChecked() else _TOGGLE_OFF
        )

    def _on_solo(self, checked: bool):
        self._refresh_toggle_styles()
        self.solo_toggled.emit(self.lane, checked)

    def _on_mute(self, checked: bool):
        self._refresh_toggle_styles()
        self.mute_toggled.emit(self.lane, checked)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.lane_selected.emit(self.lane)
        super().mousePressEvent(event)


class MusicLaneHeaderColumn(QWidget):
    changed = pyqtSignal()
    delete_lane_requested = pyqtSignal(int)
    select_lane_requested = pyqtSignal(int)
    extra_lane_toggled = pyqtSignal(bool)

    def __init__(self, lane_height: int, lane_gap: int, parent=None):
        super().__init__(parent)
        self._lane_height = lane_height
        self._lane_gap = lane_gap
        self._extra_open = False
        self._configs = [LaneAudioConfig() for _ in range(MAX_MUSIC_LANES)]
        self.rows: list[MusicLaneHeaderRow] = []
        self.setFixedWidth(TRACK_HEADER_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(lane_gap)
        for lane in range(MAX_MUSIC_LANES):
            row = MusicLaneHeaderRow(lane, lane_height, self)
            row.solo_toggled.connect(self._set_solo)
            row.mute_toggled.connect(self._set_mute)
            row.volume_changed.connect(self._set_volume)
            row.delete_clicked.connect(self.delete_lane_requested)
            row.lane_selected.connect(self.select_lane_requested)
            self.rows.append(row)
            layout.addWidget(row)
        self.extra_lane_button = QPushButton()
        self.extra_lane_button.setFixedSize(TRACK_HEADER_WIDTH, 22)
        self.extra_lane_button.setStyleSheet(_EXTRA_BTN_STYLE)
        self.extra_lane_button.clicked.connect(
            lambda _checked=False: self._toggle_extra_lane()
        )
        layout.addWidget(self.extra_lane_button)
        self.set_lane_count(DEFAULT_MUSIC_LANES, set())

    def set_lane_count(self, count: int, occupied_lanes: set[int]):
        visible = max(DEFAULT_MUSIC_LANES, min(MAX_MUSIC_LANES, count))
        self._extra_open = visible >= MAX_MUSIC_LANES
        for lane, row in enumerate(self.rows):
            row.setVisible(lane < visible)
            row.delete_button.setEnabled(lane in occupied_lanes)
        extra_idx = MAX_MUSIC_LANES - 1
        if self._extra_open:
            busy = extra_idx in occupied_lanes
            self.extra_lane_button.setText("－ A3 트랙 닫기")
            self.extra_lane_button.setEnabled(not busy)
            self.extra_lane_button.setToolTip(
                "A3 트랙에 음악이 있어 닫을 수 없습니다."
                if busy else "빈 A3 트랙을 닫고 2줄로 되돌립니다."
            )
        else:
            self.extra_lane_button.setText("＋ A3 트랙 추가")
            self.extra_lane_button.setEnabled(True)
            self.extra_lane_button.setToolTip(
                "필요할 때 3번째 음악 트랙(A3)을 수동으로 추가합니다."
            )
        self.setFixedHeight(
            6 + visible * (self._lane_height + self._lane_gap) + 24
        )

    def _toggle_extra_lane(self):
        self.extra_lane_toggled.emit(not self._extra_open)

    def lane_factor(self, lane: int) -> float:
        if not 0 <= lane < len(self._configs):
            return 1.0
        any_solo = any(cfg.solo for cfg in self._configs)
        cfg = self._configs[lane]
        if cfg.muted or (any_solo and not cfg.solo):
            return 0.0
        return cfg.volume / 100.0

    def signature(self) -> tuple:
        return tuple(
            (cfg.volume, cfg.muted, cfg.solo) for cfg in self._configs
        )

    def _set_solo(self, lane: int, checked: bool):
        self._configs[lane].solo = checked
        self.changed.emit()

    def _set_mute(self, lane: int, checked: bool):
        self._configs[lane].muted = checked
        self.changed.emit()

    def _set_volume(self, lane: int, volume: int):
        self._configs[lane].volume = volume
        self.changed.emit()
