# encoding: utf-8
"""Optional Qt multimedia imports with a GUI-safe fallback."""

from PyQt6.QtWidgets import QWidget

try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QVideoWidget
except ImportError as exc:
    QAudioOutput = None
    QMediaPlayer = None
    QVideoWidget = QWidget
    MULTIMEDIA_AVAILABLE = False
    MULTIMEDIA_ERROR = str(exc)
else:
    MULTIMEDIA_AVAILABLE = True
    MULTIMEDIA_ERROR = ""
