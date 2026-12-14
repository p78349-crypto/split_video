# encoding: utf-8
"""Keyboard shortcuts for video navigation and range selection."""

from functools import partial

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut


def install_editor_shortcuts(window, parent):
    bindings = (
        ("I", window._set_mark_in),
        ("O", window._set_mark_out),
        ("Escape", window._clear_marks),
        ("Left", partial(window._step, -1)),
        ("Right", partial(window._step, 1)),
        ("Shift+Left", partial(window._step, -10)),
        ("Shift+Right", partial(window._step, 10)),
        ("F9", window._add_clip_from_keyboard),
    )
    shortcuts = []
    for sequence, action in bindings:
        shortcut = QShortcut(QKeySequence(sequence), parent)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(action)
        if sequence not in (
            "Left", "Right", "Shift+Left", "Shift+Right"
        ):
            shortcut.setAutoRepeat(False)
        shortcuts.append(shortcut)
    return shortcuts
