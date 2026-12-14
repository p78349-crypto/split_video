# encoding: utf-8
"""
특정 타임스탬프의 프레임을 PIL Image 로 추출
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs


_find_ffmpeg = find_ffmpeg


def extract_frame(
    video_path: str | Path,
    ts: float,
    width: int = 640,
    height: int = 360,
):
    """
    video_path 의 ts 초 위치 프레임을 리턴.
    width/height 로 리사이즈 (비율 유지).
    """
    from PIL import Image
    source_path = Path(video_path)
    if source_path.suffix.lower() in {
        ".jpg", ".jpeg", ".png", ".bmp", ".webp"
    }:
        with Image.open(source_path) as source:
            image = source.convert("RGB")
            image.thumbnail(
                (width, height),
                Image.Resampling.LANCZOS,
            )
            return image.copy()

    video_path = str(video_path)
    ffmpeg = _find_ffmpeg()

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
        tmp = Path(tf.name)

    cmd = [
        ffmpeg,
        "-hide_banner", "-loglevel", "error",
        "-ss", f"{ts:.3f}",
        "-i", video_path,
        "-frames:v", "1",
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease",
        "-y", str(tmp),
    ]
    try:
        res = subprocess.run(
            cmd, capture_output=True, **hidden_subprocess_kwargs()
        )
        if res.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
            raise RuntimeError("프레임을 추출하지 못했습니다.")
        with Image.open(tmp) as opened:
            return opened.copy()
    finally:
        tmp.unlink(missing_ok=True)
