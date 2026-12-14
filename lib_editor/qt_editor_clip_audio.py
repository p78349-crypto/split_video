# encoding: utf-8
"""Clip audio waveform requests and per-clip volume handling."""

from functools import partial
from pathlib import Path

from PyQt6.QtCore import Qt

from .audio_peaks import extract_clip_peaks


class ClipAudioActions:
    def _update_waveform_bar(self):
        self.waveform_bar.set_state(
            self._clips.clips_in_order(),
            self._waveforms,
            self._selected_clip_uid,
        )

    def _refresh_waveforms(self):
        for clip in self._clips.clips_in_order():
            if clip.is_image or not clip.has_audio:
                continue
            if clip.uid in self._waveform_pending:
                continue
            if (
                self._waveform_ranges.get(clip.uid)
                == (clip.start, clip.end)
            ):
                continue
            self._request_waveform(clip.uid)

    def _request_waveform(self, uid: int):
        clip = self._clips.get(uid)
        if clip is None:
            return
        source = clip.source_path
        if source is None:
            if self._info is None:
                return
            source = self._info.path
        self._waveform_pending.add(uid)
        task = partial(
            extract_clip_peaks, source, clip.start, clip.duration
        )
        self._start_task(
            "클립 소리 분석",
            task,
            partial(self._waveform_ready, uid, clip.start, clip.end),
            show_error=False,
            on_failed=partial(self._waveform_failed, uid),
        )

    def _waveform_failed(self, uid: int, message: str):
        del message
        self._waveform_pending.discard(uid)

    def _waveform_ready(
        self, uid: int, start: float, end: float, peaks: list
    ):
        self._waveform_pending.discard(uid)
        clip = self._clips.get(uid)
        if clip is None:
            self._waveforms.pop(uid, None)
            self._waveform_ranges.pop(uid, None)
            return
        if (clip.start, clip.end) != (start, end):
            self._request_waveform(uid)
            return
        self._waveforms[uid] = peaks
        self._waveform_ranges[uid] = (start, end)
        self._update_waveform_bar()

    def _drop_waveform(self, uid: int):
        self._waveforms.pop(uid, None)
        self._waveform_ranges.pop(uid, None)

    def _request_music_peaks(self, path_text: str, duration: float):
        task = partial(
            extract_clip_peaks, Path(path_text), 0.0, duration
        )
        self._start_task(
            "음악 파형 분석",
            task,
            partial(self._music_peaks_ready, path_text),
            show_error=False,
            on_failed=partial(self._music_peaks_failed, path_text),
        )

    def _music_peaks_ready(self, path_text: str, peaks: list):
        self.audio_controls.set_music_peaks(path_text, peaks)

    def _music_peaks_failed(self, path_text: str, message: str):
        del message
        self.audio_controls.music_peaks_failed(path_text)

    def _on_clip_volume_slider_moved(self, value: int):
        self.clip_volume_spin.setValue(float(value))

    def _on_clip_volume_changed(self, value: float):
        uid = self._selected_clip_uid
        clip = self._clips.get(uid) if uid is not None else None
        if clip is None:
            return
        clip.volume = round(value) / 100
        self.clip_volume_slider.blockSignals(True)
        self.clip_volume_slider.setValue(round(value))
        self.clip_volume_slider.blockSignals(False)
        self._update_waveform_bar()
        for index in range(self.clip_list.count()):
            item = self.clip_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == uid:
                item.setText(f"#{index + 1}  [{uid}]  {clip.label()}")
                break
