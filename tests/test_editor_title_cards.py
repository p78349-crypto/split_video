import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtWidgets import QApplication, QPushButton

from lib_editor.clip_manager import Clip
from lib_editor.ffmpeg_sequence import export_sequence
from lib_editor.frame_extractor import extract_frame
from lib_editor.qt_editor_title_cards import render_title_card
from lib_editor.qt_editor_window import EditorWindow


class EditorTitleCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = EditorWindow()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_initial_window_size_keeps_buttons_unclipped(self):
        self.window.show()
        self.app.processEvents()
        min_hint = self.window.minimumSizeHint()
        self.assertGreaterEqual(self.window.width(), min_hint.width())
        self.assertGreaterEqual(self.window.height(), min_hint.height())
        card_buttons = self.window.title_card_group.findChildren(
            QPushButton
        )
        self.assertEqual(len(card_buttons), 3)
        for button in (
            *card_buttons,
            self.window.clear_marks_button,
            self.window.video_subtitle_button,
        ):
            hint = button.minimumSizeHint()
            self.assertGreaterEqual(button.width(), hint.width())
            self.assertGreaterEqual(button.height(), hint.height())

    def test_title_cards_are_editable_and_pinned_to_sequence_ends(self):
        self.window.opening_title_input.setText("시작 문구")
        self.window.opening_title_duration.setValue(2.5)
        self.window._apply_opening_title()
        opening_uid = self.window._clips.order[0]

        self.window.closing_title_input.setText("끝 문구")
        self.window.closing_title_duration.setValue(4.0)
        self.window._apply_closing_title()
        closing_uid = self.window._clips.order[-1]

        middle_path = Path(self.window._title_card_temp_dir.name) / "중간.png"
        Image.new("RGB", (64, 48), "red").save(middle_path)
        middle = self.window._clips.add(
            0.0, 1.0, source_path=middle_path, is_image=True
        )
        self.window._refresh_clip_views()

        self.assertEqual(
            self.window._clips.order,
            [opening_uid, middle.uid, closing_uid],
        )
        self.assertEqual(self.window._clips.get(opening_uid).duration, 2.5)
        self.assertEqual(self.window._clips.get(closing_uid).duration, 4.0)
        self.assertTrue(self.window._opening_title_path.is_file())
        self.assertTrue(self.window._closing_title_path.is_file())

        clips = self.window._clips.clips_in_order()
        old_cache_key = self.window._sequence_cache_key(
            clips, "all", 0.0
        )
        self.window.opening_title_input.setText("수정된 제목")
        self.window.opening_title_duration.setValue(2.5)
        self.window._apply_opening_title()
        new_cache_key = self.window._sequence_cache_key(
            self.window._clips.clips_in_order(), "all", 0.0
        )
        self.assertNotEqual(old_cache_key, new_cache_key)

        self.window.opening_title_duration.setValue(1.5)
        self.window._apply_opening_title()

        self.assertEqual(len(self.window._clips), 3)
        self.assertEqual(self.window._clips.order[0], opening_uid)
        self.assertEqual(self.window._clips.get(opening_uid).duration, 1.5)

    def test_generated_title_cards_export_at_the_sequence_edges(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            opening = root / "opening.png"
            middle = root / "middle.png"
            closing = root / "closing.png"
            output = root / "sequence.mp4"
            render_title_card(opening, "START")
            render_title_card(closing, "END")
            Image.new("RGB", (64, 48), "red").save(middle)
            clips = [
                Clip(1, 0.0, 0.5, source_path=opening, is_image=True),
                Clip(2, 0.0, 0.5, source_path=middle, is_image=True),
                Clip(3, 0.0, 0.5, source_path=closing, is_image=True),
            ]

            export_sequence(clips, output, preview=True)
            first = extract_frame(output, 0.1, 64, 48)
            last = extract_frame(output, 1.1, 64, 48)
            middle_frame = extract_frame(output, 0.7, 64, 48)

        self.assertLess(max(first.getpixel((0, 0))), 5)
        self.assertLess(max(last.getpixel((0, 0))), 5)
        red, green, blue = middle_frame.getpixel((32, 24))
        self.assertGreater(red, green)
        self.assertGreater(red, blue)


if __name__ == "__main__":
    unittest.main()
