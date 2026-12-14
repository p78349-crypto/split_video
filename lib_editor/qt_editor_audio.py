"""Background-music controls: DaVinci Resolve-style A1~A3 headers + lanes."""

from PyQt6.QtCore import QEvent, Qt, QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QListWidget,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .audio_track import (
    DEFAULT_MUSIC_LANES,
    MUSIC_CROSSFADE_SECONDS,
    MusicClip,
)
from .qt_editor_audio_state import MusicTrackState
from .qt_editor_labels import TRACK_HEADER_WIDTH
from .qt_editor_music_header import MusicLaneHeaderColumn
from .qt_editor_music_lane import LANE_GAP, LANE_HEIGHT, MusicLaneBar
from .qt_editor_track_edit import ReorderableList


class AudioControls(QWidget, MusicTrackState):
    add_music_requested = pyqtSignal()
    replace_music_requested = pyqtSignal()
    remove_music_requested = pyqtSignal()
    move_music_up_requested = pyqtSignal()
    move_music_down_requested = pyqtSignal()
    clear_music_requested = pyqtSignal()
    music_peaks_needed = pyqtSignal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._music_clips: list[MusicClip] = []
        self._music_peaks: dict[str, list[float]] = {}
        self._music_peaks_pending: set[str] = set()
        self._extra_lane_enabled = False
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 2, 0, 2)
        outer.setSpacing(8)
        outer.addWidget(
            self._build_music_header(), 0, Qt.AlignmentFlag.AlignTop
        )
        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(4)
        self._build_music_content(content)
        outer.addLayout(content, 1)
        self._update_action_states()

    def _build_music_header(self) -> QWidget:
        self.lane_headers = MusicLaneHeaderColumn(
            LANE_HEIGHT, LANE_GAP, self
        )
        self.lane_headers.changed.connect(self._update_lane_bar)
        self.lane_headers.delete_lane_requested.connect(
            self.delete_lane_music
        )
        self.lane_headers.select_lane_requested.connect(
            self.select_lane_music
        )
        self.lane_headers.extra_lane_toggled.connect(
            self.set_extra_lane_enabled
        )
        return self.lane_headers

    def _build_music_content(self, content: QVBoxLayout):
        self.lane_bar = MusicLaneBar()
        self.lane_bar.music_clicked.connect(
            self._on_lane_block_clicked
        )
        self.lane_bar.music_move_requested.connect(
            self._on_lane_block_moved
        )
        self.lane_bar.music_reset_requested.connect(
            self._on_lane_block_reset
        )
        self.lane_bar.music_resize_requested.connect(
            self._on_lane_block_resized
        )
        self.lane_bar.music_front_trim_requested.connect(
            self._on_lane_block_front_trimmed
        )
        self.lane_scroll = QScrollArea()
        self.lane_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.lane_scroll.setWidgetResizable(True)
        self.lane_scroll.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.lane_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.lane_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.lane_scroll.setFixedHeight(
            6 + DEFAULT_MUSIC_LANES * (LANE_HEIGHT + LANE_GAP) + 24
        )
        self.lane_scroll.setWidget(self.lane_bar)
        self.lane_scroll.installEventFilter(self)
        content.addWidget(self.lane_scroll)

        self.track_list = ReorderableList()
        self.track_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.track_list.setFlow(QListWidget.Flow.LeftToRight)
        self.track_list.setWrapping(False)
        self.track_list.setMovement(QListWidget.Movement.Snap)
        self.track_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.track_list.setGridSize(QSize(190, 56))
        self.track_list.setMinimumHeight(72)
        self.track_list.setMaximumHeight(80)
        self.track_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.track_list.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.track_list.setToolTip(
            "음악 트랙 — 끌어서 순서를 바꾸고, Del/우클릭으로 "
            f"삭제합니다. 자동 배치 곡 사이에는 "
            f"{MUSIC_CROSSFADE_SECONDS:.1f}초 크로스페이드가 "
            "적용됩니다."
        )
        self.track_list.currentRowChanged.connect(
            self._update_action_states
        )
        self.track_list.order_changed.connect(
            self.sync_order_from_list
        )
        self.track_list.setVisible(False)
        content.addWidget(self.track_list)

    def eventFilter(self, watched, event):
        if watched is self.lane_scroll and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            top = self.window()
            if top is not None and top.isVisible():
                self.lane_bar.set_viewport_width(
                    max(1, self.lane_scroll.width())
                )
        return super().eventFilter(watched, event)

