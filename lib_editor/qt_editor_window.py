# encoding: utf-8
"""PyQt6 video editor window."""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from queue import Empty

from PyQt6.QtCore import Qt, QThreadPool, QTimer, QUrl
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QMessageBox,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .clip_manager import ClipManager, _fmt
from .qt_i18n import SUPPORTED_LANGUAGES, t as tr
from .qt_themes import THEMES, build_qss
from .qt_editor_actions import EditorActions
from .qt_editor_audio_actions import AudioActions
from .qt_editor_help import HelpActions
from .qt_editor_history import MarkSelectionHistory
from .qt_editor_narration import NarrationActions
from .qt_editor_panels import EditorPanels
from .qt_editor_shortcuts import install_editor_shortcuts
from .qt_editor_title_cards import TitleCardActions
from .qt_editor_narration_support import resolve_model, resolve_python
from .qt_editor_whisper_session import WhisperSession
from .video_probe import VideoInfo


def _data_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


class EditorWindow(
    QMainWindow, EditorActions, EditorPanels, MarkSelectionHistory,
    AudioActions, HelpActions, TitleCardActions,
    NarrationActions,
):
    def __init__(self):
        super().__init__()
        self._settings_path = _data_root() / "settings.json"
        self._ui_lang = "ko"
        self._ui_theme = "다크"
        self._load_ui_settings()
        self.setWindowTitle(tr(self._ui_lang, "win_title"))
        self.setMinimumSize(820, 700)
        self.setAcceptDrops(True)
        self.setStyleSheet(build_qss(self._ui_theme))

        self._info: VideoInfo | None = None
        self._media_infos: dict[Path, VideoInfo] = {}
        self._preview_mode = "source"
        self._preview_kind = None
        self._preview_generation = 0
        self._sequence_ready = False
        self._sequence_duration = 0.0
        self._sequence_preview_offset = 0.0
        self._sequence_preview_active_key = None
        self._sequence_preview_cache_key = None
        self._sequence_preview_cache_path = None
        self._sequence_preview_cache_temp_dir = None
        self._direct_preview_clip = None
        self._direct_preview_source: Path | None = None
        self._subtitle_path: Path | None = None
        self._clips = ClipManager()
        self._init_title_cards()
        self._sequence_cursor = 0.0
        self._mark_in: float | None = None
        self._mark_out: float | None = None
        self._mark_undo_history: list[
            tuple[float | None, float | None]
        ] = []
        self._mark_redo_history: list[
            tuple[float | None, float | None]
        ] = []
        self._selected_clip_uid: int | None = None
        self._thumbs: dict[int, QPixmap] = {}
        self._waveforms: dict[int, list[float]] = {}
        self._waveform_ranges: dict[int, tuple[float, float]] = {}
        self._waveform_pending: set[int] = set()
        self._frame_request_id = 0

        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(3)
        self._whisper_loading = False
        self._whisper_work_active = False
        self._whisper_session = WhisperSession(_data_root(), self)
        self._whisper_session.state_changed.connect(self._whisper_state_changed)
        self._frame_timer = QTimer(self)
        self._frame_timer.setSingleShot(True)
        self._frame_timer.setInterval(120)
        self._frame_timer.timeout.connect(self._request_current_frame)

        self._build_ui()
        self._whisper_monitor = QTimer(self)
        self._whisper_monitor.setInterval(1000)
        self._whisper_monitor.timeout.connect(self._check_whisper_process)
        self._whisper_monitor.start()
        self._source_player = None
        self._keyboard_shortcuts = install_editor_shortcuts(
            self, self.preview_panel
        )
        self._setup_track_editing()
        self._update_mark_labels()
        self._update_mark_history_buttons()
        self._update_selection_controls()
        self._set_sequence_cursor(0.0)
        self.slider.setEnabled(False)
        self.in_button.setEnabled(False)
        self.out_button.setEnabled(False)
        self.add_clip_button.setEnabled(False)
        self.statusBar().showMessage("미디어를 불러와 편집을 시작하세요.")
        self._apply_initial_size()

    def _build_ui(self):
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(8, 8, 8, 4)
        layout.setSpacing(6)

        self.header_label = QLabel(tr(self._ui_lang, "header"))
        self.header_label.setObjectName("editorHeader")
        self.header_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header_row = QHBoxLayout()
        header_row.addWidget(self.header_label, 1)
        self.whisper_status = QLabel(tr(self._ui_lang, "whisper_off"))
        self.whisper_status.setObjectName("whisperStatus")
        header_row.addWidget(self.whisper_status)
        self.whisper_button = QPushButton(tr(self._ui_lang, "btn_model"))
        self.whisper_button.clicked.connect(
            lambda _checked=False: self._toggle_whisper_model()
        )
        header_row.addWidget(self.whisper_button)
        self.help_button = QPushButton(tr(self._ui_lang, "btn_help"))
        self.help_button.clicked.connect(
            lambda _checked=False: self._show_help()
        )
        header_row.addWidget(self.help_button)

        self.lang_combo = QComboBox()
        for code, name in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(name, code)
        idx = self.lang_combo.findData(self._ui_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        header_row.addWidget(self.lang_combo)

        self.theme_combo = QComboBox()
        for tname in THEMES:
            self.theme_combo.addItem(tname)
        self.theme_combo.setCurrentText(self._ui_theme)
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        header_row.addWidget(self.theme_combo)
        layout.addLayout(header_row)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(7)
        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.workspace_splitter.setChildrenCollapsible(False)
        self.workspace_splitter.setHandleWidth(5)
        self.media_pool_panel = self._build_media_pool_panel()
        self.workspace_splitter.addWidget(self.media_pool_panel)
        self.preview_panel = self._build_preview_panel()
        self.preview_panel.setMinimumWidth(320)
        self.workspace_splitter.addWidget(self.preview_panel)
        self.splitter.addWidget(self.workspace_splitter)
        self.clip_panel = self._build_clip_panel()
        self.splitter.addWidget(self.clip_panel)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self._build_strip_panel())
        self.setCentralWidget(central)

    def _load_ui_settings(self) -> None:
        if not self._settings_path.is_file():
            return
        try:
            data = json.loads(self._settings_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                if data.get("language"):
                    self._ui_lang = str(data["language"])
                if data.get("theme") in THEMES:
                    self._ui_theme = str(data["theme"])
        except Exception:
            pass

    def _save_ui_settings(self) -> None:
        try:
            data = {"language": self._ui_lang, "theme": self._ui_theme}
            self._settings_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def _on_theme_changed(self, name: str) -> None:
        if name in THEMES:
            self._ui_theme = name
            self.setStyleSheet(build_qss(name))
            self._save_ui_settings()

    def _on_lang_changed(self) -> None:
        code = self.lang_combo.currentData()
        if code:
            self._ui_lang = str(code)
            self.setWindowTitle(tr(self._ui_lang, "win_title"))
            self.header_label.setText(tr(self._ui_lang, "header"))
            if self._whisper_session.process is None:
                self.whisper_status.setText(tr(self._ui_lang, "whisper_off"))
                self.whisper_button.setText(tr(self._ui_lang, "btn_model"))
            self.help_button.setText(tr(self._ui_lang, "btn_help"))
            self.statusBar().showMessage(tr(self._ui_lang, "status_init"))
            self._save_ui_settings()

    def _toggle_whisper_model(self):
        if self._whisper_session.process is not None:
            self._whisper_session.stop()
            return
        try:
            root = _data_root()
            model, python = resolve_model(root), resolve_python(root)
        except (FileNotFoundError, RuntimeError) as exc:
            QMessageBox.warning(self, "Whisper 준비 실패", str(exc))
            return
        self._whisper_loading = True
        self.whisper_button.setEnabled(False)
        self._start_task(
            "Whisper 모델 실행",
            lambda: self._whisper_session.start(python, model),
            self._whisper_started,
            on_failed=self._whisper_start_failed,
        )

    def _whisper_started(self, _result):
        self._whisper_loading = False
        self.whisper_button.setEnabled(not self._whisper_work_active)

    def _whisper_start_failed(self, message):
        self._whisper_loading = False
        self.whisper_button.setEnabled(not self._whisper_work_active)
        QMessageBox.warning(self, "Whisper 실행", message)

    def _whisper_state_changed(self, state, detail):
        labels = {
            "stopped": "Whisper: 꺼짐",
            "loading": "Whisper: 실행 중...",
            "cuda": "Whisper: GPU 준비",
            "cpu": "Whisper: CPU 준비",
            "working": f"Whisper: {str(detail).upper()} 전사 중",
            "gpu_error": "Whisper: GPU 실패",
            "error": "Whisper: 오류",
        }
        self.whisper_status.setText(labels[state])
        self.whisper_status.setToolTip(detail)
        self.whisper_button.setText(
            "모델 종료" if state in ("cuda", "cpu", "working") else "모델 실행"
        )

    def _check_whisper_process(self):
        if not self._whisper_loading and not self._whisper_work_active:
            if self._whisper_session.process is not None and self._whisper_session.process.poll() is not None:
                self._whisper_session.check_process()
                self._whisper_session.stop()
                self._whisper_state_changed("error", "Whisper 프로세스가 예기치 않게 종료되었습니다.")

    def _ensure_whisper_ready(self):
        process = self._whisper_session.process
        if self._whisper_loading or self._whisper_work_active:
            QMessageBox.information(self, "Whisper", "Whisper 작업이 진행 중입니다.")
            return False
        if process is None or process.poll() is not None or not self._whisper_session.device:
            QMessageBox.information(
                self, "Whisper 모델 실행 필요",
                "먼저 오른쪽 위의 [모델 실행] 버튼을 눌러 주세요.",
            )
            return False
        return True

    def _set_whisper_work_active(self, active):
        self._whisper_work_active = active
        self.whisper_button.setEnabled(not active and not self._whisper_loading)

    def _apply_initial_size(self):
        self.ensurePolished()
        hint = self.sizeHint()
        min_hint = self.minimumSizeHint()
        width = max(1360, hint.width())
        height = max(1000, min_hint.height() + 60)
        screen = self.screen() or QApplication.primaryScreen()
        if (
            screen is not None
            and QApplication.platformName() != "offscreen"
        ):
            avail = screen.availableGeometry()
            width = min(width, max(820, avail.width() - 40))
            height = min(height, max(700, avail.height() - 60))
        clip_width = max(360, self.clip_panel.sizeHint().width() + 12)
        pool_width = 200
        preview_width = max(320, width - clip_width - pool_width - 28)
        self.workspace_splitter.setSizes([pool_width, preview_width])
        self.splitter.setSizes([pool_width + preview_width, clip_width])
        self.resize(width, height)

    def _make_step_handler(self, seconds: float) -> Callable[[], None]:
        def step():
            self._step(seconds)

        return step

    def _step(self, seconds: float):
        if self._info:
            self._seek_seconds(self.slider.value() / 1000 + seconds)

    def _seek_seconds(self, seconds: float):
        if not self._info:
            return
        if self._preview_mode == "sequence":
            self._exit_sequence_to_source()
        target_ms = max(
            0, min(self.slider.maximum(), round(seconds * 1000))
        )
        if self.slider.value() == target_ms:
            self._slider_changed(target_ms)
        else:
            self.slider.setValue(target_ms)

    def _slider_changed(self, value: int):
        if self._preview_mode == "sequence":
            return
        seconds = value / 1000
        duration = self._info.duration if self._info else 0.0
        self.time_label.setText(
            f"{_fmt(seconds)} / {_fmt(duration)}"
        )
        self._update_timeline()
        if self._source_is_playing():
            self._source_player.setPosition(value)
            return
        self.preview_stack.setCurrentWidget(self.preview)
        if self._info:
            self._frame_timer.start()

    def _request_current_frame(self):
        self._request_frame(self.slider.value() / 1000)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if paths:
            event.acceptProposedAction()
            self._add_dropped_media(paths)
            return
        super().dropEvent(event)

    def closeEvent(self, event):
        if self._whisper_loading or self._whisper_work_active:
            QMessageBox.information(self, "Whisper", "진행 중인 Whisper 작업을 마친 뒤 종료하세요.")
            event.ignore()
            return
        dialog = getattr(self, "_narration_dialog", None)
        if dialog is not None and not dialog.close():
            event.ignore()
            return
        self._whisper_monitor.stop()
        self._whisper_session.stop()
        if self._source_player is not None:
            self._source_player.stop()
            self._source_player.setSource(QUrl())
        if self._sequence_preview_cache_temp_dir is not None:
            self._sequence_preview_cache_temp_dir.cleanup()
        self._sequence_preview_cache_temp_dir = None
        self._sequence_preview_cache_path = None
        self._sequence_preview_cache_key = None
        if self._thread_pool.activeThreadCount() == 0:
            self._title_card_temp_dir.cleanup()
        super().closeEvent(event)


def main(log_failures=None):
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = EditorWindow()
    if log_failures is not None:
        timer = QTimer(app)

        def report_log_failure():
            try:
                path = log_failures.get_nowait()
            except Empty:
                return
            QMessageBox.critical(
                window, "오류 로그 저장 실패",
                f"오류 로그에 쓸 수 없습니다:\n{path}",
            )

        timer.timeout.connect(report_log_failure)
        timer.start(500)
    window.show()
    sys.exit(app.exec())
