# encoding: utf-8
"""Video-editor actions separated from the PyQt6 layout."""

from functools import partial
from io import BytesIO

from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QMessageBox

from .clip_manager import _fmt
from .frame_extractor import extract_frame
from .qt_editor_clip_audio import ClipAudioActions
from .qt_editor_clip_views import ClipViewActions
from .qt_editor_frame_scrub import SequenceFrameScrubActions
from .qt_editor_media_actions import MediaSourceActions
from .qt_editor_normalize import NormalizeActions
from .qt_editor_playback import PlaybackActions
from .qt_editor_sequence_playback import SequencePlaybackActions
from .qt_editor_sequence_actions import SequenceActions
from .qt_editor_subtitle_actions import VideoSubtitleActions
from .qt_editor_track_edit import TrackEditActions
from .qt_editor_workers import FunctionWorker


class EditorActions(
    MediaSourceActions, SequenceActions, PlaybackActions,
    SequencePlaybackActions, ClipAudioActions, TrackEditActions,
    NormalizeActions, ClipViewActions, VideoSubtitleActions,
    SequenceFrameScrubActions,
):
    def _start_task(
        self,
        title,
        task,
        on_completed,
        show_error=True,
        on_failed=None,
    ):
        worker = FunctionWorker(task)
        active = getattr(self, "_active_workers", None)
        if active is None:
            active = set()
            self._active_workers = active
        active.add(worker)

        def handle_completed(result):
            active.discard(worker)
            on_completed(result)

        failed_callback = on_failed or partial(
            self._task_failed, title, show_error
        )

        def handle_failed(message):
            active.discard(worker)
            failed_callback(message)

        worker.signals.completed.connect(handle_completed)
        worker.signals.failed.connect(handle_failed)
        self._thread_pool.start(worker)
        self.statusBar().showMessage(f"{title} 처리 중...")

    def _task_failed(self, title, show_dialog, message):
        self.statusBar().showMessage(f"{title} 실패")
        if show_dialog:
            QMessageBox.critical(self, f"{title} 오류", message)

    def _task_succeeded(self, title, result):
        del result
        self.statusBar().showMessage(f"{title} 완료", 5000)

    def _request_frame(self, seconds: float):
        if not self._info:
            return
        if self._info.path in {
            self._opening_title_path,
            self._closing_title_path,
        }:
            self.preview.set_frame(self._info.path.read_bytes())
            return
        self._frame_request_id += 1
        request_id = self._frame_request_id
        video_path = self._info.path
        width = min(max(1, self._info.width), 1920)
        height = min(max(1, self._info.height), 1080)

        def task():
            image = extract_frame(video_path, seconds, width, height)
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()

        self._start_task(
            "프레임 미리보기",
            task,
            partial(self._frame_ready, request_id),
            show_error=False,
        )

    def _frame_ready(self, request_id: int, image_data: bytes):
        if request_id != self._frame_request_id:
            return
        try:
            self.preview.set_frame(image_data)
        except ValueError as exc:
            self.statusBar().showMessage(str(exc))

    def _request_thumbnail(self, uid: int):
        clip = self._clips.get(uid)
        if clip is None:
            return
        video_path = clip.source_path
        if video_path is None:
            if self._info is None:
                return
            video_path = self._info.path
        seconds = (
            0.0
            if clip.is_image
            else (clip.start + clip.end) / 2
        )

        def task():
            image = extract_frame(video_path, seconds, 240, 136)
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()

        self._start_task(
            "클립 썸네일",
            task,
            partial(self._thumbnail_ready, uid),
            show_error=False,
        )

    def _thumbnail_ready(self, uid: int, image_data: bytes):
        if self._clips.get(uid) is None:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(image_data):
            self._thumbs[uid] = pixmap
            self._refresh_clip_views()

    def _select_clip(self, uid: int, seek: bool = True):
        clip = self._clips.get(uid)
        if clip is None:
            return
        self._selected_clip_uid = uid
        clip_blocker = QSignalBlocker(self.clip_list)
        strip_blocker = QSignalBlocker(self.strip)
        for index in range(self.clip_list.count()):
            item = self.clip_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == uid:
                self.clip_list.setCurrentItem(item)
                break
        for index in range(self.strip.count()):
            item = self.strip.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == uid:
                self.strip.setCurrentItem(item)
                break
        del clip_blocker, strip_blocker
        self._update_selection_controls()
        if seek:
            if self._preview_mode == "sequence":
                self._exit_sequence_to_source()
            if clip.source_path in self._media_infos:
                self._select_media_path(clip.source_path)
            target_ms = round(clip.start * 1000)
            if self.slider.value() == target_ms:
                self._request_frame(clip.start)
            else:
                self.slider.setValue(target_ms)

    def _on_clip_list_selected(self, item, previous=None):
        del previous
        if item is None:
            self._selected_clip_uid = None
            self._update_selection_controls()
            return
        self._select_clip(item.data(Qt.ItemDataRole.UserRole))

    def _on_strip_clicked(self, item):
        self._select_clip(item.data(Qt.ItemDataRole.UserRole))

    def _move_clip(self, direction: int):
        uid = self._selected_clip_uid
        if uid is None:
            return
        if direction < 0:
            self._clips.move_up(uid)
        else:
            self._clips.move_down(uid)
        self._refresh_clip_views()
        self._select_clip(uid, seek=False)

    def _move_clip_to_order(self):
        uid = self._selected_clip_uid
        if uid is None:
            return
        order = list(self._clips.order)
        if uid not in order:
            return
        order.remove(uid)
        order.insert(self.order_spin.value() - 1, uid)
        self._clips.set_order(order)
        self._refresh_clip_views()
        self._select_clip(uid, seek=False)

    def _confirm_remove_selected_clip(self):
        if self._selected_clip_uid is None:
            return
        answer = QMessageBox.question(
            self, "선택 영상 삭제", "선택한 영상 클립을 삭제할까요?"
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._remove_selected_clip()

    def _remove_selected_clip(self):
        uid = self._selected_clip_uid
        if uid is None:
            return
        self._clips.remove(uid)
        self._thumbs.pop(uid, None)
        self._drop_waveform(uid)
        self._selected_clip_uid = None
        self._refresh_clip_views()

    def _clear_clips(self):
        if not self._clips:
            return
        answer = QMessageBox.question(
            self, "전체 삭제", "클립 목록을 모두 삭제할까요?"
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._clips.clear()
        self._thumbs.clear()
        self._waveforms.clear()
        self._waveform_ranges.clear()
        self._selected_clip_uid = None
        self._refresh_clip_views()

    def _set_mark_in(self):
        if self._info and not self._info.is_image:
            mark_in = self.slider.value() / 1000
            if mark_in == self._mark_in:
                return
            self._record_mark_state()
            self._mark_in = mark_in
            self._update_mark_labels()

    def _set_mark_out(self):
        if self._info and not self._info.is_image:
            mark_out = self.slider.value() / 1000
            if mark_out == self._mark_out:
                return
            self._record_mark_state()
            self._mark_out = mark_out
            self._update_mark_labels()

    def _clear_marks(self):
        if self._mark_in is None and self._mark_out is None:
            return
        self._record_mark_state()
        self._mark_in = None
        self._mark_out = None
        self._update_mark_labels()
        self.statusBar().showMessage("구간 선택을 취소했습니다.", 5000)

    def _add_clip_from_keyboard(self):
        if self.add_clip_button.isEnabled():
            self._add_clip()

    def _add_clip(self):
        if not self._info:
            QMessageBox.warning(
                self, "미디어 없음", "먼저 삽입할 미디어를 불러오세요."
            )
            return
        is_image = self._info.is_image
        if is_image:
            start, end = 0.0, self.image_duration_spin.value()
        else:
            if self._mark_in is None or self._mark_out is None:
                QMessageBox.warning(
                    self, "구간 미선택", "IN과 OUT을 지정한 뒤 구간을 추가하세요."
                )
                return
            start, end = self._mark_in, self._mark_out
        try:
            clip, split_clip = self._clips.insert_at(
                start, end, self._sequence_cursor, self._info.path,
                is_image=is_image, has_audio=self._info.has_audio,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "구간 오류", str(exc))
            return
        self._selected_clip_uid = clip.uid
        self._sequence_cursor += clip.duration
        self.sequence_cursor_label.setText(_fmt(self._sequence_cursor))
        if split_clip is not None:
            self._thumbs.clear()
        self._thumbs.pop(clip.uid, None)
        self._refresh_clip_views()
        for item in self._clips.clips_in_order():
            if split_clip is None and item.uid != clip.uid:
                continue
            self._request_thumbnail(item.uid)

