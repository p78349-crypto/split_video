"""Whisper(CTranslate2) 로컬 모델 다운로드 도우미.

사용 예:
    python -m lib_editor.download_model
    python -m lib_editor.download_model --model large-v3
"""

import argparse
import sys
from pathlib import Path

APP_ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
DEFAULT_MODEL = "large-v3-turbo"


def download(model_name: str = DEFAULT_MODEL, output_dir: str | None = None) -> Path:
    """faster-whisper 모델을 로컬 models/ 폴더에 다운로드."""
    try:
        from faster_whisper.utils import download_model
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper가 설치되어 있지 않습니다. 먼저 실행하세요:\n"
            "  pip install faster-whisper"
        ) from exc

    safe_name = model_name.replace("/", "_")
    if not safe_name.startswith("faster-whisper-"):
        safe_name = f"faster-whisper-{safe_name}"

    target = Path(output_dir) if output_dir else (APP_ROOT / "models" / safe_name)
    target.mkdir(parents=True, exist_ok=True)

    print(f"모델 다운로드 시작: {model_name} -> {target}")
    download_model(model_name, output_dir=str(target))
    print(f"다운로드 완료: {target}")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="video-editor-gui Whisper(CTranslate2) 모델 다운로드",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="모델 이름 (예: large-v3-turbo, large-v3, medium, small, base)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="저장 폴더 경로 (기본값: models/faster-whisper-<모델명>)",
    )
    args = parser.parse_args(argv)
    try:
        download(args.model, args.output)
    except Exception as exc:
        print(f"[오류] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
