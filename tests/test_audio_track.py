import unittest
from pathlib import Path

from lib_editor.audio_track import (
    MAX_MUSIC_LANES,
    MusicClip,
    assign_lanes,
    effective_starts,
    has_placed_music,
)


def _clip(duration: float, start: float | None = None) -> MusicClip:
    return MusicClip(Path("m.mp3"), duration, start=start)


class MusicPlacementTests(unittest.TestCase):
    def test_auto_starts_chain_after_previous_clip(self):
        clips = [_clip(10.0), _clip(5.0), _clip(3.0, start=2.0)]
        self.assertEqual(effective_starts(clips), [0.0, 10.0, 2.0])
        self.assertTrue(has_placed_music(clips))
        self.assertFalse(has_placed_music(clips[:2]))

    def test_overlapping_music_gets_separate_lanes(self):
        clips = [
            _clip(10.0, start=0.0),
            _clip(10.0, start=5.0),
            _clip(2.0, start=12.0),
        ]
        self.assertEqual(assign_lanes(clips), [0, 1, 0])

    def test_lane_limit_rejects_too_many_overlaps(self):
        clips = [
            _clip(10.0, start=0.0)
            for _ in range(MAX_MUSIC_LANES + 1)
        ]
        self.assertIsNone(assign_lanes(clips))
        self.assertIsNotNone(assign_lanes(clips[:MAX_MUSIC_LANES]))

    def test_with_start_rejects_negative_values(self):
        clip = _clip(5.0)
        self.assertEqual(clip.with_start(1.5).start, 1.5)
        self.assertIsNone(clip.with_start(None).start)
        with self.assertRaises(ValueError):
            clip.with_start(-1.0)

    def test_with_length_trims_and_affects_layout(self):
        clip = _clip(10.0)
        self.assertEqual(clip.play_duration, 10.0)
        trimmed = clip.with_length(4.0)
        self.assertEqual(trimmed.play_duration, 4.0)
        # 파일 길이 이상으로 늘리면 전체 길이(None)로 복귀
        self.assertIsNone(trimmed.with_length(99.0).length)
        # 최소 0.5초 보장
        self.assertEqual(clip.with_length(0.01).play_duration, 0.5)

        clips = [trimmed, _clip(5.0)]
        self.assertEqual(effective_starts(clips), [0.0, 4.0])
        overlapped = [
            _clip(10.0, start=0.0).with_length(3.0),
            _clip(10.0, start=4.0),
        ]
        self.assertEqual(assign_lanes(overlapped), [0, 0])


if __name__ == "__main__":
    unittest.main()
