# encoding: utf-8
"""Accept pool and file drops on the whole edit track."""

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QListWidget


class TrackDropFilter(QObject):
    """색상 바·썸네일·파형 어디에 놓아도 같은 추가 처리로 보냅니다."""

    media_dropped = pyqtSignal(str, int)

    def __init__(self, track, parent=None):
        super().__init__(parent)
        self._track = track

    def watch(self, widget):
        widget.setAcceptDrops(True)
        widget.installEventFilter(self)
        viewport = getattr(widget, "viewport", None)
        if not callable(viewport):
            return
        view = viewport()
        view.setAcceptDrops(True)
        view.installEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (
            QEvent.Type.DragEnter,
            QEvent.Type.DragMove,
            QEvent.Type.Drop,
        ):
            return False
        if event.source() is self._track.strip:
            return False
        paths = _drop_paths(event)
        if not paths:
            return False
        event.acceptProposedAction()
        if kind == QEvent.Type.Drop:
            point = watched.mapToGlobal(event.position().toPoint())
            row = self._track.row_at_global(point)
            for offset, path in enumerate(paths):
                self.media_dropped.emit(path, row + offset)
        return True


def _drop_paths(event) -> list[str]:
    mime = event.mimeData()
    if mime.hasUrls():
        paths = [
            url.toLocalFile()
            for url in mime.urls()
            if url.isLocalFile()
        ]
        if paths:
            return paths
    source = event.source()
    if not isinstance(source, QListWidget):
        return []
    item = source.currentItem()
    if item is None:
        return []
    data = item.data(Qt.ItemDataRole.UserRole)
    return [data] if isinstance(data, str) else []
