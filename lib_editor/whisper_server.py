# encoding: utf-8
"""Resident Whisper process with a line-oriented JSON protocol."""

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys

from .video_subtitle_worker import transcribe_wav
from .whisper_worker import (
    WhisperGpuError, WhisperSetupError, load_whisper_model, transcribe_manifest,
)


def _send(stream, **message):
    stream.write(json.dumps(message, ensure_ascii=True) + "\n")
    stream.flush()


def serve(model_path: Path, device: str) -> int:
    protocol = sys.stdout
    sys.stdout = sys.stderr
    lock = nullcontext()
    try:
        with lock:
            model = load_whisper_model(
                model_path, force_cpu=device == "cpu", allow_fallback=False
            )
            if device == "cuda":
                import numpy as np

                try:
                    segments, _ = model.transcribe(
                        np.zeros(16000, dtype=np.float32),
                        language="ko", beam_size=1, vad_filter=False,
                    )
                    list(segments)
                except (RuntimeError, ValueError, OSError) as exc:
                    raise WhisperGpuError(str(exc)) from exc
            _send(protocol, event="ready", device=device)
            for line in sys.stdin:
                try:
                    request = json.loads(line)
                    action = request["action"]
                    if action == "stop":
                        _send(protocol, event="stopped")
                        return 0
                    if action == "video":
                        path = transcribe_wav(
                            Path(request["wav"]), Path(request["output"]), model_path,
                            request.get("language", ""), model=model, allow_fallback=False,
                        )
                    elif action == "narration":
                        path = transcribe_manifest(
                            Path(request["manifest"]), Path(request["output"]), model_path,
                            request["ffmpeg"], model=model, allow_fallback=False,
                        )
                    else:
                        raise ValueError(f"Unknown Whisper action: {action}")
                    _send(protocol, event="completed", output=str(path))
                except WhisperGpuError as exc:
                    _send(protocol, event="error", kind="gpu", message=str(exc))
                except (RuntimeError, ValueError, OSError, KeyError) as exc:
                    _send(protocol, event="error", kind="other", message=str(exc))
    except Exception as exc:
        _send(
            protocol, event="error",
            kind="gpu" if device == "cuda" and not isinstance(
                exc, (FileNotFoundError, WhisperSetupError)
            ) else "other", message=str(exc),
        )
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--device", choices=("cuda", "cpu"), required=True)
    args = parser.parse_args()
    if args.device == "cpu":
        os.environ["VIDEO_EDITOR_WHISPER_DEVICE"] = "cpu"
    else:
        os.environ["VIDEO_EDITOR_WHISPER_DEVICE"] = "cuda"
    return serve(args.model, args.device)
