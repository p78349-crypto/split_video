"""Audio-track clip data shared by the editor and FFmpeg exporter."""

from dataclasses import dataclass, replace
from pathlib import Path


MUSIC_CROSSFADE_SECONDS = 0.5
# 기본 음악 레인 수(A1·A2) 및 수동 추가 포함 최대 레인 수(A1~A3)
DEFAULT_MUSIC_LANES = 2
MAX_MUSIC_LANES = 3
# 클립/음악 공통 볼륨 허용 범위 (0% ~ 200%)
VOLUME_MIN = 0.0
VOLUME_MAX = 2.0


def validate_volume(volume: float, subject: str = "음량") -> float:
    if not VOLUME_MIN <= volume <= VOLUME_MAX:
        raise ValueError(
            f"{subject}은 {VOLUME_MIN * 100:.0f}%에서 "
            f"{VOLUME_MAX * 100:.0f}% 사이여야 합니다."
        )
    return volume


@dataclass(frozen=True)
class MusicClip:
    path: Path
    duration: float
    volume: float = 1.0
    # 타임라인 시작 시각(초). None이면 앞 곡에 이어서 자동 배치.
    start: float | None = None
    # 재생 길이(초). None이면 (duration - offset) 전체 사용.
    length: float | None = None
    # 음악 파일 앞부분 건너뛰기(초).
    offset: float = 0.0

    @property
    def play_duration(self) -> float:
        """실제 재생 길이 (앞·뒤 길이 조절 반영)."""
        remaining = max(0.0, self.duration - self.offset)
        if self.length is None:
            return remaining
        return min(self.length, remaining)

    def with_volume(self, volume: float) -> "MusicClip":
        return replace(self, volume=validate_volume(volume))

    def with_start(self, start: float | None) -> "MusicClip":
        if start is not None and start < 0:
            raise ValueError("시작 시각은 0초 이상이어야 합니다.")
        return replace(self, start=start)

    def with_length(self, length: float | None) -> "MusicClip":
        remaining = max(0.5, round(self.duration - self.offset, 3))
        if length is not None:
            length = max(0.5, min(round(length, 1), remaining))
            if length >= remaining - 1e-6:
                length = None
        return replace(self, length=length)

    def trim_front(
        self, current_start: float, new_start: float
    ) -> "MusicClip":
        """오른쪽 끝 시각을 고정한 채 왼쪽 가장자리를 끌어 앞부분 조절."""
        current_end = current_start + self.play_duration
        min_start = max(0.0, current_start - self.offset)
        max_start = max(min_start, current_end - 0.5)
        clamped = round(max(min_start, min(new_start, max_start)), 1)
        delta = round(clamped - current_start, 1)
        new_offset = max(0.0, round(self.offset + delta, 1))
        new_play = max(0.5, round(current_end - clamped, 1))
        remaining = max(0.5, round(self.duration - new_offset, 1))
        new_length = (
            None if new_play >= remaining - 1e-6 else new_play
        )
        return replace(
            self,
            start=clamped,
            offset=new_offset,
            length=new_length,
        )


def has_placed_music(clips: list[MusicClip]) -> bool:
    """시작 시각이 지정된 음악이 하나라도 있으면 배치 모드."""
    return any(clip.start is not None for clip in clips)


def effective_starts(clips: list[MusicClip]) -> list[float]:
    """자동(None) 시작은 앞 곡 끝에 이어붙여 실제 시작 시각 계산."""
    starts = []
    cursor = 0.0
    for clip in clips:
        start = clip.start if clip.start is not None else cursor
        starts.append(start)
        cursor = start + clip.play_duration
    return starts


def assign_lanes(
    clips: list[MusicClip], max_lanes: int = MAX_MUSIC_LANES
) -> list[int] | None:
    """겹침에 따라 음악별 레인(0~)을 배정.

    같은 시각 겹침이 max_lanes를 넘으면 None을 반환합니다.
    """
    starts = effective_starts(clips)
    order = sorted(range(len(clips)), key=lambda i: starts[i])
    lane_ends: list[float] = []
    lanes = [0] * len(clips)
    epsilon = 1e-6
    for index in order:
        start = starts[index]
        end = start + clips[index].play_duration
        for lane, lane_end in enumerate(lane_ends):
            if lane_end <= start + epsilon:
                lane_ends[lane] = end
                lanes[index] = lane
                break
        else:
            if len(lane_ends) >= max_lanes:
                return None
            lane_ends.append(end)
            lanes[index] = len(lane_ends) - 1
    return lanes
