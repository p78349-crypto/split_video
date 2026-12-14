# encoding: utf-8
"""Export a multi-source video and still-image sequence to MP4."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .audio_track import (
    MUSIC_CROSSFADE_SECONDS,
    MusicClip,
    assign_lanes,
    validate_volume,
)
from .clip_manager import Clip
from .ffmpeg_audio import (
    mix_audio,
    mix_audio_placed,
    prepare_music_track,
)
from .ffmpeg_paths import find_ffmpeg
from .video_probe import probe_media


def export_sequence(
    clips: list[Clip],
    output_path: Path,
    default_source: Path | None = None,
    sync_offset: float = 0.0,
    log: Callable[[str], None] | None = None,
    preview: bool = False,
    music_paths: list | None = None,
    source_volume: float = 1.0,
    music_volume: float = 0.3,
    crossfade_duration: float = MUSIC_CROSSFADE_SECONDS,
    title_overlay: tuple[str, float, str] | None = None,
) -> Path:
    """music_paths: Path 또는 MusicClip(곡별 볼륨 포함) 목록."""
    if not clips:
        raise ValueError("출력할 클립이 없습니다.")
    validate_volume(source_volume, "원본 음량")
    validate_volume(music_volume, "음악 음량")
    if not 0 <= crossfade_duration <= 5:
        raise ValueError("크로스페이드는 0~5초 사이여야 합니다.")
    for clip in clips:
        validate_volume(clip.volume, f"클립 {clip.uid}의 음량")
    music_paths = list(music_paths or [])
    placed = any(
        isinstance(entry, MusicClip) for entry in music_paths
    )

    sources = [_clip_source(clip, default_source) for clip in clips]
    reference = next(
        (path for clip, path in zip(clips, sources) if not clip.is_image),
        sources[0],
    )
    info = probe_media(reference)
    width, height = _sequence_dimensions(
        info.width, info.height, preview
    )
    sequence_duration = sum(clip.duration for clip in clips)
    fps = round(info.fps) if info.fps > 0 else 30
    if preview:
        fps = min(fps, 30)
    ffmpeg = find_ffmpeg()
    write_log = log or print
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="editor_sequence_") as folder:
        temp_dir = Path(folder)
        music_track = None
        if music_paths and not placed:
            music_track = temp_dir / "music_track.m4a"
            prepare_music_track(
                ffmpeg,
                music_paths,
                music_track,
                crossfade_duration,
            )
        overlay_png: Path | None = None
        overlay_duration = 0.0
        if title_overlay is not None:
            overlay_text, overlay_duration, overlay_pos = title_overlay
            if overlay_text.strip() and overlay_duration > 0:
                from .qt_editor_title_cards import render_overlay_title_card

                overlay_png = render_overlay_title_card(
                    temp_dir / "title_overlay.png",
                    overlay_text.strip(),
                    width,
                    height,
                    overlay_pos,
                )

        parts: list[Path] = []
        elapsed = 0.0
        for index, (clip, source) in enumerate(zip(clips, sources), 1):
            part = temp_dir / f"part_{index:03d}.mp4"
            clip_overlay = None
            if overlay_png is not None and elapsed < overlay_duration:
                local_end = min(clip.duration, overlay_duration - elapsed)
                if local_end > 0:
                    clip_overlay = (overlay_png, local_end)
            command = _encode_command(
                ffmpeg,
                clip,
                source,
                part,
                width,
                height,
                fps,
                preview,
                clip_overlay=clip_overlay,
            )
            elapsed += clip.duration
            write_log(
                f"[{index}/{len(clips)}] {source.name} "
                f"({clip.duration:.2f}s)"
            )
            _run(command, f"클립 인코딩 실패 ({source.name})")
            parts.append(part)

        concat_file = temp_dir / "concat.txt"
        with concat_file.open("w", encoding="utf-8") as file:
            for part in parts:
                file.write(f"file '{part.as_posix()}'\n")

        merged = (
            temp_dir / "merged.mp4"
            if sync_offset != 0.0 else output_path
        )
        _run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(concat_file),
                "-c", "copy", "-y", str(merged),
            ],
            "최종 병합 실패",
        )
        if sync_offset != 0.0:
            _apply_sync_offset(ffmpeg, merged, output_path, sync_offset)
        if placed:
            mixed = temp_dir / f"mixed{output_path.suffix or '.mp4'}"
            mix_audio_placed(
                ffmpeg,
                output_path,
                mixed,
                _as_music_clips(music_paths),
                sequence_duration,
                source_volume,
                music_volume,
            )
            mixed.replace(output_path)
        elif music_track is not None or source_volume != 1.0:
            mixed = temp_dir / f"mixed{output_path.suffix or '.mp4'}"
            mix_audio(
                ffmpeg,
                output_path,
                mixed,
                music_track,
                sequence_duration,
                source_volume,
                music_volume,
            )
            mixed.replace(output_path)

    write_log(f"출력 완료: {output_path}")
    return output_path


def _as_music_clips(music_paths: list) -> list[MusicClip]:
    """Path 항목은 길이를 측정해 MusicClip으로 변환 (배치 모드용)."""
    clips = []
    for entry in music_paths:
        if isinstance(entry, MusicClip):
            clips.append(entry)
        else:
            info = probe_media(Path(entry))
            clips.append(MusicClip(Path(entry), info.duration))
    if assign_lanes(clips) is None:
        raise ValueError("음악 겹침이 허용 레인 수를 초과합니다.")
    return clips


def _clip_source(clip: Clip, default_source: Path | None) -> Path:
    source = clip.source_path or default_source
    if source is None:
        raise ValueError(f"클립 {clip.uid}의 원본 미디어가 없습니다.")
    return Path(source)


def _sequence_dimensions(
    source_width: int,
    source_height: int,
    preview: bool,
) -> tuple[int, int]:
    width = max(2, source_width // 2 * 2)
    height = max(2, source_height // 2 * 2)
    if not preview:
        return width, height
    scale = min(1.0, 1280 / width, 720 / height)
    return (
        max(2, int(width * scale) // 2 * 2),
        max(2, int(height * scale) // 2 * 2),
    )


def _encode_command(
    ffmpeg: str,
    clip: Clip,
    source: Path,
    output: Path,
    width: int,
    height: int,
    fps: int,
    preview: bool = False,
    clip_overlay: tuple[Path, float] | None = None,
) -> list[str]:
    duration = f"{clip.duration:.3f}"
    command = [ffmpeg, "-hide_banner", "-loglevel", "error"]
    if clip.is_image:
        command.extend(["-loop", "1", "-framerate", str(fps)])
    else:
        command.extend(["-ss", f"{clip.start:.3f}"])
    command.extend(["-i", str(source)])
    has_anull = not clip.has_audio or clip.is_image
    if has_anull:
        command.extend([
            "-f", "lavfi", "-t", duration, "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
        ])

    overlay_input_index = None
    if clip_overlay is not None:
        overlay_png, overlay_end = clip_overlay
        overlay_input_index = 2 if has_anull else 1
        command.extend(["-loop", "1", "-i", str(overlay_png)])

    audio_input = "1:a:0" if has_anull else "0:a:0"
    base_video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
    )
    preset = "ultrafast" if preview else "veryfast"
    crf = "28" if preview else "20"
    audio_bitrate = "96k" if preview else "128k"
    if clip_overlay is not None and overlay_input_index is not None:
        _, overlay_end = clip_overlay
        filter_complex = (
            f"[0:v:0]{base_video_filter}[vbase];"
            f"[vbase][{overlay_input_index}:v:0]"
            f"overlay=0:0:enable='between(t,0,{overlay_end:.3f})'[vout]"
        )
        command.extend([
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", audio_input, "-t", duration,
            "-c:v", "libx264", "-preset", preset,
            "-crf", crf, "-pix_fmt", "yuv420p",
        ])
    else:
        command.extend([
            "-map", "0:v:0", "-map", audio_input, "-t", duration,
            "-vf", base_video_filter, "-c:v", "libx264", "-preset", preset,
            "-crf", crf, "-pix_fmt", "yuv420p",
        ])
    if clip.volume != 1.0:
        command.extend(["-filter:a", f"volume={clip.volume:.3f}"])
    command.extend([
        "-c:a", "aac", "-b:a", audio_bitrate, "-ar", "48000", "-ac", "2",
        "-shortest", "-y", str(output),
    ])
    return command


def _run(command: list[str], failure: str) -> None:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"{failure}:\n{result.stderr}")


def _apply_sync_offset(
    ffmpeg: str,
    source: Path,
    output: Path,
    offset: float,
) -> None:
    if offset > 0:
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-i", str(source), "-itsoffset", f"{offset:.3f}",
            "-i", str(source), "-map", "0:v:0", "-map", "1:a:0",
            "-c", "copy", "-y", str(output),
        ]
    else:
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-itsoffset", f"{abs(offset):.3f}", "-i", str(source),
            "-i", str(source), "-map", "0:v:0", "-map", "1:a:0",
            "-c", "copy", "-y", str(output),
        ]
    _run(command, "싱크 조절 실패")
