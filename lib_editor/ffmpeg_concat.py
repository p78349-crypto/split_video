# encoding: utf-8
"""
ffmpeg concat demuxer 를 이용한 클립 합치기 / 최종 출력 및 자막 동기화
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .clip_manager import Clip
from .ffmpeg_paths import find_ffmpeg, hidden_subprocess_kwargs


def shift_srt_vtt(content: str, offset_sec: float) -> str:
    # Match: hh:mm:ss,ms or mm:ss,ms
    pattern = r"(?:(\d{2}):)?(\d{2}):(\d{2})([,.])(\d{3})"
    
    def repl(match):
        h, m, s, sep, ms = match.groups()
        hr = int(h) if h is not None else 0
        total_sec = hr * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0
        new_sec = max(0.0, total_sec + offset_sec)
        
        new_h = int(new_sec // 3600)
        new_m = int((new_sec % 3600) // 60)
        new_s = int(new_sec % 60)
        new_ms = int(round((new_sec - int(new_sec)) * 1000))
        if new_ms >= 1000:
            new_ms = 999
        
        return f"{new_h:02d}:{new_m:02d}:{new_s:02d}{sep}{new_ms:03d}"
    
    return re.sub(pattern, repl, content)


def shift_ass(content: str, offset_sec: float) -> str:
    # Match ASS timestamps: h:mm:ss.cs or hh:mm:ss.cs
    pattern = r"(\d{1,2}):(\d{2}):(\d{2})\.(\d{2})"
    
    def repl(match):
        h, m, s, cs = match.groups()
        total_sec = int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100.0
        new_sec = max(0.0, total_sec + offset_sec)
        
        new_h = int(new_sec // 3600)
        new_m = int((new_sec % 3600) // 60)
        new_s = int(new_sec % 60)
        new_cs = int(round((new_sec - int(new_sec)) * 100))
        if new_cs >= 100:
            new_cs = 99
        
        return f"{new_h}:{new_m:02d}:{new_s:02d}.{new_cs:02d}"
    
    return re.sub(pattern, repl, content)


def shift_subtitles(sub_path: Path, out_path: Path, offset_sec: float) -> None:
    if offset_sec == 0.0:
        shutil.copy2(sub_path, out_path)
        return
        
    content = sub_path.read_text(encoding="utf-8", errors="replace")
    ext = sub_path.suffix.lower()
    
    if ext in {".srt", ".vtt"}:
        new_content = shift_srt_vtt(content, offset_sec)
    elif ext == ".ass":
        new_content = shift_ass(content, offset_sec)
    else:
        new_content = content
        
    out_path.write_text(new_content, encoding="utf-8")


_find_ffmpeg = find_ffmpeg


def export(
    source: Path,
    clips: list[Clip],
    output_path: Path,
    sync_offset: float = 0.0,
    log: Callable[[str], None] | None = None,
):
    """
    source 영상에서 clips 순서대로 구간을 잘라 output_path 로 합칩니다.
    재인코딩 없이 스트림 복사 (빠름).

    주의: copy 모드는 키프레임 경계에만 정확하므로
          정밀 컷이 필요하면 force_encode=True 옵션 추가 가능.
    """
    _log = log or print
    if not clips:
        raise ValueError("출력할 클립이 없습니다.")

    ffmpeg = _find_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 각 클립을 개별 임시 파일로 추출 (-ss -to 정밀 컷)
    tmp_dir = Path(tempfile.mkdtemp(prefix="editor_"))
    parts: list[Path] = []

    try:
        for i, clip in enumerate(clips, 1):
            part = tmp_dir / f"part_{i:03d}.mp4"
            cmd = [
                ffmpeg,
                "-hide_banner", "-loglevel", "error",
                "-ss", f"{clip.start:.3f}",
                "-to", f"{clip.end:.3f}",
                "-i", str(source),
                "-c", "copy",
                "-avoid_negative_ts", "make_zero",
                "-y", str(part),
            ]
            _log(
                f"  [{i}/{len(clips)}] "
                f"{clip.start:.1f}s ~ {clip.end:.1f}s → {part.name}"
            )
            res = subprocess.run(
                cmd, capture_output=True,
                text=True, encoding='utf-8', errors='replace',
                **hidden_subprocess_kwargs(),
            )
            if res.returncode != 0:
                raise RuntimeError(
                    f"클립 추출 실패 ({part.name}):\n{res.stderr}")
            parts.append(part)

        # concat list 파일 작성
        concat_txt = tmp_dir / "concat.txt"
        with concat_txt.open("w", encoding="utf-8") as f:
            for p in parts:
                safe = str(p).replace("\\", "/")
                f.write(f"file '{safe}'\n")

        # 최종 합치기
        _log(f"\n병합 중 → {output_path.name}")
        
        # sync_offset이 있으면 먼저 임시 병합 파일 생성 후 싱크 패치 적용
        if sync_offset != 0.0:
            concat_output = tmp_dir / "concat_merged.mp4"
        else:
            concat_output = output_path

        cmd2 = [
            ffmpeg,
            "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c", "copy",
            "-y", str(concat_output),
        ]
        res2 = subprocess.run(
            cmd2, capture_output=True,
            text=True, encoding='utf-8', errors='replace',
            **hidden_subprocess_kwargs(),
        )
        if res2.returncode != 0:
            raise RuntimeError(
                f"최종 병합 실패:\n{res2.stderr}")

        # 싱크 조정 적용
        if sync_offset != 0.0:
            _log(f"싱크 조절 적용 중 ({sync_offset:+.1f}초)...")
            if sync_offset > 0.0:
                cmd3 = [
                    ffmpeg,
                    "-hide_banner", "-loglevel", "error",
                    "-i", str(concat_output),
                    "-itsoffset", f"{sync_offset:.3f}",
                    "-i", str(concat_output),
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-c", "copy",
                    "-y", str(output_path),
                ]
            else:
                abs_offset = abs(sync_offset)
                cmd3 = [
                    ffmpeg,
                    "-hide_banner", "-loglevel", "error",
                    "-itsoffset", f"{abs_offset:.3f}",
                    "-i", str(concat_output),
                    "-i", str(concat_output),
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-c", "copy",
                    "-y", str(output_path),
                ]
            res3 = subprocess.run(
                cmd3, capture_output=True,
                text=True, encoding='utf-8', errors='replace',
                **hidden_subprocess_kwargs(),
            )
            if res3.returncode != 0:
                raise RuntimeError(
                    f"싱크 조절 병합 실패:\n{res3.stderr}")

    finally:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)

    _log(f"✅ 출력 완료: {output_path}")
    return output_path
