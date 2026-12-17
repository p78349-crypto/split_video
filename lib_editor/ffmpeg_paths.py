# encoding: utf-8
"""Resolve the video editor's FFmpeg executable."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def hidden_subprocess_kwargs() -> dict[str, int]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"creationflags": flags} if flags else {}


def find_ffmpeg() -> str:
    env_ff = os.environ.get("FFMPEG")
    if env_ff and Path(env_ff).is_file():
        return env_ff

    app_root = Path(__file__).resolve().parents[1]
    project_root = app_root.parent
    roots = [app_root, project_root]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        meipass = getattr(sys, "_MEIPASS", None)
        roots = [exe_dir, *([Path(meipass)] if meipass else []), *roots]
    for root in roots:
        for rel in (
            Path("ffmpeg/ffmpeg-8.1-full_build/bin/ffmpeg.exe"),
            Path("ffmpeg/bin/ffmpeg.exe"),
            Path("tools/ffmpeg/bin/ffmpeg.exe"),
            Path("bin/ffmpeg.exe"),
        ):
            candidate = root / rel
            if candidate.is_file():
                return str(candidate)

    try:
        root_text = str(project_root)
        if root_text not in sys.path:
            sys.path.insert(0, root_text)
        from shared import find_ffmpeg as find_project_ffmpeg
        found = find_project_ffmpeg(project_root)
        if found:
            return found
    except ImportError:
        pass

    return shutil.which("ffmpeg") or "ffmpeg"
