# encoding: utf-8
"""Small worker wrapper for non-blocking video and ffmpeg tasks."""

import subprocess
import logging
from collections.abc import Callable

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal, pyqtSlot


class WorkerSignals(QObject):
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)


class FunctionWorker(QRunnable):
    def __init__(self, task: Callable[[], object]):
        super().__init__()
        self._task = task
        self.signals = WorkerSignals()

    @pyqtSlot()
    def run(self):
        try:
            result = self._task()
        except Exception as exc:
            logging.getLogger(__name__).exception("편집 작업 실패")
            self.signals.failed.emit(str(exc))
            return
        self.signals.completed.emit(result)
