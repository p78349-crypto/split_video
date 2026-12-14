# encoding: utf-8
"""Place media dragged from the media pool into editor tracks."""

from pathlib import Path

from .audio_track import (
    MAX_MUSIC_LANES,
    MusicClip,
    assign_lanes,
    has_placed_music,
)
from .video_probe import is_audio_only


class MediaDropActions:
    def _drop_on_edit_track(self, path_text: str, row: int):
        path = Path(path_text)
        info = self._media_infos.get(path)
        if info is None and path.exists():
            info = self._media_infos.get(path.resolve())
        if info is not None:
            self._media_dropped_on_strip(str(info.path), row)
            return
        pending = getattr(self, "_pending_track_drops", [])
        pending.append((path_text, row))
        self._pending_track_drops = pending
        self._add_dropped_media([path_text])

    def _place_pending_track_drop(self, info):
        pending = getattr(self, "_pending_track_drops", [])
        kept = []
        placed = None
        for path_text, row in pending:
            candidate = Path(path_text)
            same = candidate == info.path
            if not same and candidate.exists():
                same = candidate.resolve() == info.path
            if same and placed is None:
                placed = row
            else:
                kept.append((path_text, row))
        self._pending_track_drops = kept
        if placed is not None:
            self._media_dropped_on_strip(str(info.path), placed)

    def _media_dropped_on_strip(self, path_text: str, row: int):
        path = Path(path_text)
        info = self._media_infos.get(path)
        if info is None:
            return
        if is_audio_only(info):
            self.audio_controls.add_music_clips(
                [MusicClip(path, info.duration)]
            )
            self.statusBar().showMessage(
                f"음악 트랙에 추가됨: {path.name}", 5000
            )
            return
        clip = self._clips.add(
            0.0,
            max(0.1, info.duration),
            source_path=path,
            is_image=info.is_image,
            has_audio=info.has_audio,
        )
        self._clips.order.remove(clip.uid)
        self._clips.order.insert(
            max(0, min(row, len(self._clips.order))), clip.uid
        )
        self._selected_clip_uid = clip.uid
        self._request_thumbnail(clip.uid)
        self._refresh_clip_views()
        clips = self._clips.clips_in_order()
        index = self._clips.order.index(clip.uid)
        self._set_sequence_cursor(
            sum(item.duration for item in clips[:index + 1])
        )
        self.statusBar().showMessage(
            f"클립 추가됨: {path.name}", 5000
        )

    def _music_dropped_on_lane(self, path_text: str, start: float):
        """미디어 풀 음악을 레인의 드롭 위치 시각에 배치 (겹침 허용)."""
        path = Path(path_text)
        info = self._media_infos.get(path)
        if info is None:
            return
        if not is_audio_only(info):
            self.statusBar().showMessage(
                "영상·사진은 위 편집 트랙에 놓으세요.", 5000
            )
            return
        clip = MusicClip(
            path,
            info.duration,
            start=None if start < 0 else round(start, 1),
        )
        controls = self.audio_controls
        candidate = controls.music_clips + [clip]
        limit = controls.active_lane_limit
        if (
            has_placed_music(candidate)
            and assign_lanes(candidate, max_lanes=limit) is None
        ):
            extra_hint = (
                " 필요하면 왼쪽 「＋ A3 트랙 추가」를 누르세요."
                if limit < MAX_MUSIC_LANES else ""
            )
            self.statusBar().showMessage(
                f"현재 열린 {limit}줄까지만 겹칠 수 있습니다."
                f"{extra_hint}",
                6000,
            )
            return
        controls.add_music_clips([clip])
        position = (
            "자동" if clip.start is None else f"{clip.start:.1f}초"
        )
        self.statusBar().showMessage(
            f"음악 배치됨: {path.name} ({position})", 5000
        )

    def _media_dropped_on_music(self, path_text: str, row: int):
        del row
        path = Path(path_text)
        info = self._media_infos.get(path)
        if info is None:
            return
        if not is_audio_only(info):
            self.statusBar().showMessage(
                "영상·사진은 위 편집 트랙에 놓으세요.", 5000
            )
            return
        self.audio_controls.add_music_clips(
            [MusicClip(path, info.duration)]
        )
        self.statusBar().showMessage(
            f"음악 트랙에 추가됨: {path.name}", 5000
        )
