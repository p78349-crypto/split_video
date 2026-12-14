# encoding: utf-8
"""Undo and redo history for IN/OUT mark selections."""


class MarkSelectionHistory:
    def _reset_mark_history(self):
        self._mark_undo_history.clear()
        self._mark_redo_history.clear()
        self._update_mark_history_buttons()

    def _record_mark_state(self):
        self._mark_undo_history.append((self._mark_in, self._mark_out))
        self._mark_redo_history.clear()
        self._update_mark_history_buttons()

    def _undo_mark_selection(self):
        self._restore_mark_state(
            self._mark_undo_history,
            self._mark_redo_history,
            "구간 선택을 되돌렸습니다.",
        )

    def _redo_mark_selection(self):
        self._restore_mark_state(
            self._mark_redo_history,
            self._mark_undo_history,
            "구간 선택을 다시 적용했습니다.",
        )

    def _restore_mark_state(self, source, destination, message):
        if not source:
            return
        destination.append((self._mark_in, self._mark_out))
        self._mark_in, self._mark_out = source.pop()
        self._update_mark_labels()
        self._update_mark_history_buttons()
        self.statusBar().showMessage(message, 5000)

    def _update_mark_history_buttons(self):
        self.undo_mark_button.setEnabled(bool(self._mark_undo_history))
        self.redo_mark_button.setEnabled(bool(self._mark_redo_history))
