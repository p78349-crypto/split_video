import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QFileDialog

from lib_editor.qt_editor_media_actions import MediaSourceActions
from lib_editor.qt_editor_window import EditorWindow


class MediaFolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_media_picker_remembers_selected_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            selected = root / "source.mp4"
            settings = Mock()
            settings.value.return_value = str(root)
            settings.status.return_value = QSettings.Status.NoError
            with (
                patch(
                    "lib_editor.qt_editor_media_actions.QSettings",
                    return_value=settings,
                ),
                patch.object(
                    QFileDialog,
                    "getOpenFileNames",
                    return_value=([str(selected)], ""),
                ) as dialog,
                patch.object(self.window, "_load_media") as load_media,
            ):
                self.window._choose_media()

        self.assertEqual(dialog.call_args.args[2], str(root))
        settings.setValue.assert_called_once_with(
            MediaSourceActions.LAST_FOLDER_KEY, str(root)
        )
        settings.sync.assert_called_once()
        load_media.assert_called_once_with(selected)

    def test_missing_saved_folder_falls_back_to_home(self):
        settings = Mock()
        settings.value.return_value = str(Path("Z:/missing-folder"))
        with patch(
            "lib_editor.qt_editor_media_actions.QSettings",
            return_value=settings,
        ):
            folder = self.window._last_media_folder()

        self.assertEqual(folder, str(Path.home()))


if __name__ == "__main__":
    unittest.main()
