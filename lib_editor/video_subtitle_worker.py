# encoding: utf-8
"""Transcribe one speech WAV into an SRT file with local Whisper."""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .whisper_worker import (
        build_srt,
        load_whisper_model,
        transcribe_wav_segments,
    )
except ImportError:
    from whisper_worker import (  # type: ignore[no-redef]
        build_srt,
        load_whisper_model,
        transcribe_wav_segments,
    )


def transcribe_wav(
    wav_path: Path,
    output_path: Path,
    model_path: Path,
    language: str = "",
    *,
    model=None,
    allow_fallback: bool = False,
) -> Path:
    if model is None:
        model = load_whisper_model(model_path, allow_fallback=allow_fallback)
    options = {
        "beam_size": 5,
        "vad_filter": True,
        "vad_parameters": {
            "threshold": 0.35,
            "min_silence_duration_ms": 300,
        },
        "no_speech_threshold": 0.5,
        "condition_on_previous_text": False,
    }
    if language:
        options["language"] = language
    model, recognized = transcribe_wav_segments(
        model, model_path, wav_path, allow_fallback=allow_fallback, **options
    )
    entries = [
        {"start": item.start, "end": item.end, "text": item.text}
        for item in recognized
        if item.text.strip()
    ]
    srt_text = build_srt(entries)
    if not srt_text:
        raise RuntimeError("음성에서 자막을 만들지 못했습니다.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(srt_text, encoding="utf-8")
    del model
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wav", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--language", default="")
    args = parser.parse_args()
    transcribe_wav(args.wav, args.output, args.model, args.language)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
