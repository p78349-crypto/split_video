import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QApplication, QListWidgetItem

from lib_editor.qt_editor_window import EditorWindow
from lib_editor.video_probe import VideoInfo


class PoolSource:
    def source(self):
        return self.pool


class Enter(PoolSource, QDragEnterEvent):
    pass


class Drop(PoolSource, QDropEvent):
    pass


class TrackMediaDropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()
        self.window._request_thumbnail = lambda _uid: None
        self.window.show()
        self.app.processEvents()
        self.video = VideoInfo(
            Path("clip.mp4"), 8.0, 320, 180, 30.0, has_audio=True
        )
        self.window._media_infos[self.video.path] = self.video
        item = QListWidgetItem(self.video.path.name)
        item.setData(Qt.ItemDataRole.UserRole, str(self.video.path))
        self.pool = self.window.media_pool_list
        self.pool.addItem(item)
        self.pool.setCurrentItem(item)

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def _drop(self, widget, pos):
        mime = QMimeData()
        mime.setData("application/x-qabstractitemmodeldatalist", b"x")
        actions = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction
        buttons = Qt.MouseButton.LeftButton
        modifiers = Qt.KeyboardModifier.NoModifier
        enter = Enter(pos, actions, mime, buttons, modifiers)
        enter.pool = self.pool
        self.app.sendEvent(widget, enter)
        self.assertTrue(enter.isAccepted())
        event = Drop(QPointF(pos), actions, mime, buttons, modifiers)
        event.pool = self.pool
        self.app.sendEvent(widget, event)
        return event

    def test_color_bar_accepts_pool_video(self):
        timeline = self.window.sequence_timeline
        self.assertTrue(timeline.acceptDrops())
        self.assertTrue(self.window.strip.viewport().acceptDrops())
        dropped = self._drop(timeline, QPoint(12, 8))
        self.assertTrue(dropped.isAccepted())
        self.assertEqual(len(self.window._clips.order), 1)

    def test_waveform_accepts_pool_video(self):
        waveform = self.window.waveform_bar
        self.assertTrue(waveform.acceptDrops())
        dropped = self._drop(waveform, QPoint(8, 8))
        self.assertTrue(dropped.isAccepted())
        self.assertEqual(len(self.window._clips.order), 1)

    def test_drop_at_right_edge_appends(self):
        self.window._media_dropped_on_strip(str(self.video.path), 0)
        area = self.window.sequence_track_area
        dropped = self._drop(
            self.window.sequence_timeline,
            QPoint(area._content.width(), 8),
        )
        self.assertTrue(dropped.isAccepted())
        added = self.window._clips.clips_in_order()[-1]
        self.assertEqual(added.source_path, self.video.path)
        self.assertEqual(len(self.window._clips.order), 2)

    def test_unknown_file_is_placed_after_it_loads(self):
        image = VideoInfo(
            Path("still.png"), 3.0, 100, 100, 0.0, is_image=True
        )
        with patch.object(self.window, "_add_dropped_media") as add:
            self.window._drop_on_edit_track(str(image.path), 0)
        add.assert_called_once()
        self.window._media_infos[image.path] = image
        self.window._place_pending_track_drop(image)
        clips = self.window._clips.clips_in_order()
        self.assertEqual(clips[0].source_path, image.path)
        self.assertTrue(clips[0].is_image)
        self.assertEqual(self.window._pending_track_drops, [])


if __name__ == "__main__":
    unittest.main()
