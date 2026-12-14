# encoding: utf-8
"""Fixed-scale time-to-pixel conversion for independent music lanes.

한 음악 블록을 드래그하거나 앞·뒤 길이를 조절해도 초당 픽셀 배율
(_anchor_duration)을 고정해 다른 음악 블록의 화면 위치가 절대
함께 움직이지 않도록 보장합니다.
"""

from __future__ import annotations

import math


class MusicTimelineScale:
    def __init__(self):
        self._video_duration = 0.0
        self._anchor_duration = 0.0
        self._last_count = 0

    @property
    def video_duration(self) -> float:
        return self._video_duration

    @property
    def anchor_duration(self) -> float:
        return self._anchor_duration

    def set_video_duration(
        self, duration: float, max_music_end: float
    ) -> None:
        self._video_duration = max(0.0, duration)
        if self._last_count == 0:
            self._anchor_duration = self._video_duration
        elif self._anchor_duration <= 0:
            self._anchor_duration = max(
                self._video_duration, max_music_end
            )
        else:
            self._anchor_duration = max(
                self._anchor_duration, self._video_duration
            )

    def sync_clips(self, clip_count: int, max_music_end: float) -> None:
        """클립 개수가 바뀔 때(초기 추가·전체 삭제)만 기준 배율을 갱신."""
        if clip_count == 0:
            self._last_count = 0
            self._anchor_duration = self._video_duration
            return
        if self._last_count == 0 or self._anchor_duration <= 0:
            self._anchor_duration = max(
                self._video_duration, max_music_end, 1.0
            )
        elif (
            clip_count > self._last_count
            and max_music_end > self._anchor_duration
        ):
            # 이미 놓인 곡들의 위치가 흔들리지 않게 기존 배율을 유지하고
            # 넘치는 길이는 가로 스크롤 폭(canvas_width)으로 확장
            pass
        self._last_count = clip_count

    def px_per_sec(self, viewport_width: int) -> float:
        base = self._anchor_duration
        if base <= 0:
            return 0.0
        return max(1, viewport_width) / base

    def canvas_width(
        self, viewport_width: int, max_music_end: float
    ) -> int:
        vp = max(1, viewport_width)
        pps = self.px_per_sec(vp)
        if pps <= 0:
            return vp
        needed = math.ceil(max_music_end * pps)
        return max(vp, needed)

    def sec_to_px(self, seconds: float, viewport_width: int) -> int:
        return round(seconds * self.px_per_sec(viewport_width))

    def px_to_sec(self, x: float, viewport_width: int) -> float:
        pps = self.px_per_sec(viewport_width)
        if pps <= 0:
            return 0.0
        return x / pps
