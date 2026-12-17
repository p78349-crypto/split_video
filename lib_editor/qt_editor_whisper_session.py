# encoding: utf-8
"""Lifecycle and IPC for the editor's resident Whisper model."""

import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading

from PyQt6.QtCore import QObject, pyqtSignal


class WhisperSession(QObject):
    state_changed = pyqtSignal(str, str)

    def __init__(self, app_root: Path, parent=None):
        super().__init__(parent)
        self.app_root = app_root
        self.process = None
        self.device = None
        self._stderr = None
        self._responses = None
        self._lock = threading.Lock()

    def _read_responses(self, process, responses):
        try:
            for line in process.stdout:
                responses.put(line)
        finally:
            responses.put(None)

    def _response(self, timeout=86400):
        try:
            line = self._responses.get(timeout=timeout)
        except queue.Empty as exc:
            raise RuntimeError("Whisper 작업 응답 시간이 초과되었습니다.") from exc
        if line is None:
            self._stderr.flush()
            self._stderr.seek(0)
            detail = self._stderr.read().strip()
            raise RuntimeError(f"Whisper 프로세스가 종료되었습니다. {detail}")
        try:
            return json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Whisper 응답을 읽을 수 없습니다: {line.strip()}") from exc

    def _launch(self, python: Path, model: Path, device: str):
        self.state_changed.emit("loading", device)
        self._stderr = tempfile.TemporaryFile(mode="w+t", encoding="utf-8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if getattr(sys, "frozen", False) and python.resolve() == Path(sys.executable).resolve():
            command = [str(python), "--worker", "whisper_server", "--model", str(model), "--device", device]
        else:
            launcher = (
                "import sys; "
                f"sys.path.insert(0, {str(self.app_root)!r}); "
                "from lib_editor.whisper_server import main; "
                "raise SystemExit(main())"
            )
            command = [str(python), "-u", "-c", launcher, "--model", str(model), "--device", device]
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=flags,
            )
        except OSError:
            self._stderr.close()
            self._stderr = None
            raise
        self._responses = queue.Queue()
        threading.Thread(
            target=self._read_responses, args=(self.process, self._responses), daemon=True,
        ).start()
        try:
            reply = self._response(timeout=180)
        except RuntimeError as exc:
            raise WhisperSessionError(str(exc), "gpu" if device == "cuda" else "other") from exc
        if reply.get("event") != "ready":
            raise WhisperSessionError(reply.get("message", "모델 실행 실패"), reply.get("kind"))
        self.device = reply["device"]
        self.state_changed.emit(self.device, "")

    def _stop_process(self):
        process, self.process = self.process, None
        self.device = None
        if process is not None:
            if process.poll() is None:
                try:
                    process.stdin.write('{"action":"stop"}\n')
                    process.stdin.flush()
                    process.wait(timeout=5)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            process.stdin.close()
            process.stdout.close()
        if self._stderr is not None:
            self._stderr.close()
            self._stderr = None

    def start(self, python: Path, model: Path):
        with self._lock:
            self._stop_process()
            device = "cpu" if os.environ.get("VIDEO_EDITOR_WHISPER_DEVICE", "").strip() == "cpu" else "cuda"
            try:
                self._launch(python, model, device)
            except WhisperSessionError as exc:
                self._stop_process()
                self.state_changed.emit("error", str(exc))
                raise
            except Exception:
                self._stop_process()
                self.state_changed.emit("error", "모델 실행에 실패했습니다.")
                raise
            self._python, self._model = python, model

    def run(self, request: dict):
        with self._lock:
            if self.process is None or self.process.poll() is not None:
                raise RuntimeError("Whisper 모델이 종료되었습니다. 모델을 다시 실행하세요.")
            while True:
                self.state_changed.emit("working", self.device)
                try:
                    self.process.stdin.write(json.dumps(request, ensure_ascii=True) + "\n")
                    self.process.stdin.flush()
                    reply = self._response()
                except (OSError, ValueError, RuntimeError) as exc:
                    self._stop_process()
                    self.state_changed.emit("error", str(exc))
                    raise
                if reply.get("event") == "completed":
                    self.state_changed.emit(self.device, "")
                    return Path(reply["output"])
                message = reply.get("message", "Whisper 전사 실패")
                if reply.get("kind") == "gpu" and self.device == "cuda":
                    self._stop_process()
                    self.state_changed.emit("error", message)
                    raise WhisperSessionError(message, "gpu")
                self.state_changed.emit(self.device, "")
                raise RuntimeError(message)

    def stop(self):
        with self._lock:
            self._stop_process()
            self.state_changed.emit("stopped", "")

    def check_process(self):
        if self.process is not None and self.process.poll() is not None:
            self.state_changed.emit("error", "Whisper 프로세스가 예기치 않게 종료되었습니다.")


class WhisperSessionError(RuntimeError):
    def __init__(self, message: str, kind: str | None):
        super().__init__(message)
        self.kind = kind
