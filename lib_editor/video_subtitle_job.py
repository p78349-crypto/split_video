# encoding: utf-8
"""Background job that turns sequence speech into an SRT file."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from .clip_manager import Clip
from .gpu_work_lock import exclusive_gpu_work
from .qt_editor_narration_support import subtitle_directory
from .video_speech_audio import extract_sequence_speech


def resolve_voice_separation_dir(app_root: Path) -> Path | None:
    candidate = app_root.parent / "voice separation"
    if (candidate / "site-packages").is_dir():
        return candidate
    return None


def _separate_vocals_wav(
    speech_wav: Path,
    vocals_wav_16k: Path,
    voice_sep_dir: Path,
    python_path: Path,
    ffmpeg_path: str,
    creationflags: int,
) -> Path:
    with tempfile.TemporaryDirectory(prefix="editor_demucs_") as demucs_tmp:
        demucs_out = Path(demucs_tmp)
        script = (
            "import sys\n"
            "import demucs.audio, demucs.separate, numpy as np, soundfile as sf, torch\n"
            "def _save(wav, path, samplerate=44100, **kw):\n"
            "    data = wav.detach().cpu().numpy() if isinstance(wav, torch.Tensor) else np.asarray(wav)\n"
            "    if data.ndim == 1:\n"
            "        data = data[None, :]\n"
            "    sf.write(path, data.T, samplerate, subtype='PCM_16')\n"
            "demucs.audio.save_audio = _save\n"
            "device = 'cuda' if torch.cuda.is_available() else 'cpu'\n"
            "try:\n"
            "    sys.argv = ['demucs', '--two-stems', 'vocals', '-d', device, "
            f"'--out', {str(demucs_out)!r}, {str(speech_wav)!r}]\n"
            "    demucs.separate.main()\n"
            "except Exception:\n"
            "    if device == 'cpu':\n"
            "        raise\n"
            "    sys.argv = ['demucs', '--two-stems', 'vocals', '-d', 'cpu', "
            f"'--out', {str(demucs_out)!r}, {str(speech_wav)!r}]\n"
            "    demucs.separate.main()\n"
        )
        env = os.environ.copy()
        site_pkg = str(voice_sep_dir / "site-packages")
        env["PYTHONPATH"] = f"{site_pkg}{os.pathsep}{voice_sep_dir}"
        models_dir = voice_sep_dir / "models"
        if models_dir.is_dir():
            env["TORCH_HOME"] = str(models_dir)
            hf_dir = models_dir / "hf"
            if hf_dir.is_dir():
                env["HF_HOME"] = str(hf_dir)
                env["HF_HUB_OFFLINE"] = "1"
        ffmpeg_dir = str(Path(ffmpeg_path).parent)
        if ffmpeg_dir:
            env["PATH"] = f"{ffmpeg_dir}{os.pathsep}{env.get('PATH', '')}"

        sep_result = subprocess.run(
            [str(python_path), "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=creationflags,
        )
        if sep_result.returncode:
            raise RuntimeError(
                sep_result.stderr.strip() or "음성 분리가 실패했습니다."
            )
        raw_vocals = demucs_out / "htdemucs" / speech_wav.stem / "vocals.wav"
        if not raw_vocals.is_file():
            raise RuntimeError("분리된 음성 파일(vocals.wav)을 찾을 수 없습니다.")

        conv = subprocess.run(
            [
                ffmpeg_path,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(raw_vocals),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                "-y",
                str(vocals_wav_16k),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        if conv.returncode or not vocals_wav_16k.is_file():
            raise RuntimeError(
                conv.stderr.strip() or "분리된 음성 변환이 실패했습니다."
            )
    return vocals_wav_16k


def _build_worker_command(
    python_path: Path,
    wav_path: Path,
    output_path: Path,
    model_path: Path,
) -> list[str]:
    worker = Path(__file__).with_name("video_subtitle_worker.py")
    args = [
        "--wav",
        str(wav_path),
        "--output",
        str(output_path),
        "--model",
        str(model_path),
    ]
    if getattr(sys, "frozen", False) and python_path.resolve() == Path(sys.executable).resolve():
        return [str(python_path), "--worker", "video_subtitle_worker", *args]
    if worker.is_file():
        return [str(python_path), str(worker), *args]
    app_root = Path(__file__).resolve().parents[1]
    launcher = (
        "import sys; "
        f"sys.path.insert(0, {str(app_root)!r}); "
        "from lib_editor.video_subtitle_worker import main; "
        "raise SystemExit(main())"
    )
    return [str(python_path), "-c", launcher, *args]


def create_video_subtitle_task(
    clips: list[Clip],
    default_source: Path | None,
    python_path: Path,
    model_path: Path,
    ffmpeg_path: str,
    separate_vocals: bool = False,
    voice_sep_dir: Path | None = None,
    whisper_session=None,
) -> tuple[Callable[[], Path], Path]:
    output_path = subtitle_directory() / (
        f"video_speech_{datetime.now():%Y%m%d_%H%M%S_%f}.srt"
    )

    def task() -> Path:
        lock = (
            exclusive_gpu_work("영상 자막 생성")
            if whisper_session is None or (separate_vocals and whisper_session.device == "cpu")
            else nullcontext()
        )
        with lock:
            creationflags = (
                getattr(subprocess, "CREATE_NO_WINDOW", 0)
                if sys.platform == "win32"
                else 0
            )
            with tempfile.TemporaryDirectory(prefix="editor_speech_") as folder:
                wav_path = Path(folder) / "speech.wav"
                extract_sequence_speech(
                    clips, wav_path, default_source, ffmpeg_path
                )
                transcribe_input = wav_path
                if separate_vocals and voice_sep_dir is not None:
                    vocals_16k = Path(folder) / "vocals_16k.wav"
                    transcribe_input = _separate_vocals_wav(
                        wav_path,
                        vocals_16k,
                        voice_sep_dir,
                        python_path,
                        ffmpeg_path,
                        creationflags,
                    )
                if whisper_session is not None:
                    whisper_session.run({
                        "action": "video", "wav": str(transcribe_input),
                        "output": str(output_path),
                    })
                else:
                    command = _build_worker_command(
                        python_path, transcribe_input, output_path, model_path
                    )
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        creationflags=creationflags,
                    )
                    if result.returncode:
                        raise RuntimeError(
                            result.stderr.strip() or "영상 자막 작업이 실패했습니다."
                        )
            if not output_path.is_file():
                raise RuntimeError("SRT 결과 파일이 생성되지 않았습니다.")
            return output_path

    return task, output_path
