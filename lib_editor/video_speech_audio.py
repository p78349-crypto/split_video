# encoding: utf-8
"""Extract edited-sequence speech audio for subtitle transcription."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .clip_manager import Clip
from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs


def _source(clip: Clip, default_source: Path | None) -> Path | None:
    return clip.source_path or default_source


def _has_speech(clip: Clip, default_source: Path | None) -> bool:
    return (
        not clip.is_image
        and clip.has_audio
        and clip.duration > 0
        and _source(clip, default_source) is not None
    )


def build_speech_extract(
    clips: list[Clip],
    output: Path,
    default_source: Path | None = None,
    ffmpeg: str | None = None,
) -> tuple[list[str], str]:
    if not clips:
        raise ValueError("자막을 만들 클립이 없습니다.")
    if not any(_has_speech(clip, default_source) for clip in clips):
        raise ValueError("음성이 있는 영상 클립이 없습니다.")
    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for index, clip in enumerate(clips):
        if _has_speech(clip, default_source):
            source = _source(clip, default_source)
            inputs.extend(["-i", str(source)])
            filters.append(
                f"[{index}:a]atrim={clip.start:.3f}:{clip.end:.3f},"
                "asetpts=PTS-STARTPTS,aresample=16000,"
                f"aformat=channel_layouts=mono[a{index}]"
            )
        else:
            inputs.extend([
                "-f", "lavfi", "-t", f"{clip.duration:.3f}",
                "-i", "anullsrc=r=16000:cl=mono",
            ])
            filters.append(
                f"[{index}:a]aformat=channel_layouts=mono[a{index}]"
            )
        labels.append(f"[a{index}]")
    filters.append(
        "".join(labels)
        + f"concat=n={len(clips)}:v=0:a=1[out]"
    )
    graph = ";".join(filters)
    command = [
        ffmpeg or find_ffmpeg(),
        "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", graph,
        "-map", "[out]",
        "-c:a", "pcm_s16le",
        "-y", str(output),
    ]
    return command, graph


def extract_sequence_speech(
    clips: list[Clip],
    output: Path,
    default_source: Path | None = None,
    ffmpeg: str | None = None,
) -> Path:
    command, _graph = build_speech_extract(
        clips, output, default_source, ffmpeg
    )
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_subprocess_kwargs(),
    )
    if result.returncode:
        raise RuntimeError(
            f"영상 음성 추출 실패:\n{result.stderr.strip()}"
        )
    if not output.is_file():
        raise RuntimeError("영상 음성 파일이 생성되지 않았습니다.")
    return output
