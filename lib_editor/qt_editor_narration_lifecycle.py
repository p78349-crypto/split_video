# encoding: utf-8
"""Cleanup and editor locking for a narration dialog."""

from PyQt6.QtWidgets import QMessageBox


class NarrationDialogLifecycle:
    def _set_busy_state(self, busy: bool) -> None:
        self.editor._set_whisper_work_active(busy)
        widgets = (
            self.editor.media_pool_panel,
            self.editor.clip_panel,
            self.editor.slider,
            self.editor.timeline,
            self.editor.source_play_button,
            *self.editor.step_buttons,
            self.editor.undo_mark_button,
            self.editor.redo_mark_button,
            self.editor.in_button,
            self.editor.out_button,
            self.editor.clear_marks_button,
            self.editor.add_clip_button,
            self.editor.sequence_timeline,
            self.editor.preview_all_button,
            self.editor.play_selected_button,
            self.editor.strip_remove_button,
            self.editor.normalize_button,
            self.editor.clip_volume_slider,
            self.editor.clip_volume_spin,
            self.editor.strip,
            self.editor.waveform_bar,
            self.editor.audio_controls,
        )
        if busy:
            self._locked_widgets = [
                (widget, widget.isEnabled()) for widget in widgets
            ]
            for widget, _ in self._locked_widgets:
                widget.setEnabled(False)
            all_shortcuts = [
                *self.editor._keyboard_shortcuts,
                *getattr(self.editor, "_track_shortcuts", ()),
            ]
            self._locked_shortcuts = [
                (shortcut, shortcut.isEnabled())
                for shortcut in all_shortcuts
            ]
            for shortcut, _ in self._locked_shortcuts:
                shortcut.setEnabled(False)
        elif self._locked_widgets is not None:
            for widget, was_enabled in self._locked_widgets:
                widget.setEnabled(was_enabled)
            self._locked_widgets = None
            for shortcut, was_enabled in self._locked_shortcuts:
                shortcut.setEnabled(was_enabled)
            self._locked_shortcuts = None

    def _disconnect_player(self) -> None:
        if self._player is not None and self._player_connected:
            self._player.playbackStateChanged.disconnect(
                self._playback_state_changed
            )
        self._player_connected = False

    def _cancel_session(self) -> None:
        self._preview_timer.stop()
        was_waiting_for_preview = self._waiting_for_preview
        if self._session is not None:
            self._session.cancel()
        elif self._player is not None:
            self._player.pause()
        elif self._waiting_for_preview:
            player = self.editor._source_player
            if player is not None:
                player.pause()
        if was_waiting_for_preview and self.editor._info is not None:
            self.editor._set_source_playback_media(self.editor._info)
        self._disconnect_player()
        self._session = None
        self._waiting_for_preview = False
        self._set_busy_state(False)
        self._cleanup_session()
        self.start_button.setEnabled(bool(self._devices))
        self.device_combo.setEnabled(bool(self._devices))
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.pause_button.setText("일시정지")
        self.stop_button.setText("녹음 종료 및 자막 생성")

    def _cleanup_session(self) -> None:
        if self._session_dir is not None:
            self._session_dir.cleanup()
        self._session_dir = None
        self._player = None

    def closeEvent(self, event) -> None:
        if self._transcribing:
            event.ignore()
            return
        if self._pending_segments:
            answer = QMessageBox.question(
                self, "녹음 삭제",
                "아직 전사하지 못한 녹음이 있습니다. 창을 닫으면 녹음이 삭제됩니다. 닫을까요?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._pending_segments = None
            self._cleanup_session()
        if self._session is not None or self._waiting_for_preview:
            answer = QMessageBox.question(
                self, "녹음 취소", "현재 녹음을 취소하고 창을 닫을까요?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._cancel_session()
        super().closeEvent(event)
