# video-editor-gui v0.3

[한국어 문서 (Korean)](./README.ko.md)

A lightweight Windows Python (PyQt6) video editor for range cutting, clip reordering, multi-track audio & narration recording, title cards, Whisper subtitle generation/sync, and FFmpeg export.

## Features

- **Fast Range Cutting & Reordering**: Mark `IN` / `OUT` points, add clips (`F9`), reorder sequence clips, and preview source or edited sequence.
- **Multi-Track Audio & Narration**: Separate audio tracks (`A1`, `A2`, `+ A3`), waveform display, normalization, and built-in narration recording.
- **Title Cards & Subtitles**: Add opening/closing text cards and generate or sync subtitles using `faster-whisper`.
- **15 Languages, 5 Themes & Rounded UI**: Instant switching across 15 languages and 5 themes (Dark, Nord Aurora, Warm Charcoal, Sepia, Light) with 8px rounded buttons and `settings.json` persistence.
- **Windowless Launcher & Error Logs**: Launch without a console window via `Start_GUI.vbs`; errors are recorded under `logs/`.

## Standalone Windows Application

Download `VideoEditor.exe` from [Releases](https://github.com/p78349-crypto/split_video/releases) and run it directly. No Python installation or dependencies are required.
- `ffmpeg` / `ffprobe` is required for video processing and export (on `PATH` or in `ffmpeg\bin\` next to the executable).
- Settings (`settings.json`) and logs (`logs\`) are saved next to the executable.

## Run from Source

```bash
pip install -r requirements.txt
python editor_gui.py
```

On Windows, double-click `Start_GUI.vbs` to launch without a console window. (`ffmpeg` / `ffprobe` required on `PATH` or in `ffmpeg/bin/`.)
To build the standalone executable yourself, install PyInstaller and run `powershell -File packaging_ve\build.ps1`.

## Whisper Subtitle Setup (Optional)

Cutting, clip reordering, multi-track audio, and FFmpeg export work **without** Whisper.
To enable automatic subtitle generation / narration transcription:

1. Install `faster-whisper`: `pip install faster-whisper`
2. Download the pre-converted CTranslate2 `faster-whisper-large-v3-turbo` model into `models/` with:
   ```bash
   python -m lib_editor.download_model
   ```
   (Or set the `VIDEO_EDITOR_WHISPER_MODEL` environment variable to an existing model folder path.)
3. Click **Run Model** in the top bar before extracting subtitles or transcribing narration.

## License

**Distributed under CC BY-NC-SA 4.0 License. Free for personal/research use. Commercial utilization or proprietary redistribution is strictly prohibited.**
