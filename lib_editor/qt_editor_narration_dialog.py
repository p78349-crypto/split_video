# encoding: utf-8
"""Modeless UI for recording and transcribing sequence narration."""

import logging
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from .ffmpeg_paths import find_ffmpeg
from .narration_audio import AUDIO_INPUT_ERROR, audio_input_devices
from .qt_editor_narration_lifecycle import NarrationDialogLifecycle
from .qt_editor_multimedia import QMediaPlayer
from .qt_editor_narration_recording import NarrationRecordingSession
from .qt_editor_narration_support import (
    create_transcription_job,
    resolve_model,
    resolve_python,
)
from .qt_editor_workers import FunctionWorker


class NarrationDialog(NarrationDialogLifecycle, QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.setWindowTitle("편집 영상 설명 녹음")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(390)
        self._devices = audio_input_devices()
        self._session = None
        self._player = None
        self._player_connected = False
        self._session_dir = None
        self._waiting_for_preview = False
        self._transcribing = False
        self._locked_widgets = None
        self._locked_shortcuts = None
        self._worker = None
        self._pending_segments = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("미리보기 재생 중 마이크로 설명을 녹음합니다."))
        row = QHBoxLayout()
        row.addWidget(QLabel("마이크"))
        self.device_combo = QComboBox()
        self.device_combo.addItems(
            [device.description() for device in self._devices]
        )
        row.addWidget(self.device_combo, 1)
        layout.addLayout(row)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("녹음 시작")
        self.start_button.clicked.connect(
            lambda _checked=False: self._start()
        )
        self.pause_button = QPushButton("일시정지")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(
            lambda _checked=False: self._toggle_pause()
        )
        self.stop_button = QPushButton("녹음 종료 및 자막 생성")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(
            lambda _checked=False: self._finish_recording()
        )
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.stop_button)
        layout.addLayout(buttons)
        self.retry_button = QPushButton("녹음 전사 다시 시도")
        self.retry_button.clicked.connect(
            lambda _checked=False: self._retry_transcription()
        )
        self.retry_button.hide()
        layout.addWidget(self.retry_button)

        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(100)
        self._preview_timer.timeout.connect(self._check_preview_ready)
        self._set_initial_state()

    def _set_initial_state(self) -> None:
        if not self._devices:
            detail = AUDIO_INPUT_ERROR or "사용 가능한 마이크가 없습니다."
            self.status_label.setText(
                f"마이크 입력을 사용할 수 없습니다. {detail}"
            )
            self.start_button.setEnabled(False)
        else:
            self.status_label.setText(
                "전체 편집 순서를 처음부터 재생하며 녹음합니다."
            )

    def _start(self) -> None:
        if not self.editor._ensure_whisper_ready():
            return
        clips = self.editor._clips.clips_in_order()
        if not clips or (
            self.editor._info is None
            and any(clip.source_path is None for clip in clips)
        ):
            QMessageBox.warning(
                self, "클립 없음", "먼저 미디어와 편집 클립을 추가하세요."
            )
            return
        if not self._devices:
            QMessageBox.warning(
                self, "마이크 없음", "사용 가능한 마이크를 연결하세요."
            )
            return
        app_root = Path(__file__).resolve().parents[1]
        try:
            self._model_path = resolve_model(app_root)
            self._python_path = resolve_python(app_root)
            self._ffmpeg_path = find_ffmpeg()
        except (FileNotFoundError, RuntimeError) as exc:
            QMessageBox.warning(self, "Whisper 준비 필요", str(exc))
            return
        if not self.editor._ensure_source_player():
            QMessageBox.warning(
                self,
                "미리보기 사용 불가",
                "녹음 동기화에는 편집기 미리보기가 필요합니다.",
            )
            return
        self._session_dir = tempfile.TemporaryDirectory(
            prefix="editor_narration_"
        )
        self._waiting_for_preview = True
        self._set_busy_state(True)
        self.start_button.setEnabled(False)
        self.device_combo.setEnabled(False)
        self.stop_button.setText("준비 취소")
        self.stop_button.setEnabled(True)
        self.status_label.setText("편집 미리보기를 준비합니다...")
        if (
            self.editor._preview_mode == "sequence"
            and self.editor._preview_kind == "all"
            and self.editor._sequence_ready
        ):
            self._check_preview_ready()
            return
        self.editor._start_sequence_preview(
            clips,
            "all",
            0.0,
            on_failed=self._preview_failed,
        )
        self._preview_timer.start()

    def _check_preview_ready(self) -> None:
        player = self.editor._source_player
        if not self.editor._sequence_ready or player is None:
            return
        self._preview_timer.stop()
        self._waiting_for_preview = False
        player.pause()
        player.setPosition(0)
        self._player = player
        self._player.playbackStateChanged.connect(
            self._playback_state_changed
        )
        self._player_connected = True
        try:
            device = self._devices[self.device_combo.currentIndex()]
            self._session = NarrationRecordingSession(
                device,
                self._player,
                Path(self._session_dir.name),
                self,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            logging.getLogger(__name__).exception("녹음 시작 실패")
            self._cancel_session()
            QMessageBox.critical(self, "녹음 시작 실패", str(exc))
            return
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.stop_button.setText("녹음 종료 및 자막 생성")
        self.status_label.setText(
            "녹음 중입니다. 타임라인 탐색은 잠겨 있습니다."
        )

    def _preview_failed(self, message: str) -> None:
        del message
        self._cancel_session()
        self.status_label.setText("미리보기 준비에 실패했습니다.")

    def _toggle_pause(self) -> None:
        if self._session is None:
            return
        try:
            if self._session.is_recording:
                self._session.pause()
                self.pause_button.setText("계속")
                self.status_label.setText("일시정지 중입니다.")
            else:
                self._session.resume()
                self.pause_button.setText("일시정지")
                self.status_label.setText("녹음 중입니다.")
        except (OSError, RuntimeError, ValueError) as exc:
            logging.getLogger(__name__).exception("녹음 상태 변경 실패")
            QMessageBox.critical(self, "녹음 상태 변경 실패", str(exc))

    def _playback_state_changed(self, state) -> None:
        if (
            QMediaPlayer is not None
            and state == QMediaPlayer.PlaybackState.StoppedState
            and self._session is not None
            and self._session.is_recording
        ):
            self._finish_recording()

    def _finish_recording(self) -> None:
        if self._waiting_for_preview:
            self._cancel_session()
            self.status_label.setText("녹음을 취소했습니다.")
            return
        if self._session is None:
            return
        try:
            segments = self._session.stop()
        except (OSError, RuntimeError) as exc:
            logging.getLogger(__name__).exception("녹음 종료 실패")
            self._cancel_session()
            QMessageBox.critical(self, "녹음 종료 실패", str(exc))
            return
        self._disconnect_player()
        self._session = None
        if not segments:
            self._cancel_session()
            QMessageBox.warning(self, "녹음 없음", "녹음된 음성이 없습니다.")
            return
        self._begin_transcription(segments)

    def _begin_transcription(self, segments) -> None:
        if self._session_dir is None:
            return
        self._pending_segments = segments
        self.retry_button.hide()
        task, output_path = create_transcription_job(
            Path(self._session_dir.name),
            segments,
            self._python_path,
            self._model_path,
            self._ffmpeg_path,
            whisper_session=self.editor._whisper_session,
        )
        self._transcribing = True
        self.start_button.setEnabled(False)
        self.device_combo.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.progress.show()
        self.status_label.setText("Whisper가 설명 음성을 전사합니다...")
        self._output_path = output_path
        worker = FunctionWorker(task)
        worker.signals.completed.connect(self._transcription_ready)
        worker.signals.failed.connect(self._transcription_failed)
        self._worker = worker
        self.editor._thread_pool.start(worker)

    def _transcription_ready(self, output_path: Path) -> None:
        self.editor._subtitle_path = output_path
        self.editor.subtitle_label.setText(output_path.name)
        self.editor.statusBar().showMessage(
            f"설명 자막 생성 완료: {output_path}", 8000
        )
        self._pending_segments = None
        self._complete_transcription("자막을 생성해 현재 자막으로 연결했습니다.")

    def _transcription_failed(self, message: str) -> None:
        self._complete_transcription(
            "전사에 실패했습니다. 모델을 다시 실행한 뒤 재시도할 수 있습니다.",
            preserve_recording=True,
        )
        QMessageBox.critical(self, "Whisper 전사 실패", message)

    def _retry_transcription(self) -> None:
        if self._pending_segments and self.editor._ensure_whisper_ready():
            self._set_busy_state(True)
            self._begin_transcription(self._pending_segments)

    def _complete_transcription(self, status: str, preserve_recording: bool = False) -> None:
        self._transcribing = False
        self.progress.hide()
        self.start_button.setEnabled(bool(self._devices) and not preserve_recording)
        self.device_combo.setEnabled(bool(self._devices))
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.pause_button.setText("일시정지")
        self.stop_button.setText("녹음 종료 및 자막 생성")
        self.status_label.setText(status)
        self._set_busy_state(False)
        if preserve_recording:
            self.retry_button.show()
        else:
            self._cleanup_session()

