import unittest
from pathlib import Path

from lib_editor.clip_manager import ClipManager


class ClipManagerInsertionTests(unittest.TestCase):
    def test_insert_before_and_after_sequence(self):
        manager = ClipManager()
        first = manager.add(0.0, 2.0)
        last = manager.add(5.0, 8.0)

        before, _ = manager.insert_at(
            10.0, 12.0, 0.0, Path("before.mp4")
        )
        after, _ = manager.insert_at(
            12.0, 14.0, 100.0, Path("after.mp4")
        )

        self.assertEqual(
            manager.order, [before.uid, first.uid, last.uid, after.uid]
        )

    def test_insert_inside_clip_splits_source_and_preserves_metadata(self):
        manager = ClipManager()
        source = Path("source.mp4")
        original = manager.add(
            4.0, 14.0, source_path=source, has_audio=True
        )
        original.volume = 0.5

        inserted, right = manager.insert_at(
            20.0, 22.0, 4.0, Path("insert.mp4")
        )

        self.assertIsNotNone(right)
        self.assertEqual(manager.order, [original.uid, inserted.uid, right.uid])
        self.assertEqual((original.start, original.end), (4.0, 8.0))
        self.assertEqual((right.start, right.end), (8.0, 14.0))
        self.assertEqual(right.source_path, source)
        self.assertTrue(right.has_audio)
        self.assertEqual(right.volume, 0.5)
