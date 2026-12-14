# encoding: utf-8
"""Media-pool actions for video and still-image sources."""

from functools import partial
from io import BytesIO
from pathlib import Path

from PyQt6.QtCore import QSettings, Qt, QSignalBlocker, QUrl
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QFileDialog, QListWidgetItem

from .frame_extractor import extract_frame
from .video_probe import (
    MEDIA_SUFFIXES,
    VideoInfo,
    is_audio_only,
    probe_media,
)


class MediaSourceActions:
    SETTINGS_ORGANIZATION = "ProjectTalaria"
    SETTINGS_APPLICATION = "VideoEditor"
    LAST_FOLDER_KEY = "media/lastOpenedFolder"

    def _choose_media(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "삽입할 미디어 선택",
            self._last_media_folder(),
            "미디어 (*.mp4 *.avi *.mkv *.mov *.wmv "
            "*.jpg *.jpeg *.png *.bmp *.webp "
            "*.mp3 *.m4a *.aac *.wav *.flac *.ogg *.opus *.wma);;"
            "전체 파일 (*.*)",
        )
        if paths:
            self._remember_media_folder(Path(paths[0]).parent)
        for path in paths:
            self._load_media(Path(path))

    def _add_dropped_media(self, paths: list):
        """탐색기에서 끌어다 놓은 파일들을 미디어 풀에 추가."""
        supported = []
        skipped = 0
        for entry in paths:
            path = Path(entry)
            if path.suffix.lower() in MEDIA_SUFFIXES and path.is_file():
                supported.append(path)
            else:
                skipped += 1
        if not supported:
            self.statusBar().showMessage(
                "지원하는 영상·사진·음악 파일이 아닙니다.", 5000
            )
            return
        self._remember_media_folder(supported[0].parent)
        for path in supported:
            self._load_media(path)
        message = f"드래그로 미디어 {len(supported)}개를 추가했습니다."
        if skipped:
            message += f" (지원하지 않는 파일 {skipped}개 제외)"
        self.statusBar().showMessage(message, 5000)

    def _last_media_folder(self) -> str:
        settings = QSettings(
            self.SETTINGS_ORGANIZATION,
            self.SETTINGS_APPLICATION,
        )
        folder = settings.value(self.LAST_FOLDER_KEY, "", type=str)
        if folder and Path(folder).is_dir():
            return folder
        return str(Path.home())

    def _remember_media_folder(self, folder: Path):
        settings = QSettings(
            self.SETTINGS_ORGANIZATION,
            self.SETTINGS_APPLICATION,
        )
        settings.setValue(self.LAST_FOLDER_KEY, str(folder.resolve()))
        settings.sync()
        if settings.status() != QSettings.Status.NoError:
            self.statusBar().showMessage(
                "마지막으로 연 폴더를 저장하지 못했습니다."
            )

    def _load_media(self, path: Path):
        path = path.resolve()
        if path in self._media_infos:
            self._select_media_path(path)
            return
        self._start_task(
            "미디어 정보 확인",
            lambda: probe_media(path),
            self._media_loaded,
        )

    def _media_loaded(self, info: VideoInfo):
        self._media_infos[info.path] = info
        if is_audio_only(info):
            item = QListWidgetItem(f"♪ {info.path.name}")
            item.setData(Qt.ItemDataRole.UserRole, str(info.path))
            item.setToolTip(
                f"{info.path}\n음악 — 하단 편집 영역이나 음악 트랙으로 "
                "드래그해 추가하세요."
            )
            self.media_pool_list.addItem(item)
            self._update_media_pool_controls()
            self.statusBar().showMessage(
                f"음악 추가됨: {info.path.name} — 하단 트랙으로 "
                "드래그해 배치하세요.",
                7000,
            )
            self._place_pending_track_drop(info)
            return
        item = QListWidgetItem(info.path.name)
        item.setData(Qt.ItemDataRole.UserRole, str(info.path))
        item.setToolTip(str(info.path))
        blocker = QSignalBlocker(self.media_pool_list)
        self.media_pool_list.addItem(item)
        self.media_pool_list.setCurrentItem(item)
        del blocker
        self._update_media_pool_controls()
        self._activate_media(info)
        self._request_media_thumbnail(info.path)
        self._place_pending_track_drop(info)

    def _select_media_from_pool(self, item, previous=None):
        del previous
        if item is None:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        info = self._media_infos.get(path)
        if info is None:
            return
        if is_audio_only(info):
            self.statusBar().showMessage(
                "음악은 하단 편집 영역이나 음악 트랙으로 드래그해 "
                "추가하세요.",
                5000,
            )
            return
        self._activate_media(info)

    def _select_media_path(self, path: Path):
        for index in range(self.media_pool_list.count()):
            item = self.media_pool_list.item(index)
            if Path(item.data(Qt.ItemDataRole.UserRole)) != path:
                continue
            self.media_pool_list.setCurrentItem(item)
            info = self._media_infos.get(path)
            if info is not None and self._info != info:
                self._activate_media(info)
            return

    def _request_media_thumbnail(self, path: Path):
        def task():
            image = extract_frame(path, 0.0, 320, 180)
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()

        self._start_task(
            "미디어 썸네일",
            task,
            partial(self._media_thumbnail_ready, path),
            show_error=False,
        )

    def _media_thumbnail_ready(self, path: Path, image_data: bytes):
        pixmap = QPixmap()
        if not pixmap.loadFromData(image_data):
            return
        for index in range(self.media_pool_list.count()):
            item = self.media_pool_list.item(index)
            if Path(item.data(Qt.ItemDataRole.UserRole)) == path:
                item.setIcon(QIcon(pixmap))
                return

    def _activate_media(self, info: VideoInfo):
        self._info = info
        self._set_source_playback_media(info)
        self._reset_mark_history()
        if info.is_image:
            self._mark_in = None
            self._mark_out = None
        else:
            self._mark_in = 0.0
            self._mark_out = info.duration
        self._info_label.setText(
            f"{info.path.name} | {info.width}×{info.height}  "
            f"{info.fps:.2f}fps  {info.duration:.1f}s"
        )
        self._info_label.setToolTip(str(info.path))
        self.slider.setEnabled(True)
        self.slider.setRange(0, max(1, round(info.duration * 1000)))
        self.slider.setValue(0)
        self._update_mark_labels()
        self.preview.clear_frame()
        self._request_frame(0.0)
        self.statusBar().showMessage(
            f"미디어 선택: {info.path.name}", 5000
        )

    def _update_media_pool_controls(self):
        if hasattr(self, "remove_media_button"):
            self.remove_media_button.setEnabled(
                bool(self.media_pool_list.selectedItems())
            )

    def _clear_active_media(self):
        self._info = None
        self._frame_request_id += 1
        self._reset_mark_history()
        self._mark_in = None
        self._mark_out = None
        self._info_label.clear()
        self._info_label.setToolTip("")
        self.preview.clear_frame()
        if self._source_player is not None:
            self._source_player.stop()
            self._source_player.setSource(QUrl())
        self.source_play_button.setEnabled(False)
        self.source_play_button.setText("▶ 원본 재생")
        if self._preview_mode == "source":
            self.preview_stack.setCurrentWidget(self.preview)
        blocker = QSignalBlocker(self.slider)
        self.slider.setEnabled(False)
        self.slider.setRange(0, 1)
        self.slider.setValue(0)
        del blocker
        self.time_label.setText("00:00:00 / 00:00:00")
        self._update_mark_labels()

    def _remove_selected_media(self):
        selected_items = self.media_pool_list.selectedItems()
        if not selected_items:
            return
        rows = sorted(
            (self.media_pool_list.row(item) for item in selected_items),
            reverse=True,
        )
        removed_paths: list[Path] = []
        blocker = QSignalBlocker(self.media_pool_list)
        for row in rows:
            item = self.media_pool_list.takeItem(row)
            if item is None:
                continue
            path = Path(item.data(Qt.ItemDataRole.UserRole))
            removed_paths.append(path)
            self._media_infos.pop(path, None)
        del blocker

        if not removed_paths:
            return

        if self._info is not None and self._info.path in set(removed_paths):
            next_info = None
            for index in range(self.media_pool_list.count()):
                item = self.media_pool_list.item(index)
                candidate = self._media_infos.get(
                    Path(item.data(Qt.ItemDataRole.UserRole))
                )
                if candidate is not None and not is_audio_only(candidate):
                    next_info = candidate
                    break
            if next_info is not None:
                self._select_media_path(next_info.path)
            else:
                self._clear_active_media()

        self._update_media_pool_controls()
        if len(removed_paths) == 1:
            message = f"미디어 삭제됨: {removed_paths[0].name}"
        else:
            message = f"미디어 {len(removed_paths)}개를 삭제했습니다."
        self.statusBar().showMessage(message, 5000)
