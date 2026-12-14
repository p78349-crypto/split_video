# encoding: utf-8
"""Output-sequence cursor actions."""

from .clip_manager import _fmt


class SequenceActions:
    def _set_sequence_cursor(self, position: float):
        self._sequence_cursor = max(0.0, position)
        self.sequence_cursor_label.setText(_fmt(self._sequence_cursor))
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(), self._sequence_cursor
        )
