# encoding: utf-8
"""Path and worker helpers for local narration transcription."""

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from .narration_audio import CaptureSegment
from .gpu_work_lock import exclusive_gpu_work


MODEL_ENV = "VIDEO_EDITOR_WHISPER_MODEL"
PYTHON_ENV = "VIDEO_EDITOR_WHISPER_PYTHON"
_DEV_USB_WHISPER = Path(r"D:\nvidia1660-6gbLocalM-USB\faster-whisper-large-v3-turbo")


def resolve_model(app_root: Path) -> Path:
    configured = os.environ.get(MODEL_ENV, "").strip()
    candidates = (
        [Path(configured)] if configured else [
            app_root / "models" / "faster-whisper-large-v3-turbo",
            app_root / "faster-whisper-large-v3-turbo",
            app_root.parent / "faster-whisper-large-v3-turbo",
            _DEV_USB_WHISPER,
        ]
    )
    for candidate in candidates:
        if (
            (candidate / "model.bin").is_file()
            and (candidate / "tokenizer.json").is_file()
            and (candidate / "vocabulary.json").is_file()
            and (candidate / "preprocessor_config.json").is_file()
        ):
            return candidate
    raw_candidates = (
        (Path(configured),)
        if configured else (
            app_root / "models" / "Whisper large-v3 turbo",
            app_root.parent / "Whisper large-v3 turbo",
            _DEV_USB_WHISPER.parent / "Whisper large-v3 turbo",
        )
    )
    if any((path / "model.safetensors").is_file() for path in raw_candidates):
        raise FileNotFoundError(
            "Whisper 체크포인트 변환 및 토크나이저 파일 복사가 필요합니다."
        )
    raise FileNotFoundError(
        "Whisper 모델(faster-whisper-large-v3-turbo)을 찾지 못했습니다.\n"
        f"1) '{app_root / 'models' / 'faster-whisper-large-v3-turbo'}' 폴더에 "
        "CTranslate2 모델(model.bin 등)을 넣거나,\n"
        f"2) 환경변수 {MODEL_ENV} 에 모델 폴더 경로를 지정하세요."
    )


def resolve_python(app_root: Path) -> Path:
    configured = os.environ.get(PYTHON_ENV, "").strip()
    candidates = (
        [Path(configured)] if configured else [
            app_root / "python" / "python.exe",
            app_root.parent / "python" / "python.exe",
            app_root.parent / "WhisperRuntime" / "Scripts" / "python.exe",
            Path(r"D:\AIModel\WhisperRuntime\Scripts\python.exe"),
        ]
    )
    if importlib.util.find_spec("faster_whisper"):
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe":
            console_exe = exe.with_name("python.exe")
            if console_exe.is_file():
                exe = console_exe
        candidates.insert(0 if not configured else 1, exe)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"Whisper 실행 환경이 없습니다. "
        f"{PYTHON_ENV}에 Python 경로를 지정하세요."
    )


def subtitle_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return (
            Path(local_app_data)
            / "ProjectTalaria"
            / "VideoEditor"
            / "GeneratedSubtitles"
        )
    return Path.home() / ".project-talaria" / "VideoEditor" / "Subtitles"


def create_transcription_job(
    session_dir: Path,
    segments: list[CaptureSegment],
    python_path: Path,
    model_path: Path,
    ffmpeg_path: str,
    whisper_session=None,
) -> tuple[Callable[[], Path], Path]:
    manifest_path = session_dir / "segments.json"
    output_path = subtitle_directory() / (
        f"narration_{datetime.now():%Y%m%d_%H%M%S_%f}.srt"
    )
    manifest = [
        {
            "raw_path": str(item.raw_path),
            "start_seconds": item.start_seconds,
            "sample_rate": item.sample_rate,
            "channels": item.channels,
            "sample_format": item.sample_format,
            "byte_order": item.byte_order,
            "byte_count": item.byte_count,
        }
        for item in segments
    ]
    worker_script = Path(__file__).with_name("whisper_worker.py")
    args = [
        "--manifest",
        str(manifest_path),
        "--output",
        str(output_path),
        "--model",
        str(model_path),
        "--ffmpeg",
        ffmpeg_path,
    ]
    if worker_script.is_file():
        command = [str(python_path), str(worker_script), *args]
    else:
        app_root = Path(__file__).resolve().parents[1]
        launcher = (
            "import sys; "
            f"sys.path.insert(0, {str(app_root)!r}); "
            "from lib_editor.whisper_worker import main; "
            "raise SystemExit(main())"
        )
        command = [str(python_path), "-c", launcher, *args]

    def task() -> Path:
        lock = exclusive_gpu_work("설명 녹음 자막 생성") if whisper_session is None else nullcontext()
        with lock:
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False),
                encoding="utf-8",
            )
            if whisper_session is not None:
                whisper_session.run(
                    {"action": "narration", "manifest": str(manifest_path),
                     "output": str(output_path), "ffmpeg": ffmpeg_path}
                )
            else:
                creationflags = (
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    if sys.platform == "win32"
                    else 0
                )
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=creationflags,
                )
                if result.returncode:
                    raise RuntimeError(
                        result.stderr.strip() or "Whisper 전사 작업이 실패했습니다."
                    )
            if not output_path.is_file():
                raise RuntimeError("SRT 결과 파일이 생성되지 않았습니다.")
            return output_path

    return task, output_path
