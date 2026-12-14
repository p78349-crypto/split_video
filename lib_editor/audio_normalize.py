# encoding: utf-8
"""Measure audio loudness and compute normalization gains."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .audio_track import VOLUME_MAX, VOLUME_MIN
from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs

# 자동 평준화 목표 평균 음량 (dB)
TARGET_MEAN_DB = -20.0

_MEAN_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")


def measure_mean_volume(
    source: Path,
    start: float,
    duration: float,
) -> float | None:
    """구간 평균 음량(dB)을 측정. 실패/무음성 시 None."""
    if duration <= 0:
        return None
    ffmpeg = find_ffmpeg()
    command = [ffmpeg, "-hide_banner"]
    if start > 0:
        command.extend(["-ss", f"{start:.3f}"])
    command.extend([
        "-t", f"{duration:.3f}", "-i", str(source),
        "-vn", "-af", "volumedetect", "-f", "null", "-",
    ])
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_subprocess_kwargs(),
    )
    if result.returncode:
        return None
    match = _MEAN_RE.search(result.stderr or "")
    return float(match.group(1)) if match else None


def gain_for_target(
    mean_db: float,
    target_db: float = TARGET_MEAN_DB,
) -> float:
    """목표 평균 음량에 맞추는 선형 배율 (허용 범위로 제한)."""
    gain = 10 ** ((target_db - mean_db) / 20)
    return max(VOLUME_MIN, min(VOLUME_MAX, round(gain, 2)))
