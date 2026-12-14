# encoding: utf-8
"""
ffprobe 기반 영상 정보 추출
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from dataclasses import dataclass

from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs


@dataclass
class VideoInfo:
    path: Path
    duration: float   # 초
    width: int
    height: int
    fps: float
    is_image: bool = False
    has_audio: bool = False


def _find_ffprobe() -> str:
    ffmpeg = Path(find_ffmpeg())
    if ffmpeg.is_file():
        probe = ffmpeg.with_name("ffprobe.exe")
        if probe.is_file():
            return str(probe)
    return "ffprobe"


def probe(video_path: str | Path) -> VideoInfo:
    """영상 메타데이터 반환"""
    video_path = Path(video_path)
    cmd = [
        _find_ffprobe(),
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        str(video_path),
    ]
    result = subprocess.run(
        cmd, capture_output=True,
        text=True, encoding='utf-8', errors='replace',
        **hidden_subprocess_kwargs(),
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe 실패:\n{result.stderr}")
    if not result.stdout:
        raise RuntimeError("ffprobe 출력이 비어있습니다. 파일을 확인하세요.")

    data = json.loads(result.stdout)
    duration = float(data["format"].get("duration", 0))

    width = height = fps_val = 0
    has_audio = False
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            width = int(s.get("width", 0))
            height = int(s.get("height", 0))
            r = s.get("r_frame_rate", "25/1")
            try:
                n, d = r.split("/")
                fps_val = float(n) / float(d) if float(d) else 25.0
            except Exception:
                fps_val = 25.0
        elif s.get("codec_type") == "audio":
            has_audio = True

    return VideoInfo(
        path=video_path,
        duration=duration,
        width=width,
        height=height,
        fps=fps_val,
        has_audio=has_audio,
    )


def probe_image(image_path: str | Path, duration: float = 5.0) -> VideoInfo:
    from PIL import Image

    image_path = Path(image_path)
    with Image.open(image_path) as image:
        width, height = image.size
    return VideoInfo(
        path=image_path,
        duration=duration,
        width=width,
        height=height,
        fps=30.0,
        is_image=True,
    )


def is_audio_only(info: VideoInfo) -> bool:
    """영상 스트림 없이 오디오만 있는 미디어(음악 파일) 여부."""
    return not info.is_image and info.width <= 0 and info.has_audio


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mkv", ".mov", ".wmv"}
AUDIO_SUFFIXES = {
    ".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma",
}
MEDIA_SUFFIXES = IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES


def probe_media(media_path: str | Path) -> VideoInfo:
    path = Path(media_path)
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return probe_image(path)
    return probe(path)
