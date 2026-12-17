# video-editor-gui v0.3

PyQt6와 FFmpeg, Whisper를 기반으로 영상 구간 컷편집, 클립 순서 재정렬, 멀티 오디오 트랙 및 설명 녹음, 시작/끝 텍스트 카드, 자막 생성·싱크 및 영상 출력을 지원하는 경량 데스크톱 비디오 편집기입니다.

## 주요 기능

- **빠른 구간 선택 & 클립 재정렬**: `IN` / `OUT` 지정 및 `F9` 구간 추가, 클립 순서 이동, 원본·편집본 미리보기.
- **멀티 오디오 트랙 & 설명 녹음**: 다중 오디오 트랙(`A1`, `A2`, `+ A3`), 파형 표시, 음량 정규화 및 내장 설명 녹음 지원.
- **텍스트 카드 & Whisper 자막**: 시작/마지막 텍스트 카드 삽입 및 `faster-whisper` 기반 자막 추출·싱크 지원.
- **15개국어 & 5종 테마 & 라운드 버튼**: 상단에서 15개 언어 및 5종 테마(다크 · 노드 오로라 · 웜 차콜 · 세피아 · 라이트)를 즉시 전환하며 `settings.json`에 자동 저장됩니다.
- **무창 실행 & 로그 기록**: `Start_GUI.vbs`로 콘솔 창 없이 실행되며 오류 로그는 `logs/`에 자동 저장됩니다.

## Windows 단독 실행

[Releases](https://github.com/p78349-crypto/split_video/releases)에서 `VideoEditor.exe`를 내려받아 바로 실행하세요. Python이나 별도 패키지 설치가 필요 없습니다.
- 영상 편집 및 출력에는 `ffmpeg` / `ffprobe`가 필요합니다 (`PATH` 또는 실행 파일 옆 `ffmpeg\bin\`).
- 설정(`settings.json`)과 오류 로그(`logs\`)는 실행 파일 옆에 저장됩니다.

## 소스 코드로 실행

```bash
pip install -r requirements.txt
python editor_gui.py
```

Windows에서는 `Start_GUI.vbs`로 콘솔 창 없이 바로 실행할 수 있습니다. (`ffmpeg` / `ffprobe` 필요)
단독 EXE를 직접 빌드하려면 PyInstaller를 설치한 뒤 `powershell -File packaging_ve\build.ps1`을 실행하세요.

## Whisper 자막 기능 설정 (선택)

컷편집, 클립 재정렬, 멀티 오디오 트랙, FFmpeg 출력은 **Whisper 없이도** 바로 사용할 수 있습니다.
자동 자막 추출 및 설명 녹음 전사 기능을 쓰려면 아래 순서대로 설정하세요.

1. `pip install faster-whisper` 설치
2. 아래 명령으로 CTranslate2 형식의 `faster-whisper-large-v3-turbo` 모델을 `models/` 폴더에 자동 다운로드합니다(또는 환경변수 `VIDEO_EDITOR_WHISPER_MODEL`에 기존 모델 폴더 경로 지정):
   ```bash
   python -m lib_editor.download_model
   ```
3. 앱 상단의 **모델 실행** 버튼을 눌러 모델을 올린 뒤 자막 추출/녹음 전사를 실행합니다.

## 라이선스

CC BY-NC-SA 4.0 라이선스에 따라 배포됩니다. 개인 및 연구용으로는 무료이며, 상업적 활용 및 독점적 재배포는 금지됩니다.
