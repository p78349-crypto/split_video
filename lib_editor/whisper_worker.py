# encoding: utf-8
"""Offline faster-whisper worker that writes narrated-sequence SRT."""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import tempfile
import wave
from pathlib import Path

_LOG = logging.getLogger(__name__)
_CUDA_DLL_HANDLES = []


def _prepare_cuda_libraries() -> None:
    root = Path(__file__).resolve().parents[2]
    candidates = (
        root / "runtime" / "python" / "Lib" / "site-packages" / "torch" / "lib",
        root / "ReadingBooks" / "runtime" / "python" / "Lib" / "site-packages" / "torch" / "lib",
    )
    for folder in candidates:
        if (folder / "cublas64_12.dll").is_file() and (folder / "cudnn64_9.dll").is_file():
            path = str(folder)
            if path not in os.environ.get("PATH", "").split(os.pathsep):
                os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    _CUDA_DLL_HANDLES.append(os.add_dll_directory(path))
            return

def _raw_format(segment: dict) -> str:
    sample_format = segment["sample_format"]
    byte_order = segment["byte_order"]
    if sample_format == "u8":
        return sample_format
    return sample_format + byte_order


def _to_wav(
    ffmpeg: str,
    segment: dict,
    output_path: Path,
) -> None:
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        _raw_format(segment),
        "-ar",
        str(segment["sample_rate"]),
        "-ac",
        str(segment["channels"]),
        "-i",
        segment["raw_path"],
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        "-y",
        str(output_path),
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    kwargs = {"creationflags": flags} if flags else {}
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )
    if result.returncode:
        raise RuntimeError(f"녹음 음성 변환 실패:\n{result.stderr}")


def _timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return (
        f"{hours:02}:{minutes:02}:{whole_seconds:02},"
        f"{milliseconds:03}"
    )


def build_srt(entries: list[dict[str, object]]) -> str:
    cues = []
    for entry in entries:
        text = str(entry["text"]).strip()
        if not text:
            continue
        start = max(0.0, float(entry["start"]))
        end = max(start + 0.1, float(entry["end"]))
        cues.append((start, end, text))
    cues.sort(key=lambda cue: cue[0])
    return "".join(
        f"{index}\n{_timestamp(start)} --> {_timestamp(end)}\n{text}\n\n"
        for index, (start, end, text) in enumerate(cues, 1)
    )


def read_pcm16_wav(wav_path: Path):
    """FFmpeg가 추출한 16kHz 모노 16-bit WAV를 float32 배열로 직접 로드."""
    import numpy as np

    with wave.open(str(wav_path), "rb") as handle:
        raw = handle.readframes(handle.getnframes())
    if not raw:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


class WhisperGpuError(RuntimeError):
    pass


class WhisperSetupError(RuntimeError):
    pass


def load_whisper_model(
    model_path: Path, force_cpu: bool = False, allow_fallback: bool = False
):
    if not (model_path / "model.bin").is_file():
        raise FileNotFoundError(
            f"faster-whisper 모델 파일이 없습니다: {model_path / 'model.bin'}"
        )
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise WhisperSetupError(
            "Whisper 실행 환경에 faster-whisper가 없습니다."
        ) from exc
    forced = os.environ.get("VIDEO_EDITOR_WHISPER_DEVICE", "").strip()
    if force_cpu or forced == "cpu":
        return WhisperModel(
            str(model_path),
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
    try:
        _prepare_cuda_libraries()
        return WhisperModel(
            str(model_path),
            device=forced or "cuda",
            compute_type="int8_float16",
            local_files_only=True,
        )
    except (RuntimeError, ValueError, OSError) as exc:
        if not allow_fallback:
            raise WhisperGpuError(str(exc)) from exc
        _LOG.warning("Whisper GPU 로딩 실패, CPU로 전환합니다: %s", exc)
        return WhisperModel(
            str(model_path),
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )


def transcribe_wav_segments(
    model, model_path: Path, wav_path: Path, *, allow_fallback: bool = False, **options
) -> tuple[object, list]:
    """CUDA 오류를 보고하며 명시적으로 허용된 경우에만 CPU로 재시도한다."""
    audio = read_pcm16_wav(wav_path)
    if audio.size == 0:
        return model, []
    try:
        recognized, _info = model.transcribe(audio, **options)
        return model, list(recognized)
    except (RuntimeError, ValueError, OSError) as exc:
        forced = os.environ.get("VIDEO_EDITOR_WHISPER_DEVICE", "").strip()
        if forced == "cpu" or getattr(getattr(model, "model", None), "device", None) == "cpu":
            raise
        if not allow_fallback:
            raise WhisperGpuError(str(exc)) from exc
        _LOG.warning("Whisper GPU 전사 실패, CPU로 다시 시도합니다: %s", exc)
        cpu_model = load_whisper_model(model_path, force_cpu=True)
        recognized, _info = cpu_model.transcribe(audio, **options)
        return cpu_model, list(recognized)


def transcribe_manifest(
    manifest_path: Path,
    output_path: Path,
    model_path: Path,
    ffmpeg: str,
    *,
    model=None,
    allow_fallback: bool = False,
) -> Path:
    if not (model_path / "model.bin").is_file():
        raise FileNotFoundError(
            f"faster-whisper 모델 파일이 없습니다: {model_path / 'model.bin'}"
        )
    segments = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not segments:
        raise ValueError("전사할 녹음 구간이 없습니다.")
    if model is None:
        model = load_whisper_model(model_path, allow_fallback=allow_fallback)
    entries = []
    with tempfile.TemporaryDirectory(prefix="editor_narration_wav_") as folder:
        wav_dir = Path(folder)
        for index, item in enumerate(segments, 1):
            if int(item["byte_count"]) == 0:
                continue
            wav_path = wav_dir / f"segment_{index:03d}.wav"
            _to_wav(ffmpeg, item, wav_path)
            model, recognized = transcribe_wav_segments(
                model,
                model_path,
                wav_path,
                allow_fallback=allow_fallback,
                language="ko",
                beam_size=5,
                word_timestamps=True,
                vad_filter=True,
                vad_parameters={
                    "threshold": 0.3,
                    "min_silence_duration_ms": 300,
                },
                no_speech_threshold=0.45,
                condition_on_previous_text=False,
            )
            offset = float(item["start_seconds"])
            entries.extend(
                {
                    "start": offset + segment.start,
                    "end": offset + segment.end,
                    "text": segment.text,
                }
                for segment in recognized
                if segment.text.strip()
            )
    srt_text = build_srt(entries)
    if not srt_text:
        raise RuntimeError("음성에서 자막을 만들지 못했습니다.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(srt_text, encoding="utf-8")
    del model
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--ffmpeg", required=True)
    args = parser.parse_args()
    transcribe_manifest(
        args.manifest,
        args.output,
        args.model,
        args.ffmpeg,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
