"""Reusable Python error logging, with optional Tkinter integration."""
from datetime import datetime
import logging
from pathlib import Path
import sys
import threading
import traceback
import uuid


class _ErrorFileHandler(logging.FileHandler):
    def __init__(self, path, on_failure, tk_managed):
        self.failed = threading.Event()
        self.on_failure = on_failure
        self.tk_managed = tk_managed
        super().__init__(path, encoding="utf-8")

    def handleError(self, record):
        first = not self.failed.is_set()
        self.failed.set()
        if sys.stderr is not None:
            traceback.print_exception(*sys.exc_info(), file=sys.stderr)
        if first and self.on_failure is not None:
            self.on_failure(Path(self.baseFilename))
        elif not self.tk_managed and self.on_failure is None and sys.stderr is None:
            raise RuntimeError(
                f"오류 로그에 쓸 수 없습니다: {self.baseFilename}"
            )


class ErrorLog:
    def __init__(self, directory, root=None, on_write_failure=None):
        if root is not None and on_write_failure is not None:
            raise ValueError("Tk 모드에서는 on_write_failure를 지정하지 마세요.")
        self.root = root
        if root is not None:
            from tkinter import messagebox
            self.messagebox = messagebox
            self.original_showerror = messagebox.showerror
            self.original_callback = root.report_callback_exception
            self.showerror_hook = self._showerror
            self.callback_hook = self._callback_exception
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        name = f"errors_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex}.log"
        self.path = directory / name
        self.handler = _ErrorFileHandler(self.path, on_write_failure, root is not None)
        self.handler.setLevel(logging.WARNING)
        self.handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s"
        ))
        self.logger = logging.getLogger()
        self.old_level = self.logger.level
        if self.logger.level > logging.WARNING:
            self.logger.setLevel(logging.WARNING)
        self.logger.addHandler(self.handler)
        self.original_thread_hook = threading.excepthook
        self.original_sys_hook = sys.excepthook
        self.thread_hook = self._thread_exception
        self.sys_hook = self._uncaught_exception
        threading.excepthook = self.thread_hook
        sys.excepthook = self.sys_hook

        self.check_id = None
        if root is not None:
            try:
                self.messagebox.showerror = self.showerror_hook
                root.report_callback_exception = self.callback_hook
                self.check_id = root.after(1000, self._check_write_failure)
            except Exception:
                self.close()
                raise

    def _showerror(self, title=None, message=None, **options):
        logging.getLogger(__name__).error(
            "오류 알림 [%s]: %s", title, message,
            exc_info=sys.exc_info()[0] is not None,
        )
        return self.original_showerror(title, message, **options)

    def _callback_exception(self, exc_type, value, tb):
        logging.getLogger(__name__).error(
            "GUI 콜백 예외", exc_info=(exc_type, value, tb),
        )
        self.original_callback(exc_type, value, tb)

    def _thread_exception(self, args):
        logging.getLogger(__name__).error(
            "처리되지 않은 스레드 예외",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
        self.original_thread_hook(args)

    def _uncaught_exception(self, exc_type, value, tb):
        logging.getLogger(__name__).error(
            "처리되지 않은 예외", exc_info=(exc_type, value, tb),
        )
        self.original_sys_hook(exc_type, value, tb)

    def _check_write_failure(self):
        self.check_id = None
        if self.handler.failed.is_set():
            self.original_showerror(
                "오류 로그 저장 실패",
                f"오류 로그에 쓸 수 없습니다:\n{self.path}\n"
                "디스크 공간과 쓰기 권한을 확인하세요.",
                parent=self.root,
            )
        else:
            self.check_id = self.root.after(1000, self._check_write_failure)

    def close(self):
        if self.root is not None:
            from tkinter import TclError
            if self.check_id is not None:
                try:
                    self.root.after_cancel(self.check_id)
                except TclError:
                    logging.getLogger(__name__).warning(
                        "오류 로그 확인 예약 취소 실패", exc_info=True,
                    )
                self.check_id = None
            if self.messagebox.showerror is self.showerror_hook:
                self.messagebox.showerror = self.original_showerror
            if self.root.report_callback_exception is self.callback_hook:
                self.root.report_callback_exception = self.original_callback
        if threading.excepthook is self.thread_hook:
            threading.excepthook = self.original_thread_hook
        if sys.excepthook is self.sys_hook:
            sys.excepthook = self.original_sys_hook
        self.logger.removeHandler(self.handler)
        self.logger.setLevel(self.old_level)
        self.handler.close()
