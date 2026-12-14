# encoding: utf-8
"""
클립 목록 상태 관리
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class Clip:
    uid: int          # 추가 순서 번호 (변하지 않음)
    start: float      # 초
    end: float        # 초
    thumb_path: Path | None = None  # 썸네일 이미지 경로
    source_path: Path | None = None
    is_image: bool = False
    has_audio: bool = False
    volume: float = 1.0  # 클립별 원본 소리 음량 (0.0~2.0)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def label(self) -> str:
        source = f"{self.source_path.name}  " if self.source_path else ""
        volume = (
            f"  🔊{round(self.volume * 100)}%"
            if self.volume != 1.0 else ""
        )
        return (
            f"[{self.uid}]  {source}{_fmt(self.start)} → "
            f"{_fmt(self.end)}  ({_fmt(self.duration)}){volume}"
        )


def _fmt(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


class ClipManager:
    """
    클립의 추가/삭제/순서 변경을 관리.
    self.order = [uid, uid, ...] 형식으로 재생 순서를 보관.
    """

    def __init__(self):
        self._clips: dict[int, Clip] = {}
        self.order: list[int] = []
        self._next_uid: int = 1

    # Basic clip operations
    def add(
        self,
        start: float,
        end: float,
        thumb_path: Path | None = None,
        source_path: Path | None = None,
        is_image: bool = False,
        has_audio: bool = False,
    ) -> Clip:
        if end <= start:
            raise ValueError(
                f"OUT({end:.2f})이 IN({start:.2f})보다 앞입니다.")
        uid = self._next_uid
        self._next_uid += 1
        clip = Clip(
            uid=uid,
            start=start,
            end=end,
            thumb_path=thumb_path,
            source_path=source_path,
            is_image=is_image,
            has_audio=has_audio,
        )
        self._clips[uid] = clip
        self.order.append(uid)
        return clip

    def insert_at(
        self,
        start: float,
        end: float,
        position: float,
        source_path: Path,
        is_image: bool = False,
        has_audio: bool = False,
    ) -> tuple[Clip, Clip | None]:
        clip = self.add(
            start,
            end,
            source_path=source_path,
            is_image=is_image,
            has_audio=has_audio,
        )
        self.order.remove(clip.uid)
        position = max(0.0, position)
        elapsed = 0.0
        for index, uid in enumerate(self.order):
            existing = self._clips[uid]
            clip_end = elapsed + existing.duration
            if position <= elapsed:
                self.order.insert(index, clip.uid)
                return clip, None
            if position < clip_end:
                split_offset = position - elapsed
                if split_offset <= 0.001:
                    self.order.insert(index, clip.uid)
                    return clip, None
                if existing.duration - split_offset <= 0.001:
                    self.order.insert(index + 1, clip.uid)
                    return clip, None
                split_at = existing.start + split_offset
                old_end = existing.end
                existing.end = split_at
                right_clip = self.add(
                    split_at,
                    old_end,
                    source_path=existing.source_path,
                    is_image=existing.is_image,
                    has_audio=existing.has_audio,
                )
                right_clip.volume = existing.volume
                self.order.remove(right_clip.uid)
                self.order[index + 1:index + 1] = [
                    clip.uid,
                    right_clip.uid,
                ]
                return clip, right_clip
            elapsed = clip_end
        self.order.append(clip.uid)
        return clip, None

    def remove(self, uid: int):
        self._clips.pop(uid, None)
        if uid in self.order:
            self.order.remove(uid)

    def clear(self):
        self._clips.clear()
        self.order.clear()
        self._next_uid = 1

    # Sequence reordering
    def move_up(self, uid: int):
        if uid not in self.order:
            return
        i = self.order.index(uid)
        if i > 0:
            self.order[i - 1], self.order[i] = \
                self.order[i], self.order[i - 1]

    def move_down(self, uid: int):
        if uid not in self.order:
            return
        i = self.order.index(uid)
        if i < len(self.order) - 1:
            self.order[i], self.order[i + 1] = \
                self.order[i + 1], self.order[i]

    def set_order(self, new_order: list[int]):
        """Treeview 드래그 후 전체 순서 교체"""
        self.order = [uid for uid in new_order
                      if uid in self._clips]

    # Lookups
    def get(self, uid: int) -> Clip | None:
        return self._clips.get(uid)

    def clips_in_order(self) -> list[Clip]:
        return [self._clips[uid] for uid in self.order
                if uid in self._clips]

    def __bool__(self) -> bool:
        return bool(self._clips)

    def __len__(self) -> int:
        return len(self.order)
