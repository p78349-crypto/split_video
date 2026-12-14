# encoding: utf-8
"""Popup for correcting generated subtitle cues before applying them."""

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .subtitle_cues import SubtitleCue


class SubtitleCorrectionDialog(QDialog):
    def __init__(self, cues: list[SubtitleCue], parent=None):
        super().__init__(parent)
        self.setWindowTitle("자막 교정")
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "인식된 자막을 고친 뒤 적용하세요. "
            "빈 문장은 저장하지 않습니다."
        ))
        self.table = QTableWidget(len(cues), 3)
        self.table.setHorizontalHeaderLabels(["시작(초)", "끝(초)", "내용"])
        for row, cue in enumerate(cues):
            self.table.setItem(row, 0, QTableWidgetItem(f"{cue.start:.3f}"))
            self.table.setItem(row, 1, QTableWidgetItem(f"{cue.end:.3f}"))
            self.table.setItem(row, 2, QTableWidgetItem(cue.text))
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        delete_button = QPushButton("선택 줄 삭제")
        delete_button.clicked.connect(
            lambda _checked=False: self._delete_selected()
        )
        buttons.addWidget(delete_button)
        buttons.addStretch(1)
        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        box.button(QDialogButtonBox.StandardButton.Ok).setText("적용")
        box.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        box.accepted.connect(self._accept_if_valid)
        box.rejected.connect(self.reject)
        buttons.addWidget(box)
        layout.addLayout(buttons)

    def _delete_selected(self):
        rows = sorted({
            item.row() for item in self.table.selectedItems()
        }, reverse=True)
        for row in rows:
            self.table.removeRow(row)

    def cues(self) -> list[SubtitleCue]:
        cues = []
        for row in range(self.table.rowCount()):
            start = float(self.table.item(row, 0).text())
            end = float(self.table.item(row, 1).text())
            text = self.table.item(row, 2).text().strip()
            if text:
                cues.append(SubtitleCue(start, end, text))
        return cues

    def _accept_if_valid(self):
        try:
            cues = self.cues()
        except (AttributeError, TypeError, ValueError):
            QMessageBox.warning(
                self, "자막 형식", "시작과 끝은 숫자(초)여야 합니다."
            )
            return
        if not cues:
            QMessageBox.warning(
                self, "자막 없음", "적용할 자막 문장이 없습니다."
            )
            return
        if any(cue.end <= cue.start for cue in cues):
            QMessageBox.warning(
                self, "자막 시간", "끝 시각은 시작 시각보다 뒤여야 합니다."
            )
            return
        self.accept()
