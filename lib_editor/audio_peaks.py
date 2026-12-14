# encoding: utf-8
"""Extract audio envelope levels for clip and music waveform display."""

from __future__ import annotations

import array
import subprocess
from pathlib import Path

from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs

SAMPLE_RATE = 8000
DEFAULT_BUCKETS = 600


def _normalize_envelope(raws: list[float]) -> list[float]:
    if not raws:
        return []
    top = max(raws)
    if top < 0.01:
        return [0.0 for _ in raws]
    low = min(raws)
    if len(raws) >= 8 and top - low >= 0.05 and low > top * 0.25:
        floor = low * 0.78
        span = max(0.01, top - floor)
        return [
            min(0.92, max(0.06, (val - floor) / span * 0.84 + 0.08))
            for val in raws
        ]
    gain = min(3.2, 0.88 / top) if top < 0.88 else 1.0
    return [min(0.95, val * gain) for val in raws]


def extract_clip_peaks(
    source: Path,
    start: float,
    duration: float,
    buckets: int = DEFAULT_BUCKETS,
) -> list[float]:
    """Return 0.0~1.0 waveform levels across the clip audio.

    Returns an empty list when the media has no readable audio.
    """
    if duration <= 0 or buckets <= 0:
        return []
    ffmpeg = find_ffmpeg()
    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    if start > 0:
        command.extend(["-ss", f"{start:.3f}"])
    command.extend([
        "-i", str(source), "-t", f"{duration:.3f}",
        "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-f", "s16le", "pipe:1",
    ])
    result = subprocess.run(
        command, capture_output=True, **hidden_subprocess_kwargs()
    )
    if result.returncode or not result.stdout:
        return []
    samples = array.array("h")
    usable = len(result.stdout) // 2 * 2
    samples.frombytes(result.stdout[:usable])
    if not samples:
        return []
    bucket_size = max(1, len(samples) // buckets)
    raws = []
    for index in range(0, len(samples), bucket_size):
        chunk = samples[index:index + bucket_size]
        mean_level = sum(abs(val) for val in chunk) / (
            len(chunk) * 32768
        )
        peak_level = max(abs(val) for val in chunk) / 32768
        raws.append(mean_level * 1.35 + peak_level * 0.15)
    return _normalize_envelope(raws[:buckets])
