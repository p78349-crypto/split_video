# encoding: utf-8
"""15-language i18n support for the PyQt6 video editor."""

from __future__ import annotations

SUPPORTED_LANGUAGES: list[tuple[str, str]] = [
    ("ko", "한국어"),
    ("en", "English"),
    ("ja", "日本語"),
    ("zh-CN", "简体中文"),
    ("zh-TW", "繁體中文"),
    ("es", "Español"),
    ("fr", "Français"),
    ("de", "Deutsch"),
    ("ru", "Русский"),
    ("ar", "العربية"),
    ("hi", "हिन्दी"),
    ("pt", "Português"),
    ("id", "Bahasa Indonesia"),
    ("vi", "Tiếng Việt"),
    ("it", "Italiano"),
]

PACKS: dict[str, dict[str, str]] = {
    "ko": {
        "win_title": "비디오 편집기 | 구간 선택 - 재정렬 - 출력",
        "header": "🎬 미디어 선택  →  구간/사진 지정  →  삽입 위치 선택  →  출력",
        "whisper_off": "Whisper: 꺼짐",
        "btn_model": "모델 실행",
        "btn_help": "도움말",
        "status_init": "미디어를 불러와 편집을 시작하세요.",
    },
    "en": {
        "win_title": "Video Editor | Select Range - Reorder - Export",
        "header": "🎬 Select Media  ->  Mark Range/Photo  ->  Insert Position  ->  Export",
        "whisper_off": "Whisper: Off",
        "btn_model": "Run Model",
        "btn_help": "Help",
        "status_init": "Load media files to start editing.",
    },
    "ja": {"win_title": "動画エディタ | 区間選択・並替・出力", "header": "🎬 メディア選択 → 区間/写真指定 → 挿入位置 → 出力", "whisper_off": "Whisper: オフ", "btn_model": "モデル実行", "btn_help": "ヘルプ", "status_init": "メディアを読み込んで編集を開始してください。"},
    "zh-CN": {"win_title": "视频编辑器 | 选区 · 重排 · 导出", "header": "🎬 选择媒体 → 指定片段/图片 → 插入位置 → 导出", "whisper_off": "Whisper: 关闭", "btn_model": "运行模型", "btn_help": "帮助", "status_init": "请导入媒体文件开始编辑。"},
    "zh-TW": {"win_title": "影片編輯器 | 選區 · 重排 · 匯出", "header": "🎬 選擇媒體 → 指定片段/圖片 → 插入位置 → 匯出", "whisper_off": "Whisper: 關閉", "btn_model": "執行模型", "btn_help": "說明", "status_init": "請匯入媒體檔案開始編輯。"},
    "es": {"win_title": "Editor de Video", "btn_model": "Modelo", "btn_help": "Ayuda", "status_init": "Cargue archivos para comenzar."},
    "fr": {"win_title": "Éditeur Vidéo", "btn_model": "Modèle", "btn_help": "Aide", "status_init": "Chargez un média pour commencer."},
    "de": {"win_title": "Video-Editor", "btn_model": "Modell", "btn_help": "Hilfe", "status_init": "Medien laden, um zu starten."},
    "ru": {"win_title": "Видеоредактор", "btn_model": "Модель", "btn_help": "Справка", "status_init": "Загрузите медиафайл для начала."},
    "ar": {"win_title": "محرر الفيديو", "btn_model": "تشغيل النموذج", "btn_help": "مساعدة", "status_init": "قم بتحميل ملف وسائط للبدء."},
    "hi": {"win_title": "वीडियो संपादक", "btn_model": "मॉडल चलाएं", "btn_help": "सहायता", "status_init": "संपादन शुरू करने के लिए मीडिया लोड करें।"},
    "pt": {"win_title": "Editor de Vídeo", "btn_model": "Modelo", "btn_help": "Ajuda", "status_init": "Carregue a mídia para começar."},
    "id": {"win_title": "Editor Video", "btn_model": "Jalankan Model", "btn_help": "Bantuan", "status_init": "Muat media untuk mulai mengedit."},
    "vi": {"win_title": "Trình chỉnh sửa Video", "btn_model": "Chạy mô hình", "btn_help": "Trợ giúp", "status_init": "Tải tệp phương tiện để bắt đầu."},
    "it": {"win_title": "Editor Video", "btn_model": "Modello", "btn_help": "Aiuto", "status_init": "Carica un file multimediale per iniziare."},
}


def t(lang: str, key: str) -> str:
    return PACKS.get(lang, {}).get(key) or PACKS["en"].get(key) or PACKS["ko"].get(key) or key
