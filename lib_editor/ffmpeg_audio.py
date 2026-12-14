"""Join music clips and mix the resulting track into an exported video."""

import subprocess
from pathlib import Path

from .audio_track import (
    MAX_MUSIC_LANES,
    MusicClip,
    assign_lanes,
    effective_starts,
    validate_volume,
)
from .ffmpeg_paths import hidden_subprocess_kwargs
from .video_probe import probe_media


def _normalize_music(
    music: list,
) -> list[tuple[Path, float, float, float | None]]:
    """Path/MusicClip 목록을 (경로, 볼륨, 앞건너뛰기, 길이)로 통일."""
    normalized = []
    for entry in music:
        if isinstance(entry, MusicClip):
            normalized.append(
                (entry.path, entry.volume, entry.offset, entry.length)
            )
        else:
            normalized.append((Path(entry), 1.0, 0.0, None))
    for _path, volume, _offset, _length in normalized:
        validate_volume(volume, "음악 음량")
    return normalized


def _atrim_prefix(
    offset: float, play_len: float | None, reset_pts: bool = False
) -> str:
    if offset <= 0 and play_len is None:
        return ""
    parts = [f"start={offset:.3f}"] if offset > 0 else []
    if play_len is not None:
        parts.append(f"end={offset + play_len:.3f}")
    pts = ",asetpts=PTS-STARTPTS" if reset_pts else ""
    return f"atrim={':'.join(parts)}{pts},"


def prepare_music_track(
    ffmpeg: str,
    music: list,
    output_path: Path,
    crossfade_duration: float,
) -> Path:
    """music: Path 또는 MusicClip(곡별 볼륨·앞뒤 길이 포함) 목록."""
    entries = _normalize_music(music)
    if not entries:
        raise ValueError("음악 트랙이 비어 있습니다.")

    durations = []
    for path, _volume, offset, length in entries:
        info = probe_media(path)
        if not info.has_audio or info.duration <= 0:
            raise ValueError(f"재생 가능한 오디오가 없습니다: {path}")
        remaining = max(0.1, info.duration - offset)
        durations.append(
            remaining if length is None else min(length, remaining)
        )

    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    filters = []
    for index, (path, volume, offset, length) in enumerate(entries):
        command.extend(["-i", str(path)])
        trim = _atrim_prefix(offset, length)
        filters.append(
            f"[{index}:a:0]{trim}volume={volume:.3f},aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )

    current = "a0"
    for index in range(1, len(entries)):
        output = f"joined{index}"
        fade = min(
            crossfade_duration,
            durations[index - 1],
            durations[index],
        )
        if fade > 0:
            filters.append(
                f"[{current}][a{index}]acrossfade=d={fade:.3f}:"
                f"c1=tri:c2=tri[{output}]"
            )
        else:
            filters.append(
                f"[{current}][a{index}]concat=n=2:v=0:a=1[{output}]"
            )
        current = output

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", f"[{current}]", "-vn", "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-ac", "2", "-y", str(output_path),
    ])
    _run(command, "음악 클립 연결 실패")
    return output_path


def mix_audio(
    ffmpeg: str,
    video_path: Path,
    output_path: Path,
    music_track: Path | None,
    duration: float,
    source_volume: float,
    music_volume: float,
) -> None:
    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    command.extend(["-i", str(video_path)])
    if music_track is not None:
        command.extend(["-stream_loop", "-1", "-i", str(music_track)])
        command.extend([
            "-filter_complex",
            (
                f"[0:a:0]volume={source_volume:.3f}[source];"
                f"[1:a:0]volume={music_volume:.3f}[music];"
                "[source][music]amix=inputs=2:duration=longest:"
                "dropout_transition=0:normalize=0,"
                "alimiter=limit=0.95:level=disabled[aout]"
            ),
            "-map", "0:v:0", "-map", "[aout]",
        ])
    else:
        command.extend([
            "-map", "0:v:0", "-map", "0:a:0",
            "-filter:a", f"volume={source_volume:.3f}",
        ])
    command.extend([
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-ac", "2", "-t", f"{duration:.3f}",
        "-y", str(output_path),
    ])
    _run(command, "음악/음량 적용 실패")


def mix_audio_placed(
    ffmpeg: str,
    video_path: Path,
    output_path: Path,
    music: list[MusicClip],
    duration: float,
    source_volume: float,
    music_volume: float,
) -> None:
    """시작 시각이 지정된 음악들을 영상 소리와 동시 믹스."""
    if assign_lanes(music) is None:
        raise ValueError(
            f"같은 구간에 음악은 최대 {MAX_MUSIC_LANES}개까지 "
            "겹칠 수 있습니다."
        )
    starts = effective_starts(music)
    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    command.extend(["-i", str(video_path)])
    filters = [f"[0:a:0]volume={source_volume:.3f}[source]"]
    labels = ["[source]"]
    for index, (clip, start) in enumerate(zip(music, starts)):
        command.extend(["-i", str(clip.path)])
        delay_ms = max(0, round(start * 1000))
        gain = clip.volume * music_volume
        trim = _atrim_prefix(
            clip.offset,
            clip.play_duration if clip.length is not None else None,
            reset_pts=True,
        )
        filters.append(
            f"[{index + 1}:a:0]{trim}volume={gain:.3f},"
            f"aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}:all=1[m{index}]"
        )
        labels.append(f"[m{index}]")
    filters.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:"
        "dropout_transition=0:normalize=0,"
        "alimiter=limit=0.95:level=disabled[aout]"
    )
    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-ac", "2", "-t", f"{duration:.3f}",
        "-y", str(output_path),
    ])
    _run(command, "음악 배치 믹스 실패")


def _run(command: list[str], failure: str) -> None:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_subprocess_kwargs(),
    )
    if result.returncode:
        raise RuntimeError(f"{failure}:\n{result.stderr}")
