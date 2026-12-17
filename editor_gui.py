# encoding: utf-8
"""Launch the PyQt6 video editor."""

import logging
import sys
from pathlib import Path
from queue import Empty, Queue

from error_log import ErrorLog

_DATA_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)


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


def _run_worker(name: str, args: list[str]) -> int:
    sys.argv = [name, *args]
    if name == "whisper_server":
        from lib_editor.whisper_server import main as worker_main
    elif name == "whisper_worker":
        from lib_editor.whisper_worker import main as worker_main
    elif name == "video_subtitle_worker":
        from lib_editor.video_subtitle_worker import main as worker_main
    else:
        raise ValueError(f"Unknown worker: {name}")
    return worker_main()


def _selftest() -> int:
    import faster_whisper  # noqa: F401
    import numpy  # noqa: F401
    from PyQt6.QtWidgets import QApplication

    from lib_editor.qt_editor_window import EditorWindow

    app = QApplication.instance() or QApplication([])
    win = EditorWindow()
    try:
        if getattr(sys, "frozen", False):
            expected = Path(sys.executable).resolve().parent / "settings.json"
            if win._settings_path != expected:
                raise RuntimeError(f"Settings path mismatch: {win._settings_path}")
    finally:
        win.close()
        app.quit()
    print("SELFTEST OK")
    return 0


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        raise SystemExit(_run_worker(sys.argv[2], sys.argv[3:]))

    failures = Queue()
    log_dir = _DATA_DIR / "logs"
    log = None
    try:
        log = ErrorLog(log_dir, on_write_failure=failures.put)
    except OSError:
        logging.getLogger(__name__).exception("오류 로그 초기화 실패")
        _report_log_failure(log_dir)
    if "--selftest" in sys.argv:
        try:
            raise SystemExit(_selftest())
        except Exception:
            logging.getLogger(__name__).exception("자가진단 실패")
            raise SystemExit(1)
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
