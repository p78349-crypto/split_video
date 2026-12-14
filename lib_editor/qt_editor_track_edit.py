# encoding: utf-8
"""Delete shortcuts, context menus and drag-reorder for track views."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QAbstractItemView, QListWidget, QMenu

from .qt_editor_media_drop import MediaDropActions


class ReorderableList(QListWidget):
    """Icon-mode list whose items can be drag-reordered reliably.

    외부 미디어 풀에서 끌어온 항목은 media_dropped(path, row)로
    전달합니다.
    """

    order_changed = pyqtSignal()
    media_dropped = pyqtSignal(str, int)
    files_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    @staticmethod
    def _os_file_paths(event) -> list[str]:
        if not event.mimeData().hasUrls():
            return []
        return [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]

    def _external_path(self, event) -> str | None:
        source = event.source()
        if source is self or not isinstance(source, QListWidget):
            return None
        item = source.currentItem()
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, str) else None

    def _target_row(self, event) -> int:
        target_item = self.itemAt(event.position().toPoint())
        if target_item is None:
            return self.count()
        return self.row(target_item)

    def dragEnterEvent(self, event):
        if (
            event.source() is self
            or self._external_path(event) is not None
            or self._os_file_paths(event)
        ):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if (
            event.source() is self
            or self._external_path(event) is not None
            or self._os_file_paths(event)
        ):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        os_paths = self._os_file_paths(event)
        if os_paths:
            event.acceptProposedAction()
            self.files_dropped.emit(os_paths)
            return
        external = self._external_path(event)
        if external is not None:
            event.setDropAction(Qt.DropAction.IgnoreAction)
            event.accept()
            self.media_dropped.emit(external, self._target_row(event))
            return
        if event.source() is not self:
            event.ignore()
            return
        source_row = self.currentRow()
        if source_row < 0:
            event.ignore()
            return
        position = event.position().toPoint()
        target_item = self.itemAt(position)
        if target_item is None:
            target_row = self.count() - 1
        else:
            target_row = self.row(target_item)
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        if target_row == source_row:
            return
        item = self.takeItem(source_row)
        self.insertItem(target_row, item)
        self.setCurrentItem(item)
        self.order_changed.emit()


class FileDropList(QListWidget):
    """탐색기에서 파일을 끌어다 놓을 수 있는 목록 (미디어 풀용)."""

    files_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        # 아이템 뷰는 드롭이 viewport로 전달되므로 둘 다 켜야 함
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(
            QAbstractItemView.DragDropMode.DragDrop
        )
        self.setDropIndicatorShown(False)

    @staticmethod
    def _has_files(event) -> bool:
        return event.mimeData().hasUrls() and any(
            url.isLocalFile() for url in event.mimeData().urls()
        )

    def dragEnterEvent(self, event):
        if self._has_files(event):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._has_files(event):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if self._has_files(event):
            paths = [
                url.toLocalFile()
                for url in event.mimeData().urls()
                if url.isLocalFile()
            ]
            event.acceptProposedAction()
            self.files_dropped.emit(paths)
            return
        event.ignore()


class TrackEditActions(MediaDropActions):
    """Del-key deletion, right-click menus and drag reorder sync."""

    def _setup_track_editing(self):
        music_list = self.audio_controls.track_list
        music_lane = self.audio_controls.lane_bar
        self._track_shortcuts = [
            self._bind_delete_key(widget, self._remove_selected_clip)
            for widget in (self.strip, self.clip_list, self.waveform_bar)
        ] + [
            self._bind_delete_key(
                self.media_pool_list, self._remove_selected_media
            ),
            self._bind_delete_key(music_list, self._remove_music),
            self._bind_delete_key(music_lane, self._remove_music),
        ]

        for view in (self.media_pool_list, self.strip, self.clip_list):
            view.setContextMenuPolicy(
                Qt.ContextMenuPolicy.CustomContextMenu
            )
        self.media_pool_list.customContextMenuRequested.connect(
            self._media_pool_menu
        )
        self.strip.customContextMenuRequested.connect(
            lambda pos: self._clip_view_menu(self.strip, pos)
        )
        self.clip_list.customContextMenuRequested.connect(
            lambda pos: self._clip_view_menu(self.clip_list, pos)
        )
        self.waveform_bar.clip_menu_requested.connect(
            self._waveform_menu
        )
        music_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        music_list.customContextMenuRequested.connect(self._music_menu)
        music_lane.music_menu_requested.connect(self._music_lane_menu)

        self.strip.order_changed.connect(self._sync_strip_order)
        self.media_pool_list.setDragEnabled(True)
        self.strip.media_dropped.connect(self._media_dropped_on_strip)
        self.sequence_track_area.media_dropped.connect(
            self._drop_on_edit_track
        )
        music_list.media_dropped.connect(self._media_dropped_on_music)
        self.strip.files_dropped.connect(self._add_dropped_media)
        music_list.files_dropped.connect(self._add_dropped_media)
        music_lane.files_dropped.connect(self._add_dropped_media)
        music_lane.music_file_dropped.connect(
            self._music_dropped_on_lane
        )

    @staticmethod
    def _bind_delete_key(widget, action):
        shortcut = QShortcut(QKeySequence("Delete"), widget)
        shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        shortcut.activated.connect(action)
        return shortcut

    def _media_pool_menu(self, pos):
        item = self.media_pool_list.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():
            self.media_pool_list.setCurrentItem(item)
        selected_count = len(self.media_pool_list.selectedItems())
        label = (
            f"🗑 선택 미디어 삭제 ({selected_count}개)"
            if selected_count > 1
            else "🗑 선택 미디어 삭제"
        )
        menu = QMenu(self.media_pool_list)
        delete_action = menu.addAction(label)
        chosen = menu.exec(
            self.media_pool_list.viewport().mapToGlobal(pos)
        )
        if chosen == delete_action:
            self._remove_selected_media()

    def _clip_view_menu(self, view: QListWidget, pos):
        item = view.itemAt(pos)
        if item is None:
            return
        uid = item.data(Qt.ItemDataRole.UserRole)
        self._select_clip(uid, seek=False)
        menu = QMenu(view)
        delete_action = menu.addAction("🗑 선택 영상 삭제")
        chosen = menu.exec(view.viewport().mapToGlobal(pos))
        if chosen == delete_action:
            self._remove_selected_clip()

    def _waveform_menu(self, uid: int, global_pos):
        self._select_clip(uid, seek=False)
        menu = QMenu(self.waveform_bar)
        delete_action = menu.addAction("🗑 선택 영상 삭제")
        chosen = menu.exec(global_pos)
        if chosen == delete_action:
            self._remove_selected_clip()

    def _music_menu(self, pos):
        music_list = self.audio_controls.track_list
        item = music_list.itemAt(pos)
        if item is None:
            return
        music_list.setCurrentItem(item)
        menu = QMenu(music_list)
        delete_action = menu.addAction("🗑 선택 음악 삭제")
        chosen = menu.exec(music_list.viewport().mapToGlobal(pos))
        if chosen == delete_action:
            self._remove_music()

    def _music_lane_menu(self, index: int, global_pos):
        self.audio_controls.track_list.setCurrentRow(index)
        menu = QMenu(self.audio_controls.lane_bar)
        delete_action = menu.addAction("🗑 선택 음악 삭제")
        chosen = menu.exec(global_pos)
        if chosen == delete_action:
            self._remove_music()

    def _sync_strip_order(self):
        order = []
        for index in range(self.strip.count()):
            order.append(
                self.strip.item(index).data(Qt.ItemDataRole.UserRole)
            )
        self._clips.set_order(order)
        self._refresh_clip_views()

