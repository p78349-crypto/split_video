# encoding: utf-8
"""Music track state management mixin for AudioControls."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidgetItem

from .audio_track import (
    DEFAULT_MUSIC_LANES,
    MAX_MUSIC_LANES,
    VOLUME_MAX,
    VOLUME_MIN,
    MusicClip,
    assign_lanes,
    effective_starts,
    has_placed_music,
)
from .clip_manager import _fmt
from .qt_editor_music_lane import LANE_GAP, LANE_HEIGHT


class MusicTrackState:
    """음악 목록 및 레인별(A1~A3) 솔로·음소거·개별 음량 상태 관리."""

    @property
    def active_lane_limit(self) -> int:
        return MAX_MUSIC_LANES if self._extra_lane_enabled else (
            DEFAULT_MUSIC_LANES
        )

    def set_extra_lane_enabled(self, enabled: bool):
        extra_busy = (MAX_MUSIC_LANES - 1) in self.lane_bar.occupied_lanes
        if not enabled and extra_busy:
            return
        self._extra_lane_enabled = bool(enabled)
        self._update_lane_bar()

    @property
    def music_clips(self) -> list[MusicClip]:
        return list(self._music_clips)

    @property
    def effective_music_clips(self) -> list[MusicClip]:
        """레인별 S(솔로)·M(음소거)·볼륨(%)이 반영된 출력용 음악 목록."""
        lanes = assign_lanes(self._music_clips)
        if lanes is None:
            return list(self._music_clips)
        result = []
        for clip, ln in zip(self._music_clips, lanes):
            raw = round(clip.volume * self.lane_headers.lane_factor(ln), 4)
            result.append(
                clip.with_volume(min(VOLUME_MAX, max(VOLUME_MIN, raw)))
            )
        return result

    @property
    def selected_music_index(self) -> int:
        return self.track_list.currentRow()

    @property
    def source_gain(self) -> float:
        return 1.0

    @property
    def music_gain(self) -> float:
        return 1.0

    def add_music_clips(self, clips: list[MusicClip]):
        self._music_clips.extend(clips)
        lanes = assign_lanes(self._music_clips, max_lanes=MAX_MUSIC_LANES)
        if lanes is not None and any(
            lane >= DEFAULT_MUSIC_LANES for lane in lanes
        ):
            self._extra_lane_enabled = True
        self._refresh_track_list(len(self._music_clips) - 1)

    def replace_selected_music(self, clip: MusicClip):
        index = self.selected_music_index
        if 0 <= index < len(self._music_clips):
            self._music_clips[index] = clip
            self._refresh_track_list(index)

    def remove_selected_music(self):
        index = self.selected_music_index
        if not 0 <= index < len(self._music_clips):
            return
        pinned = self._pinned_clips()
        pinned.pop(index)
        self._music_clips = pinned
        next_index = min(index, len(self._music_clips) - 1)
        self._refresh_track_list(next_index)

    def move_selected_music(self, direction: int):
        index = self.selected_music_index
        target = index + direction
        if not 0 <= index < len(self._music_clips):
            return
        if not 0 <= target < len(self._music_clips):
            return
        self._music_clips[index], self._music_clips[target] = (
            self._music_clips[target],
            self._music_clips[index],
        )
        self._refresh_track_list(target)

    def clear_music(self):
        self._music_clips.clear()
        self._refresh_track_list(-1)

    def sync_order_from_list(self):
        """드래그로 바뀐 목록 순서를 음악 순서에 반영."""
        order = []
        for row in range(self.track_list.count()):
            item = self.track_list.item(row)
            order.append(item.data(Qt.ItemDataRole.UserRole))
        if sorted(order) != list(range(len(self._music_clips))):
            return
        self._music_clips = [self._music_clips[i] for i in order]
        self._refresh_track_list(self.track_list.currentRow())

    def delete_lane_music(self, lane: int):
        lanes = assign_lanes(self._music_clips)
        if lanes is None:
            return
        indices = [i for i, assigned in enumerate(lanes) if assigned == lane]
        if not indices:
            return
        target = (
            self.selected_music_index
            if self.selected_music_index in indices
            else indices[-1]
        )
        pinned = self._pinned_clips()
        pinned.pop(target)
        self._music_clips = pinned
        next_index = min(target, len(self._music_clips) - 1)
        self._refresh_track_list(next_index)

    def select_lane_music(self, lane: int):
        lanes = assign_lanes(self._music_clips)
        if lanes is None:
            return
        for idx, assigned in enumerate(lanes):
            if assigned == lane:
                self.track_list.setCurrentRow(idx)
                return

    def _on_lane_block_clicked(self, index: int):
        self.track_list.setCurrentRow(index)

    def _refresh_music_item(self, index: int):
        item = self.track_list.item(index)
        if item is not None:
            item.setText(
                self._track_label(index + 1, self._music_clips[index])
            )

    def _pinned_clips(self) -> list[MusicClip]:
        starts = effective_starts(self._music_clips)
        return [
            clip if clip.start is not None else clip.with_start(start)
            for clip, start in zip(self._music_clips, starts)
        ]

    def _commit_music_clips(
        self, candidate: list[MusicClip], index: int
    ) -> bool:
        del index
        if (
            has_placed_music(candidate)
            and assign_lanes(
                candidate, max_lanes=self.active_lane_limit
            ) is None
        ):
            return False
        self._music_clips = candidate
        for idx in range(len(self._music_clips)):
            self._refresh_music_item(idx)
        self._update_lane_bar()
        return True

    def _apply_music_start(
        self, index: int, start: float | None
    ) -> bool:
        """드래그/더블클릭으로 바뀐 시작 시각 적용 (초과 시 무시)."""
        if not 0 <= index < len(self._music_clips):
            return False
        candidate = (
            list(self._music_clips)
            if start is None else self._pinned_clips()
        )
        candidate[index] = candidate[index].with_start(start)
        return self._commit_music_clips(candidate, index)

    def _on_lane_block_moved(self, index: int, start: float):
        self._apply_music_start(index, round(start, 1))

    def _on_lane_block_reset(self, index: int):
        self._apply_music_start(index, None)

    def _on_lane_block_resized(self, index: int, length: float):
        if not 0 <= index < len(self._music_clips):
            return
        candidate = self._pinned_clips()
        candidate[index] = candidate[index].with_length(length)
        self._commit_music_clips(candidate, index)

    def _on_lane_block_front_trimmed(self, index: int, trimmed: MusicClip):
        if not 0 <= index < len(self._music_clips):
            return
        candidate = self._pinned_clips()
        candidate[index] = trimmed
        self._commit_music_clips(candidate, index)

    def set_music_volume(self, index: int, volume: float):
        if not 0 <= index < len(self._music_clips):
            return
        clip = self._music_clips[index].with_volume(volume)
        self._music_clips[index] = clip
        item = self.track_list.item(index)
        if item is not None:
            item.setText(self._track_label(index + 1, clip))
        self._update_action_states()

    @staticmethod
    def _track_label(rank: int, clip: MusicClip) -> str:
        vol = f"  🔊{round(clip.volume * 100)}%" if clip.volume != 1.0 else ""
        st = f"  ⏱{clip.start:.1f}s" if clip.start is not None else ""
        off = f"  ⏭+{clip.offset:.1f}s" if clip.offset > 0 else ""
        cut = (
            f"  ✂{clip.play_duration:.1f}s"
            if clip.length is not None or clip.offset > 0 else ""
        )
        return (
            f"{rank:02d}  {clip.path.name}{vol}{st}{off}{cut}\n"
            f"{_fmt(clip.duration)}"
        )

    def _lane_factors(self) -> tuple[float, ...]:
        return tuple(
            self.lane_headers.lane_factor(i)
            for i in range(MAX_MUSIC_LANES)
        )

    def _update_lane_bar(self):
        for clip in self._music_clips:
            key = str(clip.path)
            if (
                key in self._music_peaks
                or key in self._music_peaks_pending
            ):
                continue
            self._music_peaks_pending.add(key)
            self.music_peaks_needed.emit(key, clip.duration)
        self.lane_bar.set_state(
            self._music_clips,
            self.selected_music_index,
            self._music_peaks,
            self._lane_factors(),
            self.active_lane_limit,
        )
        visible = self.lane_bar.lane_count
        self.lane_headers.set_lane_count(
            visible, self.lane_bar.occupied_lanes
        )
        self.lane_scroll.setFixedHeight(
            6 + visible * (LANE_HEIGHT + LANE_GAP) + 24
        )

    def set_music_peaks(self, path_text: str, peaks: list):
        self._music_peaks_pending.discard(path_text)
        self._music_peaks[path_text] = peaks
        self._update_lane_bar()

    def music_peaks_failed(self, path_text: str):
        self._music_peaks_pending.discard(path_text)

    def _refresh_track_list(self, selected: int):
        self.track_list.clear()
        for index, clip in enumerate(self._music_clips, 1):
            item = QListWidgetItem(self._track_label(index, clip))
            item.setToolTip(str(clip.path))
            item.setData(Qt.ItemDataRole.UserRole, index - 1)
            self.track_list.addItem(item)
        if self._music_clips:
            self.track_list.setCurrentRow(selected)
        self._update_action_states()

    def _update_action_states(self, _row: int = -1):
        self._update_lane_bar()
