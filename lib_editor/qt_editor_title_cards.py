# encoding: utf-8
"""Editable opening and closing cards for the output sequence."""

import logging
import tempfile
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtGui import QIcon, QColor, QFont, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QWidget,
)

from .video_probe import VideoInfo


CARD_SIZE = (1920, 1080)


def _contrast_text_color(bg: QColor) -> QColor:
    luminance = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
    return QColor("#111111") if luminance >= 140 else QColor("#ffffff")


def render_title_card(
    path: Path,
    text: str,
    background_color: str = "#000000",
) -> QImage:
    bg = QColor(background_color)
    if not bg.isValid():
        bg = QColor("#000000")
    image = QImage(
        *CARD_SIZE,
        QImage.Format.Format_RGB32,
    )
    image.fill(bg)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setPen(_contrast_text_color(bg))
    font = QFont("Malgun Gothic", 68)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(
        image.rect().adjusted(140, 180, -140, -180),
        int(
            Qt.AlignmentFlag.AlignCenter
            | Qt.TextFlag.TextWordWrap
        ),
        text,
    )
    painter.end()
    temporary_path = path.with_name(f"{path.stem}.tmp.png")
    if not image.save(str(temporary_path), "PNG"):
        raise OSError(f"제목 이미지를 저장하지 못했습니다: {path}")
    temporary_path.replace(path)
    return image


def render_overlay_title_card(
    path: Path,
    text: str,
    width: int,
    height: int,
    position: str = "상단",
) -> Path:
    image = QImage(
        max(2, width),
        max(2, height),
        QImage.Format.Format_ARGB32,
    )
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font_px = max(24, round(min(width, height) * 0.058))
    font = QFont("Malgun Gothic")
    font.setPixelSize(font_px)
    font.setBold(True)
    painter.setFont(font)

    margin_x = max(24, round(width * 0.07))
    box_h = max(font_px * 2, round(height * 0.24))
    if position == "중앙":
        top = (height - box_h) // 2
    elif position == "하단":
        top = max(0, height - box_h - round(height * 0.08))
    else:
        top = round(height * 0.06)

    rect = image.rect().adjusted(
        margin_x, top, -margin_x, -(height - top - box_h)
    )
    flags = int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap)
    shadow_offset = max(2, round(font_px * 0.06))
    painter.setPen(QColor(0, 0, 0, 210))
    for dx, dy in (
        (-shadow_offset, 0),
        (shadow_offset, 0),
        (0, -shadow_offset),
        (0, shadow_offset),
        (shadow_offset, shadow_offset),
    ):
        painter.drawText(rect.translated(dx, dy), flags, text)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(rect, flags, text)
    painter.end()

    temporary_path = path.with_name(f"{path.stem}.tmp.png")
    if not image.save(str(temporary_path), "PNG"):
        raise OSError(f"영상 위 제목 이미지를 저장하지 못했습니다: {path}")
    temporary_path.replace(path)
    return path


