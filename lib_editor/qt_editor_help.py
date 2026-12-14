"""In-app usage guide dialog."""

import logging
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)


class HelpActions:
    def _show_help(self):
        app_dir = Path(__file__).resolve().parents[1]
        help_path = next(
            (
                path for name in ("사용법.txt", "비디오 분할 전용.txt")
                if (path := app_dir / name).is_file()
            ),
            None,
        )
        if help_path is None:
            logging.getLogger(__name__).warning("사용법 파일을 찾을 수 없습니다")
            QMessageBox.warning(
                self, "도움말 오류", "사용법 파일을 찾을 수 없습니다."
            )
            return
        try:
            help_text = help_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            logging.getLogger(__name__).exception("도움말 읽기 실패")
            QMessageBox.warning(self, "도움말 오류", str(exc))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("비디오 편집기 사용법")
        dialog.resize(760, 620)
        layout = QVBoxLayout(dialog)
        viewer = QPlainTextEdit()
        viewer.setReadOnly(True)
        viewer.setPlainText(help_text)
        layout.addWidget(viewer)
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        close_button = QPushButton("닫기")
        close_button.clicked.connect(dialog.accept)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)
        dialog.exec()
