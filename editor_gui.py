# encoding: utf-8
"""Launch the PyQt6 video editor."""

import logging
from pathlib import Path
from queue import Empty, Queue

from error_log import ErrorLog


def _show_error(title, message):
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showerror(title, message, parent=root)
    finally:
        root.destroy()


def _report_log_failure(path):
    _show_error("오류 로그 저장 실패", f"오류 로그에 쓸 수 없습니다:\n{path}")


def main():
    failures = Queue()
    log_dir = Path(__file__).resolve().parent / "logs"
    log = None
    try:
        log = ErrorLog(log_dir, on_write_failure=failures.put)
    except OSError:
        logging.getLogger(__name__).exception("오류 로그 초기화 실패")
        _report_log_failure(log_dir)
    try:
        try:
            from lib_editor.qt_editor_window import main as run_editor
        except ImportError as exc:
            logging.getLogger(__name__).exception("PyQt6 편집기 로딩 실패")
            _show_error("PyQt6 필요", f"PyQt6 편집기를 불러올 수 없습니다.\n{exc}")
            raise SystemExit(1) from exc
        run_editor(failures)
    except Exception as exc:
        logging.getLogger(__name__).exception("비디오 편집기 실행 실패")
        _show_error("비디오 편집기 실행 실패", str(exc))
        raise
    finally:
        if log is not None:
            log.close()
        try:
            failed_path = failures.get_nowait()
        except Empty:
            pass
        else:
            _report_log_failure(failed_path)


if __name__ == "__main__":
    main()
