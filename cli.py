# encoding: utf-8
"""
비디오 분할 CLI
===============
비디오를 지정한 시간 단위로 자동 분할 (명령줄)
"""
from pathlib import Path
import logging
import sys

# tools/pipeline/lib 경로 추가
sys.path.insert(0, str(Path(__file__).parent / "tools" / "pipeline"))

from error_log import ErrorLog


def main():
    from lib.split_video_standalone import split_video

    if len(sys.argv) < 2:
        print("사용법: python cli.py <비디오파일> [분할시간(분)]")
        print("예시: python cli.py video.mp4 3")
        return 1

    video = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    return split_video(video, duration)


if __name__ == "__main__":
    log_dir = Path(__file__).resolve().parent / "logs"
    log = None
    try:
        log = ErrorLog(log_dir)
    except OSError as exc:
        print(f"오류 로그 생성 실패: {exc}", file=sys.stderr)
    try:
        raise SystemExit(main())
    except Exception:
        logging.getLogger(__name__).exception("비디오 분할 CLI 실행 실패")
        raise
    finally:
        if log is not None:
            log.close()
