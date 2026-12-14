# encoding: utf-8
"""5 standard themes and 8px rounded QSS for the PyQt6 video editor."""

from __future__ import annotations

THEMES: dict[str, dict[str, str]] = {
    "다크": {
        "bg": "#181A1F",
        "panel": "#21252B",
        "btn": "#2B3038",
        "hover": "#353B45",
        "accent": "#4F9CF9",
        "accent_fg": "#FFFFFF",
        "fg": "#E2E6ED",
        "muted": "#8B949E",
        "border": "#2D323B",
        "input": "#1E2228",
        "header": "#14161A",
    },
    "노드 오로라": {
        "bg": "#1E242E",
        "panel": "#29313E",
        "btn": "#323C4C",
        "hover": "#3E4A5E",
        "accent": "#38BDF8",
        "accent_fg": "#FFFFFF",
        "fg": "#ECEFF4",
        "muted": "#94A3B8",
        "border": "#434C5E",
        "input": "#232A36",
        "header": "#181D26",
    },
    "웜 차콜": {
        "bg": "#191817",
        "panel": "#242220",
        "btn": "#302D2A",
        "hover": "#3D3935",
        "accent": "#10B981",
        "accent_fg": "#FFFFFF",
        "fg": "#F5F3EF",
        "muted": "#A8A29E",
        "border": "#44403C",
        "input": "#1F1D1B",
        "header": "#141312",
    },
    "세피아": {
        "bg": "#F6F0E4",
        "panel": "#EFE7D6",
        "btn": "#EAE0CC",
        "hover": "#E8D3A2",
        "accent": "#8C5A2B",
        "accent_fg": "#FFFFFF",
        "fg": "#2D241C",
        "muted": "#8B7E6D",
        "border": "#D8CCB8",
        "input": "#FBF7EE",
        "header": "#8C5A2B",
    },
    "라이트": {
        "bg": "#FFFFFF",
        "panel": "#F6F8FA",
        "btn": "#F0F3F6",
        "hover": "#DDEEFF",
        "accent": "#2563EB",
        "accent_fg": "#FFFFFF",
        "fg": "#1F2328",
        "muted": "#656D76",
        "border": "#D8DEE4",
        "input": "#FFFFFF",
        "header": "#1E293B",
    },
}


def build_qss(theme_name: str) -> str:
    t = THEMES.get(theme_name, THEMES["다크"])
    return f"""
QMainWindow, QWidget {{
    background: {t['bg']};
    color: {t['fg']};
}}
QFrame#clipPanel, QFrame#mediaPoolPanel {{
    background: {t['panel']};
    border: 1px solid {t['border']};
    border-radius: 8px;
}}
QLabel {{
    background: transparent;
    color: {t['fg']};
}}
QLabel#editorHeader, QLabel#whisperStatus {{
    background: {t['header']};
    color: #FFFFFF;
    padding: 8px 10px;
    border-radius: 8px;
    font-weight: bold;
}}
QPushButton {{
    padding: 5px 8px;
    border: 1px solid {t['border']};
    border-radius: 8px;
    background: {t['btn']};
    color: {t['fg']};
}}
QPushButton:hover {{
    background: {t['hover']};
    border-color: {t['accent']};
}}
QPushButton:disabled {{
    background: {t['panel']};
    color: {t['muted']};
    border-color: {t['border']};
}}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background: {t['input']};
    color: {t['fg']};
    border: 1px solid {t['border']};
    border-radius: 8px;
    padding: 4px 8px;
}}
QListWidget {{
    background: {t['input']};
    color: {t['fg']};
    border: 1px solid {t['border']};
    border-radius: 6px;
}}
QListWidget::item:selected {{
    background: {t['accent']};
    color: {t['accent_fg']};
}}
QStatusBar {{
    background: {t['panel']};
    color: {t['muted']};
}}
"""
