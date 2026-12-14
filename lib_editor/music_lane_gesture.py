# encoding: utf-8
"""Single-clip mouse drag and edge-trim gesture state for music lanes."""

from __future__ import annotations

from dataclasses import dataclass

from .audio_track import MusicClip


@dataclass
class MusicDragSession:
    kind: str  # "move" | "left" | "right"
    index: int
    base_clip: MusicClip
    base_start: float
    grab_offset_sec: float = 0.0


def edge_side(
    left_px: int, right_px: int, x: float, grip_px: int = 10
) -> str | None:
    grip = min(grip_px, max(3, (right_px - left_px) // 4))
    if left_px - 2 <= x <= left_px + grip:
        return "left"
    if right_px - grip <= x <= right_px + 2:
        return "right"
    return None


class MusicLaneGesture:
    """오직 선택된 단일 클립 하나의 이동·트림만 독립 계산합니다."""

    def __init__(self):
        self._session: MusicDragSession | None = None

    @property
    def active(self) -> bool:
        return self._session is not None

    def begin(
        self,
        index: int,
        clip: MusicClip,
        start_sec: float,
        cursor_sec: float,
        side: str | None,
    ) -> None:
        kind = side if side in ("left", "right") else "move"
        self._session = MusicDragSession(
            kind=kind,
            index=index,
            base_clip=clip,
            base_start=start_sec,
            grab_offset_sec=cursor_sec - start_sec,
        )

    def update(self, cursor_sec: float) -> tuple[str, int, object] | None:
        session = self._session
        if session is None:
            return None
        if session.kind == "left":
            trimmed = session.base_clip.trim_front(
                session.base_start, cursor_sec
            )
            return ("left", session.index, trimmed)
        if session.kind == "right":
            length = round(max(0.5, cursor_sec - session.base_start), 1)
            return ("right", session.index, length)
        new_start = max(
            0.0, round(cursor_sec - session.grab_offset_sec, 1)
        )
        return ("move", session.index, new_start)

    def clear(self) -> None:
        self._session = None