class TitleCardActions:
    opening_title_input: QLineEdit
    opening_title_duration: QDoubleSpinBox
    closing_title_input: QLineEdit
    closing_title_duration: QDoubleSpinBox
    _opening_title_path: Path
    _closing_title_path: Path

    def _init_title_cards(self) -> None:
        self._title_card_temp_dir = tempfile.TemporaryDirectory(
            prefix="editor_title_cards_"
        )
        self._title_card_revision = 0
        self._title_card_bg_color = "#000000"
        folder = Path(self._title_card_temp_dir.name)
        self._opening_title_path = folder / "시작_제목.png"
        self._closing_title_path = folder / "마지막_인사.png"

    def _build_title_card_controls(self) -> QWidget:
        group = QGroupBox("시작 / 마지막 텍스트 카드")
        self.title_card_group = group
        form = QFormLayout(group)
        self.opening_title_input = QLineEdit("시작 제목")
        self.opening_title_input.setAccessibleName("시작 제목 텍스트")
        form.addRow("시작 제목", self.opening_title_input)
        self.opening_title_duration, opening_row = (
            self._title_card_duration_row(
                "시작에 적용",
                self._apply_opening_title,
            )
        )
        form.addRow("표시 시간", opening_row)

        overlay_row = QWidget()
        overlay_layout = QHBoxLayout(overlay_row)
        overlay_layout.setContentsMargins(0, 0, 0, 0)
        self.overlay_title_checkbox = QCheckBox("영상 위에 제목 겹쳐 표시")
        self.overlay_title_checkbox.toggled.connect(
            lambda _checked=False: self._bump_title_overlay()
        )
        self.overlay_title_position = QComboBox()
        self.overlay_title_position.addItems(["상단", "중앙", "하단"])
        self.overlay_title_position.currentIndexChanged.connect(
            lambda _idx=0: self._bump_title_overlay()
        )
        self.opening_title_input.textChanged.connect(
            lambda _text="": self._bump_title_overlay()
        )
        self.opening_title_duration.valueChanged.connect(
            lambda _val=0.0: self._bump_title_overlay()
        )
        overlay_layout.addWidget(self.overlay_title_checkbox, 1)
        overlay_layout.addWidget(self.overlay_title_position)
        form.addRow("영상 위 표시", overlay_row)

        self.closing_title_input = QLineEdit("감사합니다")
        self.closing_title_input.setAccessibleName("마지막 인사 텍스트")
        form.addRow("마지막 문구", self.closing_title_input)
        self.closing_title_duration, closing_row = (
            self._title_card_duration_row(
                "마지막에 적용",
                self._apply_closing_title,
            )
        )
        form.addRow("표시 시간", closing_row)

        color_row = QWidget()
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        self.title_card_color_combo = QComboBox()
        for label, hex_color in (
            ("검정", "#000000"),
            ("흰색", "#ffffff"),
            ("남색", "#1a252f"),
            ("짙은 회색", "#2c3e50"),
            ("파랑", "#1f4e79"),
            ("빨강", "#7b1e1e"),
            ("초록", "#1e5631"),
        ):
            self.title_card_color_combo.addItem(label, hex_color)
        self.title_card_color_combo.currentIndexChanged.connect(
            lambda _idx=0: self._on_title_card_preset_changed()
        )
        self.title_card_color_button = QPushButton("직접 선택")
        self.title_card_color_button.clicked.connect(
            lambda _checked=False: self._pick_title_card_color()
        )
        color_layout.addWidget(self.title_card_color_combo, 1)
        color_layout.addWidget(self.title_card_color_button)
        form.addRow("카드 배경색", color_row)
        self._refresh_title_card_color_button()
        return group

    def _title_card_duration_row(
        self,
        button_text: str,
        callback: Callable[[], None],
    ) -> tuple[QDoubleSpinBox, QWidget]:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        duration = QDoubleSpinBox()
        duration.setRange(0.5, 120.0)
        duration.setDecimals(1)
        duration.setSingleStep(0.5)
        duration.setValue(3.0)
        duration.setSuffix(" 초")
        layout.addWidget(duration)
        button = QPushButton(button_text)
        button.clicked.connect(lambda _checked=False, fn=callback: fn())
        layout.addWidget(button)
        return duration, row

    def _bump_title_overlay(self) -> None:
        self._title_card_revision += 1

    def _has_overlay_title(self) -> bool:
        return (
            hasattr(self, "overlay_title_checkbox")
            and self.overlay_title_checkbox.isChecked()
            and bool(self.opening_title_input.text().strip())
        )

    def _prepare_title_overlay(self) -> tuple[str, float, str] | None:
        if not self._has_overlay_title():
            return None
        return (
            self.opening_title_input.text().strip(),
            float(self.opening_title_duration.value()),
            self.overlay_title_position.currentText(),
        )

    def _apply_opening_title(self) -> None:
        self._apply_title_card(
            self._opening_title_path,
            self.opening_title_input.text(),
            self.opening_title_duration.value(),
            at_start=True,
        )

    def _apply_closing_title(self) -> None:
        self._apply_title_card(
            self._closing_title_path,
            self.closing_title_input.text(),
            self.closing_title_duration.value(),
            at_start=False,
        )

    def _refresh_title_card_color_button(self) -> None:
        bg = QColor(self._title_card_bg_color)
        if not bg.isValid():
            bg = QColor("#000000")
        fg = _contrast_text_color(bg)
        self.title_card_color_button.setStyleSheet(
            f"background: {bg.name()}; color: {fg.name()}; "
            "border: 1px solid #7f8c8d;"
        )

    def _on_title_card_preset_changed(self) -> None:
        hex_color = self.title_card_color_combo.currentData()
        if isinstance(hex_color, str) and hex_color:
            self._title_card_bg_color = hex_color
            self._refresh_title_card_color_button()

    def _pick_title_card_color(self) -> None:
        chosen = QColorDialog.getColor(
            QColor(self._title_card_bg_color),
            self,
            "제목 카드 배경색 선택",
        )
        if not chosen.isValid():
            return
        self._title_card_bg_color = chosen.name()
        self._refresh_title_card_color_button()

    def _apply_title_card(
        self,
        path: Path,
        text: str,
        duration: float,
        at_start: bool,
    ) -> None:
        if not text.strip():
            QMessageBox.warning(self, "문구 입력", "텍스트를 입력하세요.")
            return
        try:
            image = render_title_card(
                path, text.strip(), self._title_card_bg_color
            )
        except OSError as exc:
            logging.getLogger(__name__).exception("제목 카드 생성 실패")
            QMessageBox.critical(self, "제목 카드 오류", str(exc))
            return

        self._title_card_revision += 1
        info = VideoInfo(
            path=path,
            duration=duration,
            width=CARD_SIZE[0],
            height=CARD_SIZE[1],
            fps=30.0,
            is_image=True,
        )
        self._register_title_card_media(info, image)
        clip = next(
            (
                item for item in self._clips.clips_in_order()
                if item.source_path == path
            ),
            None,
        )
        if clip is None:
            clip = self._clips.add(
                0.0,
                duration,
                source_path=path,
                is_image=True,
            )
        else:
            clip.start = 0.0
            clip.end = duration
            clip.is_image = True
            clip.has_audio = False

        self._thumbs[clip.uid] = QPixmap.fromImage(image).scaled(
            240,
            136,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._selected_clip_uid = clip.uid
        self._refresh_clip_views()
        if at_start:
            self._set_sequence_cursor(duration)
        else:
            total = sum(
                item.duration for item in self._clips.clips_in_order()
            )
            self._set_sequence_cursor(total)
        self.statusBar().showMessage(
            "시작 제목 카드를 적용했습니다."
            if at_start else "마지막 인사 카드를 적용했습니다.",
            5000,
        )

    def _register_title_card_media(
        self,
        info: VideoInfo,
        image: QImage,
    ) -> None:
        self._media_infos[info.path] = info
        item = None
        for index in range(self.media_pool_list.count()):
            candidate = self.media_pool_list.item(index)
            if Path(candidate.data(Qt.ItemDataRole.UserRole)) == info.path:
                item = candidate
                break
        if item is None:
            item = QListWidgetItem(info.path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(info.path))
            item.setToolTip(str(info.path))
            self.media_pool_list.addItem(item)
        pixmap = QPixmap.fromImage(image).scaled(
            136,
            76,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        item.setIcon(QIcon(pixmap))
        blocker = QSignalBlocker(self.media_pool_list)
        self.media_pool_list.setCurrentItem(item)
        del blocker
        self._activate_media(info)

    def _pin_title_cards(self) -> None:
        opening_uid = self._title_card_uid(self._opening_title_path)
        closing_uid = self._title_card_uid(self._closing_title_path)
        for uid in (opening_uid, closing_uid):
            if uid in self._clips.order:
                self._clips.order.remove(uid)
        if opening_uid is not None:
            self._clips.order.insert(0, opening_uid)
        if closing_uid is not None:
            self._clips.order.append(closing_uid)

    def _title_card_uid(self, path: Path) -> int | None:
        return next(
            (
                clip.uid for clip in self._clips.clips_in_order()
                if clip.source_path == path
            ),
            None,
        )
