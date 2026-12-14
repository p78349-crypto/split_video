# encoding: utf-8
"""Bottom edit panel: left icon track headers + track contents.

리졸브처럼 왼쪽에 텍스트 없는 트랙 헤더(아이콘·볼륨 조절)를 두고
오른쪽에 타임라인/썸네일/파형/음악 트랙을 배치합니다.
"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .qt_editor_audio import AudioControls
from .qt_editor_labels import (
    CLIP_VOLUME_ICON,
    CLIP_VOLUME_TIP,
    CURSOR_ICON,
    CURSOR_TIP,
    ICON_BUTTON_WIDTH,
    NORMALIZE_ICON,
    NORMALIZE_TIP,
    PLAY_SELECTED_ICON,
    PLAY_SELECTED_TIP,
    PREVIEW_ALL_ICON,
    PREVIEW_ALL_TIP,
    REMOVE_VIDEO_ICON,
    REMOVE_VIDEO_TIP,
    SMALL_ICON_WIDTH,
    TRACK_HEADER_WIDTH,
)
from .qt_editor_track_edit import ReorderableList
from .qt_editor_sequence_track import SequenceTrackArea
from .qt_editor_waveform import ClipWaveformBar
from .qt_editor_widgets import ClickableSlider, SequenceTimelineBar


def icon_button(icon: str, tip: str, action) -> QPushButton:
    button = QPushButton(icon)
    button.setToolTip(tip)
    button.setFixedWidth(SMALL_ICON_WIDTH)
    button.clicked.connect(lambda _checked=False, fn=action: fn())
    return button


class StripPanelBuilder:
    def _build_strip_panel(self) -> QWidget:
        panel = QFrame()
        panel.setStyleSheet("background: #1a252f; color: white;")
        rows = QVBoxLayout(panel)
        rows.setContentsMargins(8, 4, 8, 4)
        rows.setSpacing(4)

        video_row = QHBoxLayout()
        video_row.setSpacing(8)
        video_row.addWidget(self._build_track_header())
        content = QVBoxLayout()
        content.setSpacing(4)
        self._build_track_content(content, panel)
        video_row.addLayout(content, 1)
        rows.addLayout(video_row)

        # 음악 헤더가 위 영상 헤더와 같은 세로줄에 정렬되도록
        # AudioControls(헤더 210px + 콘텐츠)를 별도 줄로 배치
        rows.addWidget(self._build_audio_controls(panel))
        return panel

    def _build_track_header(self) -> QWidget:
        header = QFrame()
        header.setFixedWidth(TRACK_HEADER_WIDTH)
        header.setStyleSheet("background: #141e28; border-radius: 4px;")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        buttons = QHBoxLayout()
        self.play_selected_button = icon_button(
            PLAY_SELECTED_ICON, PLAY_SELECTED_TIP,
            self._play_selected_clip,
        )
        self.play_selected_button.setFixedSize(32, 28)
        self.play_selected_button.setStyleSheet(
            "QPushButton { background: #243646; font-size: 11px;"
            " padding: 0px; }"
            "QPushButton:disabled { background: #1c2833; color: #5d6d7e; }"
        )
        self.play_selected_button.setEnabled(False)
        self.preview_all_button = icon_button(
            PREVIEW_ALL_ICON, PREVIEW_ALL_TIP, self._preview_all
        )
        self.preview_all_button.setFixedSize(ICON_BUTTON_WIDTH + 4, 34)
        self.preview_all_button.setStyleSheet(
            "QPushButton { background: #1e8449; color: white;"
            " font-size: 18px; font-weight: bold; padding: 0px;"
            " border: 1px solid #2ecc71; border-radius: 4px; }"
            "QPushButton:disabled { background: #22303c; color: #627282;"
            " border: 1px solid #2e4053; }"
        )
        self.strip_remove_button = icon_button(
            REMOVE_VIDEO_ICON, REMOVE_VIDEO_TIP,
            self._confirm_remove_selected_clip,
        )
        self.strip_remove_button.setStyleSheet(
            "QPushButton { background: #c0392b; }"
            "QPushButton:disabled { background: #2c2428; color: #6e5a5f; }"
        )
        self.normalize_button = icon_button(
            NORMALIZE_ICON, NORMALIZE_TIP, self._auto_normalize_volumes
        )
        buttons.addWidget(self.strip_remove_button)
        buttons.addStretch(1)
        for button in (
            self.normalize_button,
            self.preview_all_button,
            self.play_selected_button,
        ):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        cursor_row = QHBoxLayout()
        cursor_icon = QLabel(CURSOR_ICON)
        cursor_icon.setToolTip(CURSOR_TIP)
        self.sequence_cursor_label = QLabel("00:00:00")
        self.sequence_cursor_label.setToolTip(CURSOR_TIP)
        cursor_row.addWidget(cursor_icon)
        cursor_row.addWidget(self.sequence_cursor_label)
        cursor_row.addStretch(1)
        layout.addLayout(cursor_row)
        layout.addStretch(1)

        volume_row = QHBoxLayout()
        volume_icon = QLabel(CLIP_VOLUME_ICON)
        volume_icon.setToolTip(CLIP_VOLUME_TIP)
        volume_row.addWidget(volume_icon)
        self.clip_volume_slider = ClickableSlider(
            Qt.Orientation.Horizontal
        )
        self.clip_volume_slider.setRange(0, 200)
        self.clip_volume_slider.setValue(100)
        self.clip_volume_slider.setEnabled(False)
        self.clip_volume_slider.setToolTip(CLIP_VOLUME_TIP)
        self.clip_volume_slider.valueChanged.connect(
            self._on_clip_volume_slider_moved
        )
        volume_row.addWidget(self.clip_volume_slider, 1)
        layout.addLayout(volume_row)

        self.clip_volume_spin = QDoubleSpinBox()
        self.clip_volume_spin.setRange(0.0, 200.0)
        self.clip_volume_spin.setDecimals(0)
        self.clip_volume_spin.setSingleStep(10.0)
        self.clip_volume_spin.setSuffix(" %")
        self.clip_volume_spin.setValue(100.0)
        self.clip_volume_spin.setEnabled(False)
        self.clip_volume_spin.setToolTip(CLIP_VOLUME_TIP)
        self.clip_volume_spin.valueChanged.connect(
            self._on_clip_volume_changed
        )
        layout.addWidget(self.clip_volume_spin)
        return header

    def _build_track_content(self, content: QVBoxLayout, panel):
        self.sequence_timeline = SequenceTimelineBar()
        self.sequence_timeline.setToolTip(CURSOR_TIP)
        self.sequence_timeline.position_requested.connect(
            self._sequence_timeline_position_requested
        )
        self.strip = ReorderableList()
        self.strip.setFlow(QListWidget.Flow.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setViewMode(QListWidget.ViewMode.IconMode)
        self.strip.setMovement(QListWidget.Movement.Static)
        self.strip.setDragEnabled(True)
        self.strip.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.strip.setIconSize(QSize(148, 82))
        self.strip.setGridSize(QSize())
        self.strip.setSpacing(0)
        self.strip.setFrameShape(QFrame.Shape.NoFrame)
        self.strip.setFixedHeight(124)
        self.strip.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.strip.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.strip.setToolTip(
            "썸네일을 클릭해 선택하고, 끌어서 순서를 바꾸세요."
        )
        self.strip.itemClicked.connect(self._on_strip_clicked)
        self.waveform_bar = ClipWaveformBar()
        self.waveform_bar.position_clicked.connect(
            self._on_waveform_position_clicked
        )
        self.sequence_track_area = SequenceTrackArea(
            self.sequence_timeline, self.strip, self.waveform_bar, panel
        )
        content.addWidget(self.sequence_track_area)

    def _build_audio_controls(self, panel) -> QWidget:
        self.audio_controls = AudioControls(panel)
        self.audio_controls.add_music_requested.connect(self._add_music)
        self.audio_controls.replace_music_requested.connect(
            self._replace_music
        )
        self.audio_controls.remove_music_requested.connect(
            self._remove_music
        )
        self.audio_controls.move_music_up_requested.connect(
            self._move_music_up
        )
        self.audio_controls.move_music_down_requested.connect(
            self._move_music_down
        )
        self.audio_controls.clear_music_requested.connect(
            self._clear_music
        )
        self.audio_controls.music_peaks_needed.connect(
            self._request_music_peaks
        )
        return self.audio_controls
