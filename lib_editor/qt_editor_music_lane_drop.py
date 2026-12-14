# encoding: utf-8
"""Drag-and-drop handling for the music lane."""

from PyQt6.QtCore import Qt


class MusicLaneDrop:
    @staticmethod
    def _os_file_paths(event) -> list[str]:
        if not event.mimeData().hasUrls():
            return []
        return [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]

    @staticmethod
    def _pool_path(event) -> str | None:
        source = event.source()
        if source is None or not hasattr(source, "currentItem"):
            return None
        item = source.currentItem()
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, str) else None

    def dragEnterEvent(self, event):
        if self._os_file_paths(event) or self._pool_path(event):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._os_file_paths(event) or self._pool_path(event):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        os_paths = self._os_file_paths(event)
        if os_paths:
            event.acceptProposedAction()
            self.files_dropped.emit(os_paths)
            return
        pool_path = self._pool_path(event)
        if pool_path is not None:
            event.acceptProposedAction()
            if self._total_duration() > 0:
                start = round(
                    max(0.0, self.pixel_to_seconds(event.position().x())),
                    1,
                )
            else:
                start = -1.0
            self.music_file_dropped.emit(pool_path, start)
            return
        super().dropEvent(event)
