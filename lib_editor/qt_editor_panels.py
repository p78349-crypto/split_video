# encoding: utf-8
"""Clip list and thumbnail-strip panels."""

from pathlib import Path

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .qt_editor_multimedia import QVideoWidget
from .qt_editor_strip_panel import StripPanelBuilder
from .qt_editor_track_edit import FileDropList
from .qt_editor_widgets import (
    ClickableSlider,
    PreviewLabel,
    TimelineBar,
)


class EditorPanels(StripPanelBuilder):
    def _build_media_pool_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("mediaPoolPanel")
        panel.setMinimumWidth(160)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(QLabel("미디어 풀"))

        self.open_button = QPushButton("＋ 미디어 가져오기")
        self.open_button.clicked.connect(
            lambda _checked=False: self._choose_media()
        )
        layout.addWidget(self.open_button)

        self.remove_media_button = QPushButton("선택 삭제")
        self.remove_media_button.setEnabled(False)
        self.remove_media_button.clicked.connect(
            lambda _checked=False: self._remove_selected_media()
        )
        layout.addWidget(self.remove_media_button)

        self.media_pool_list = FileDropList()
        self.media_pool_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.media_pool_list.setToolTip(
            "탐색기에서 영상·사진·음악 파일을 끌어다 놓아도 "
            "추가됩니다."
        )
        self.media_pool_list.files_dropped.connect(
            self._add_dropped_media
        )
        self.media_pool_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.media_pool_list.setFlow(QListWidget.Flow.LeftToRight)
        self.media_pool_list.setWrapping(True)
        self.media_pool_list.setMovement(QListWidget.Movement.Static)
        self.media_pool_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.media_pool_list.setIconSize(QSize(136, 76))
        self.media_pool_list.setGridSize(QSize(150, 108))
        self.media_pool_list.setTextElideMode(
            Qt.TextElideMode.ElideMiddle
        )
        self.media_pool_list.currentItemChanged.connect(
            self._select_media_from_pool
        )
        self.media_pool_list.itemSelectionChanged.connect(
            self._update_media_pool_controls
        )
        layout.addWidget(self.media_pool_list, 1)
        return panel

    def _build_preview_panel(self) -> QWidget:
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(2, 2, 2, 2)

        file_row = QHBoxLayout()
        self._info_label = QLabel()
        self._info_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._info_label.setMinimumWidth(0)
        self._info_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        file_row.addWidget(self._info_label, 1)
        self.image_duration_label = QLabel("사진 길이")
        self.image_duration_spin = QDoubleSpinBox()
        self.image_duration_spin.setRange(0.5, 120.0)
        self.image_duration_spin.setDecimals(1)
        self.image_duration_spin.setValue(5.0)
        self.image_duration_spin.valueChanged.connect(
            lambda _: self._update_mark_labels()
        )
        file_row.addWidget(self.image_duration_label)
        file_row.addWidget(self.image_duration_spin)
        panel_layout.addLayout(file_row)

        self.preview_stack = QStackedWidget()
        self.preview = PreviewLabel()
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background: #111;")
        self.preview_stack.addWidget(self.preview)
        self.preview_stack.addWidget(self.video_widget)
        panel_layout.addWidget(self.preview_stack, 1)

        self.slider = ClickableSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1)
        self.slider.valueChanged.connect(self._slider_changed)
        panel_layout.addWidget(self.slider)

        self.timeline = TimelineBar()
        self.timeline.seek_requested.connect(self._seek_seconds)
        panel_layout.addWidget(self.timeline)

        time_row = QHBoxLayout()
        self.time_label = QLabel("00:00:00 / 00:00:00")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.source_play_button = QPushButton("▶ 원본 재생")
        self.source_play_button.setEnabled(False)
        self.source_play_button.clicked.connect(
            lambda _checked=False: self._toggle_source_playback()
        )
        time_row.addWidget(self.source_play_button)
        time_row.addWidget(self.time_label, 1)
        panel_layout.addLayout(time_row)

        self.mark_label = QLabel("IN: --:--:--    OUT: --:--:--")
        self.mark_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark_row = QHBoxLayout()
        self.undo_mark_button = QPushButton("↶")
        self.undo_mark_button.setToolTip("구간 선택 되돌리기")
        self.undo_mark_button.setAccessibleName("구간 선택 뒤로")
        self.undo_mark_button.clicked.connect(
            lambda _checked=False: self._undo_mark_selection()
        )
        self.redo_mark_button = QPushButton("↷")
        self.redo_mark_button.setToolTip("구간 선택 다시 적용")
        self.redo_mark_button.setAccessibleName("구간 선택 앞으로")
        self.redo_mark_button.clicked.connect(
            lambda _checked=False: self._redo_mark_selection()
        )
        mark_row.addWidget(self.undo_mark_button)
        mark_row.addWidget(self.mark_label, 1)
        mark_row.addWidget(self.redo_mark_button)
        panel_layout.addLayout(mark_row)

        controls = QHBoxLayout()
        self.step_buttons = []
        for text, seconds in (
            ("⏮ -10초", -10),
            ("◀ -1초", -1),
            ("▶ +1초", 1),
            ("▶▶ +10초", 10),
        ):
            button = QPushButton(text)
            button.clicked.connect(
                lambda _checked=False, s=seconds: self._step(s)
            )
            self.step_buttons.append(button)
            controls.addWidget(button)
        self.in_button = QPushButton("IN 마크")
        self.in_button.setStyleSheet("background: #27ae60;")
        self.in_button.clicked.connect(
            lambda _checked=False: self._set_mark_in()
        )
        self.out_button = QPushButton("OUT 마크")
        self.out_button.setStyleSheet("background: #e74c3c;")
        self.out_button.clicked.connect(
            lambda _checked=False: self._set_mark_out()
        )
        self.clear_marks_button = QPushButton("구간 선택 취소")
        self.clear_marks_button.setStyleSheet("background: #7f8c8d;")
        self.clear_marks_button.clicked.connect(
            lambda _checked=False: self._clear_marks()
        )
        self.add_clip_button = QPushButton("구간 추가")
        self.add_clip_button.setStyleSheet("background: #e67e22;")
        self.add_clip_button.clicked.connect(
            lambda _checked=False: self._add_clip()
        )
        for button in (
            self.in_button,
            self.out_button,
            self.clear_marks_button,
            self.add_clip_button,
        ):
            controls.addWidget(button)
        panel_layout.addLayout(controls)
        return panel

    def _build_clip_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("clipPanel")
        panel.setMinimumWidth(300)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(QLabel("📋 클립 목록 (전체 재생 순서)"))

        self.clip_list = QListWidget()
        self.clip_list.currentItemChanged.connect(
            self._on_clip_list_selected
        )
        layout.addWidget(self.clip_list, 1)

        order_row = QHBoxLayout()
        self.up_button = QPushButton("▲ 순서 앞으로")
        self.up_button.clicked.connect(lambda: self._move_clip(-1))
        self.down_button = QPushButton("▼ 순서 뒤로")
        self.down_button.clicked.connect(lambda: self._move_clip(1))
        self.remove_button = QPushButton("선택 삭제")
        self.remove_button.clicked.connect(
            lambda _checked=False: self._remove_selected_clip()
        )
        order_row.addWidget(self.up_button)
        order_row.addWidget(self.down_button)
        order_row.addWidget(self.remove_button)
        layout.addLayout(order_row)

        move_row = QHBoxLayout()
        move_row.addWidget(QLabel("선택 클립 순서"))
        self.order_spin = QSpinBox()
        self.order_spin.setRange(1, 1)
        move_row.addWidget(self.order_spin)
        move_button = QPushButton("이동")
        move_button.clicked.connect(
            lambda _checked=False: self._move_clip_to_order()
        )
        move_row.addWidget(move_button)
        self.clear_clips_button = QPushButton("전체 클립 삭제")
        self.clear_clips_button.clicked.connect(
            lambda _checked=False: self._clear_clips()
        )
        layout.addLayout(move_row)
        layout.addWidget(self.clear_clips_button)
        layout.addWidget(self._build_title_card_controls())

        subtitle_row = QHBoxLayout()
        self.open_subtitle_button = QPushButton("자막 열기")
        self.open_subtitle_button.clicked.connect(
            lambda _checked=False: self._choose_subtitle()
        )
        self.narration_button = QPushButton("설명 녹음")
        self.narration_button.clicked.connect(
            lambda _checked=False: self._open_narration_dialog()
        )
        self.video_subtitle_button = QPushButton("영상 자막")
        self.video_subtitle_button.setToolTip(
            "편집 순서의 영상 음성을 자막으로 만들고 교정합니다."
        )
        self.video_subtitle_button.clicked.connect(
            lambda _checked=False: self._generate_video_subtitles()
        )
        self.subtitle_label = QLabel("(자막 미선택)")
        self.subtitle_label.setMinimumWidth(0)
        subtitle_row.addWidget(self.open_subtitle_button)
        subtitle_row.addWidget(self.narration_button)
        subtitle_row.addWidget(self.video_subtitle_button)
        subtitle_row.addWidget(self.subtitle_label, 1)
        layout.addLayout(subtitle_row)

        self.separate_vocals_checkbox = QCheckBox(
            "배경음 분리 후 자막 (음성만 추출)"
        )
        self.separate_vocals_checkbox.setToolTip(
            "옆 폴더의 음성분리(Demucs)로 배경음악·효과음을 제거한 뒤 "
            "자막을 생성합니다."
        )
        has_voice_sep = (
            Path(__file__).resolve().parents[2]
            / "voice separation"
            / "site-packages"
        ).is_dir()
        self.separate_vocals_checkbox.setEnabled(has_voice_sep)
        self.separate_vocals_checkbox.setChecked(has_voice_sep)
        layout.addWidget(self.separate_vocals_checkbox)

        sync_row = QHBoxLayout()
        sync_row.addWidget(QLabel("자막 싱크 (초)"))
        self.sync_spin = QDoubleSpinBox()
        self.sync_spin.setRange(-3600.0, 3600.0)
        self.sync_spin.setDecimals(1)
        self.sync_spin.setSingleStep(0.5)
        sync_row.addWidget(self.sync_spin)
        layout.addLayout(sync_row)

        self.export_button = QPushButton("💾 편집 영상 출력 (ffmpeg)")
        self.export_button.setStyleSheet(
            "background: #27ae60; font-weight: bold; padding: 10px;"
        )
        self.export_button.clicked.connect(
            lambda _checked=False: self._export_video()
        )
        layout.addWidget(self.export_button)
        return panel

