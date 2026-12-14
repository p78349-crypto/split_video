# encoding: utf-8
"""Refresh the editor's clip list, thumbnails, and timeline."""

from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QListWidgetItem

from .clip_manager import _fmt


class ClipViewActions:
    def _refresh_clip_views(self):
        self._pin_title_cards()
        selected_uid = self._selected_clip_uid
        clip_blocker = QSignalBlocker(self.clip_list)
        strip_blocker = QSignalBlocker(self.strip)
        self.clip_list.clear()
        self.strip.clear()
        for rank, clip in enumerate(self._clips.clips_in_order(), 1):
            item = QListWidgetItem(
                f"#{rank}  [{clip.uid}]  {clip.label()}"
            )
            item.setData(Qt.ItemDataRole.UserRole, clip.uid)
            self.clip_list.addItem(item)

            thumbnail = QListWidgetItem(
                f"#{rank} {_fmt(clip.duration)}"
            )
            thumbnail.setToolTip(f"#{rank}  {clip.label()}")
            thumbnail.setData(Qt.ItemDataRole.UserRole, clip.uid)
            pixmap = self._thumbs.get(clip.uid)
            if pixmap is not None:
                thumbnail.setIcon(QIcon(pixmap))
            self.strip.addItem(thumbnail)
            if clip.uid == selected_uid:
                self.clip_list.setCurrentItem(item)
                self.strip.setCurrentItem(thumbnail)
        del clip_blocker, strip_blocker
        self.sequence_track_area.set_clips(self._clips.clips_in_order())
        self._refresh_waveforms()
        self._update_selection_controls()
        self._update_timeline()
        total_duration = sum(
            clip.duration for clip in self._clips.clips_in_order()
        )
        self.audio_controls.lane_bar.set_video_duration(total_duration)
        self._sequence_cursor = min(self._sequence_cursor, total_duration)
        self.sequence_cursor_label.setText(_fmt(self._sequence_cursor))
        self.sequence_timeline.set_state(
            self._clips.clips_in_order(), self._sequence_cursor
        )

    def _update_timeline(self):
        duration = self._info.duration if self._info else 0.0
        self.timeline.set_state(
            duration,
            [
                clip for clip in self._clips.clips_in_order()
                if self._info and clip.source_path == self._info.path
            ],
            self._mark_in,
            self._mark_out,
            self.slider.value() / 1000,
        )

    def _update_mark_labels(self):
        if self._info and self._info.is_image:
            self.mark_label.setText(
                f"사진 전체를 클립으로 추가 "
                f"({self.image_duration_spin.value():.1f}초)"
            )
        else:
            in_text = (
                _fmt(self._mark_in)
                if self._mark_in is not None else "--:--:--"
            )
            out_text = (
                _fmt(self._mark_out)
                if self._mark_out is not None else "--:--:--"
            )
            self.mark_label.setText(f"IN: {in_text}    OUT: {out_text}")
        is_image = bool(self._info and self._info.is_image)
        self.add_clip_button.setEnabled(
            self._info is not None
            and (
                is_image
                or (
                    self._mark_in is not None
                    and self._mark_out is not None
                )
            )
        )
        self.add_clip_button.setText(
            "사진 삽입" if is_image else "구간 추가"
        )
        self.in_button.setEnabled(self._info is not None and not is_image)
        self.out_button.setEnabled(self._info is not None and not is_image)
        self.clear_marks_button.setEnabled(
            not is_image
            and (self._mark_in is not None or self._mark_out is not None)
        )
        self.image_duration_label.setEnabled(is_image)
        self.image_duration_spin.setEnabled(is_image)
        self._update_timeline()

    def _update_selection_controls(self):
        selected = self._selected_clip_uid is not None
        for button in (self.up_button, self.down_button, self.remove_button):
            button.setEnabled(selected)
        self.play_selected_button.setEnabled(selected)
        self.strip_remove_button.setEnabled(selected)
        self.order_spin.setEnabled(selected)
        self.clear_clips_button.setEnabled(bool(self._clips))
        self.preview_all_button.setEnabled(bool(self._clips))
        total = max(1, len(self._clips))
        self.order_spin.setRange(1, total)
        if selected and self._selected_clip_uid in self._clips.order:
            self.order_spin.setValue(
                self._clips.order.index(self._selected_clip_uid) + 1
            )
        clip = (
            self._clips.get(self._selected_clip_uid)
            if selected else None
        )
        volume_percent = clip.volume * 100 if clip is not None else 100.0
        self.clip_volume_spin.blockSignals(True)
        self.clip_volume_spin.setEnabled(clip is not None)
        self.clip_volume_spin.setValue(volume_percent)
        self.clip_volume_spin.blockSignals(False)
        self.clip_volume_slider.blockSignals(True)
        self.clip_volume_slider.setEnabled(clip is not None)
        self.clip_volume_slider.setValue(round(volume_percent))
        self.clip_volume_slider.blockSignals(False)
        self._update_waveform_bar()
