# encoding: utf-8
"""Entry point for the modeless narration recorder window."""

from .qt_editor_narration_dialog import NarrationDialog


class NarrationActions:
    def _open_narration_dialog(self) -> None:
        dialog = getattr(self, "_narration_dialog", None)
        if dialog is not None:
            dialog.raise_()
            dialog.activateWindow()
            return
        if not self._ensure_whisper_ready():
            return
        dialog = NarrationDialog(self)
        self._narration_dialog = dialog
        dialog.destroyed.connect(
            lambda: setattr(self, "_narration_dialog", None)
        )
        dialog.show()
