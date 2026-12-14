# video-editor-gui v0.2

[한국어 문서 (Korean)](./README.ko.md)

A lightweight Windows Python (PyQt6) video editor for range cutting, clip reordering, multi-track audio & narration recording, title cards, Whisper subtitle generation/sync, and FFmpeg export.

## Features

- **Fast Range Cutting & Reordering**: Mark `IN` / `OUT` points, add clips (`F9`), reorder sequence clips, and preview source or edited sequence.
- **Multi-Track Audio & Narration**: Separate audio tracks (`A1`, `A2`, `+ A3`), waveform display, normalization, and built-in narration recording.
- **Title Cards & Subtitles**: Add opening/closing text cards and generate or sync subtitles using `faster-whisper`.
- **15 Languages, 5 Themes & Rounded UI**: Instant switching across 15 languages and 5 themes (Dark, Nord Aurora, Warm Charcoal, Sepia, Light) with 8px rounded buttons and `settings.json` persistence.
- **Windowless Launcher & Error Logs**: Launch without a console window via `Start_GUI.vbs`; errors are recorded under `logs/`.

## Quick Start

```bash
pip install -r requirements.txt
python editor_gui.py
```

On Windows, double-click `Start_GUI.vbs` to launch without a console window. (`ffmpeg` / `ffprobe` required on `PATH` or in `ffmpeg/bin/`.)

## Whisper Subtitle Setup (Optional)

Cutting, clip reordering, multi-track audio, and FFmpeg export work **without** Whisper.
To enable automatic subtitle generation / narration transcription:

1. Install `faster-whisper`: `pip install faster-whisper`
2. Download a **pre-converted CTranslate2** `faster-whisper-large-v3-turbo` model from Hugging Face (for example `deepdml/faster-whisper-large-v3-turbo-ct2` or `Systran/faster-whisper-large-v3` — containing `model.bin`, `tokenizer.json`, `vocabulary.json`, `preprocessor_config.json`; no manual conversion needed) and place it in:
   - `models/faster-whisper-large-v3-turbo/` inside the app folder, **or**
   - set the `VIDEO_EDITOR_WHISPER_MODEL` environment variable to your model folder path.
3. Click **Run Model** in the top bar before extracting subtitles or transcribing narration.

## License

**Distributed under CC BY-NC-SA 4.0 License. Free for personal/research use. Commercial utilization or proprietary redistribution is strictly prohibited.**
