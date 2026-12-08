"""Application paths, known model presets, and runtime settings."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_DISPLAY_NAME = os.environ.get("GOCHAMAZEVOX_APP_NAME") or os.environ.get("IRODORI_STUDIO_APP_NAME", "GochamazeVox")
APP_VERSION = "0.8.5"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

# Built-in system character used for preset-free / unassigned synthesis
SYSTEM_UNASSIGNED_SLUG = "_unassigned"
SYSTEM_UNASSIGNED_NAME = "キャラクター指定なし"
SYSTEM_UNASSIGNED_FILENAME_TAG = "unassigned"

# Curated local/HF model presets verified on Windows + RTX 4090
KNOWN_MODEL_PRESETS: list[dict[str, Any]] = [
    {
        "id": "Aratako/Irodori-TTS-v4.1-Small",
        "label": "v4.1 Small（通常版・推奨）",
        "recommended_precision": "fp32",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 4.2,
    },
    {
        "id": "Aratako/Irodori-TTS-v4-Small",
        "label": "v4 Small（通常版）",
        "recommended_precision": "fp32",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 4.2,
    },
    {
        "id": "phasefield-audio/Irodori-TTS-v4.1-Anime",
        "label": "v4.1 Anime（通常版）",
        "recommended_precision": "fp32",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 4.2,
    },
    {
        "id": "Aratako/Irodori-TTS-v4.1-Small-Quantized/int8-weight-only",
        "label": "v4.1 Small（INT8・省メモリ）",
        "recommended_precision": "bf16",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 2.1,
    },
    {
        "id": "Aratako/Irodori-TTS-v4-Large",
        "label": "v4 Large（通常版・高品質）",
        "recommended_precision": "fp32",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 14.6,
    },
    {
        "id": "Aratako/Irodori-TTS-v4-Large-Quantized/int8-weight-only",
        "label": "v4 Large（INT8・省メモリ）",
        "recommended_precision": "bf16",
        "supports_caption": True,
        "supports_speaker": True,
        "supports_duration_predictor": True,
        "vram_estimate_gib": 5.5,
    },
]

# Style emojis officially supported by Irodori-TTS (gradio_emoji_palette.py — all 45 items)
IRODORI_STYLE_EMOJIS: list[dict[str, str]] = [
    {"emoji": "👂", "label": "囁き", "description": "耳元の音"},
    {"emoji": "😮‍💨", "label": "吐息", "description": "溜息、寝息"},
    {"emoji": "⏸️", "label": "間", "description": "沈黙"},
    {"emoji": "🤭", "label": "笑い", "description": "くすくす、含み笑い"},
    {"emoji": "🥵", "label": "喘ぎ", "description": "うめき声、唸り声"},
    {"emoji": "📢", "label": "エコー", "description": "リバーブ"},
    {"emoji": "😏", "label": "からかう", "description": "甘えるように"},
    {"emoji": "🥺", "label": "震え声", "description": "自信なさげに"},
    {"emoji": "🌬️", "label": "息切れ", "description": "荒い息遣い、呼吸音"},
    {"emoji": "😮", "label": "息をのむ", "description": "Gasp"},
    {"emoji": "👅", "label": "舐める音", "description": "咀嚼音、水音"},
    {"emoji": "💋", "label": "リップノイズ", "description": "Lip smack"},
    {"emoji": "🫶", "label": "優しく", "description": "Tenderly"},
    {"emoji": "😭", "label": "泣き声", "description": "嗚咽、悲しみ"},
    {"emoji": "😱", "label": "悲鳴", "description": "叫び、絶叫"},
    {"emoji": "😪", "label": "眠そう", "description": "気だるげに"},
    {"emoji": "😴", "label": "寝言", "description": "いびき"},
    {"emoji": "⏩", "label": "早口", "description": "一気に、急いで"},
    {"emoji": "📞", "label": "電話越し", "description": "スピーカー越し"},
    {"emoji": "🐢", "label": "ゆっくり", "description": "Slowly"},
    {"emoji": "🥤", "label": "飲み込む", "description": "唾を飲む音"},
    {"emoji": "🤧", "label": "咳・鼻", "description": "咳き込み、鼻すすり"},
    {"emoji": "😒", "label": "舌打ち", "description": "Tutting"},
    {"emoji": "😰", "label": "慌てる", "description": "動揺、緊張、どもり"},
    {"emoji": "😆", "label": "喜び", "description": "嬉しそうに"},
    {"emoji": "💥", "label": "勢いよく", "description": "力強い勢い"},
    {"emoji": "😠", "label": "怒り", "description": "不満げ、拗ねる"},
    {"emoji": "😲", "label": "驚き", "description": "感嘆"},
    {"emoji": "🥱", "label": "あくび", "description": "Yawn"},
    {"emoji": "😖", "label": "苦しげ", "description": "Agonizingly"},
    {"emoji": "😟", "label": "心配", "description": "不安そうに"},
    {"emoji": "🫣", "label": "照れ", "description": "恥ずかしそうに"},
    {"emoji": "🙄", "label": "呆れ", "description": "Exasperatedly"},
    {"emoji": "😊", "label": "楽しげ", "description": "嬉しそうに"},
    {"emoji": "😎", "label": "得意げ", "description": "自信ありげに"},
    {"emoji": "👌", "label": "相槌", "description": "頷く音"},
    {"emoji": "🙏", "label": "懇願", "description": "お願いするように"},
    {"emoji": "🥴", "label": "酔う", "description": "Drunkenly"},
    {"emoji": "🎵", "label": "鼻歌", "description": "Humming"},
    {"emoji": "🤐", "label": "口を塞ぐ", "description": "Muffled"},
    {"emoji": "😌", "label": "安堵", "description": "満足げに"},
    {"emoji": "🤔", "label": "疑問", "description": "Questioning"},
    {"emoji": "💪", "label": "力強く", "description": "力を込めて"},
    {"emoji": "👃", "label": "嗅ぐ音", "description": "匂いを嗅ぐ音"},
    {"emoji": "📖", "label": "朗読", "description": "ナレーション"},
]

# Supported filename template placeholders for Take files and Adopted Audio export
FILENAME_PLACEHOLDERS: list[dict[str, Any]] = [
    {
        "token": "{YYMMDD}",
        "label": "生成日（YYMMDD）",
        "example": "261130",
        "description": "音声の生成を実行したローカル日付の下2桁西暦＋月日（例: 2026年11月30日 → 261130）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{order}",
        "label": "並び順（4桁ゼロ埋め）",
        "example": "0001",
        "description": "プロジェクト内の現在の並び順（0001, 0002, ...）。採用音声エクスポートでの連番出力に最適です。",
        "targets": ["take", "export"],
    },
    {
        "token": "{order_num}",
        "label": "並び順（数値）",
        "example": "1",
        "description": "ゼロ埋めなしの並び順（1, 2, ...）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{line_id}",
        "label": "台本ID（固定）",
        "example": "0003",
        "description": "各セリフ固有の固定ID（external_id）。並び替えても変わらないため Take 管理に安定しています。",
        "targets": ["take", "export"],
    },
    {
        "token": "{character}",
        "label": "キャラクターID",
        "example": "speaker_a",
        "description": "キャラクターの英数字スラッグ（例: speaker_a, speaker_b, speaker_c）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{take}",
        "label": "Take番号",
        "example": "take001",
        "description": "生成ごとの連番 Take 識別子（take001, take002, ...）。Take ファイル命名規則専用です。",
        "targets": ["take"],
    },
    {
        "token": "{scene_id}",
        "label": "シーンID",
        "example": "scene01",
        "description": "セリフに設定されたシーンID（未設定時は scene）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{cut_id}",
        "label": "カットID",
        "example": "cut01",
        "description": "セリフに設定されたカットID（未設定時は cut）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{project_id}",
        "label": "プロジェクトID（先頭8文字）",
        "example": "a1b2c3d4",
        "description": "プロジェクト固有IDの先頭8文字。",
        "targets": ["take", "export"],
    },
    {
        "token": "{Speaker Inversion}",
        "label": "Speaker Inversion 使用時（_SI）",
        "example": "_SI",
        "description": "Speaker Inversion を使って生成したときだけ「_SI」を挿入します（未使用時は何も挿入されません）。直前の「_」を入れず {character}{Speaker Inversion} のように配置すると綺麗です。",
        "targets": ["take", "export"],
    },
    {
        "token": "{LoRA}",
        "label": "LoRA アダプター使用時（_LoRA）",
        "example": "_LoRA",
        "description": "LoRA アダプターを有効にして生成したときだけ「_LoRA」を挿入します（未使用・オフ時は何も挿入されません）。直前の「_」を入れず {character}{LoRA} のように配置すると綺麗です。",
        "targets": ["take", "export"],
    },
    {
        "token": "{text}",
        "label": "字幕・表示本文の先頭（既定30文字・{text:N}で文字数指定可）",
        "example": "逆にハイセンス",
        "description": "「字幕・表示本文」の先頭30文字を挿入します（ルビ記法・改行・Windows禁止文字は自動整形）。文字数を変えたい場合は {text:12} や {text:20} のように指定できます（最大60文字）。",
        "targets": ["take", "export"],
    },
    {
        "token": "{target_seconds}",
        "label": "目標音声長（秒）指定時（_3.5s 等）",
        "example": "_3.5s",
        "description": "話速モードを「目標音声長（秒）」にして生成したときだけ「_3.5s」（整数時は「_3s」）を挿入します（倍率モードや未指定時は何も挿入されません）。直前の「_」を入れず {character}{target_seconds} のように配置すると綺麗です。",
        "targets": ["take", "export"],
    },
    {
        "token": "{variant}",
        "label": "話速加工派生音声時（_speed115 等）",
        "example": "_speed115",
        "description": "採用音声が FFmpeg 話速加工の派生音声（AudioVariant）のときだけ「_speed115」等を挿入します（元の生成 Take 時は何も挿入されません）。",
        "targets": ["export"],
    },
]


def default_repo_root() -> Path:
    # backend/app/core/config.py -> repo root is main/
    return Path(__file__).resolve().parents[3]


def default_user_data_dir(repo_root: Path | None = None) -> Path:
    env_dir = os.environ.get("GOCHAMAZEVOX_DATA_DIR") or os.environ.get("IRODORI_STUDIO_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    root = repo_root or default_repo_root()
    return (root.parent / "user-data").resolve()


@dataclass
class AppPaths:
    repo_root: Path = field(default_factory=default_repo_root)
    user_data_dir: Path = field(default_factory=default_user_data_dir)

    @property
    def db_path(self) -> Path:
        return self.user_data_dir / "database" / "irodori_studio.db"

    @property
    def projects_dir(self) -> Path:
        return self.user_data_dir / "projects"

    @property
    def assets_dir(self) -> Path:
        return self.user_data_dir / "assets"

    @property
    def characters_assets_dir(self) -> Path:
        return self.assets_dir / "characters"

    @property
    def reference_audio_dir(self) -> Path:
        return self.assets_dir / "reference-audio"

    @property
    def takes_dir(self) -> Path:
        return self.user_data_dir / "outputs" / "takes"

    @property
    def variants_dir(self) -> Path:
        return self.user_data_dir / "outputs" / "variants"

    @property
    def quick_dir(self) -> Path:
        return self.user_data_dir / "outputs" / "quick"

    @property
    def cache_dir(self) -> Path:
        return self.user_data_dir / "cache"

    @property
    def previews_dir(self) -> Path:
        return self.cache_dir / "previews"

    @property
    def waveforms_dir(self) -> Path:
        return self.cache_dir / "waveforms"

    @property
    def exports_dir(self) -> Path:
        return self.user_data_dir / "exports"

    @property
    def backups_dir(self) -> Path:
        return self.user_data_dir / "backups"

    @property
    def config_dir(self) -> Path:
        return self.user_data_dir / "config"

    @property
    def logs_dir(self) -> Path:
        return self.user_data_dir / "logs"

    @property
    def worker_script_path(self) -> Path:
        return self.repo_root / "backend" / "worker" / "irodori_worker.py"

    @property
    def frontend_dist_dir(self) -> Path:
        return self.repo_root / "frontend" / "dist"

    @property
    def local_defaults_path(self) -> Path:
        return self.config_dir / "local_defaults.json"

    def ensure_directories(self) -> None:
        for d in (
            self.db_path.parent,
            self.projects_dir,
            self.characters_assets_dir,
            self.reference_audio_dir,
            self.assets_dir / "dictionaries",
            self.takes_dir,
            self.variants_dir,
            self.quick_dir,
            self.previews_dir,
            self.exports_dir,
            self.backups_dir,
            self.config_dir,
            self.logs_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


def load_local_defaults(paths: AppPaths) -> dict[str, Any]:
    """Load optional machine-local defaults stored outside Git."""
    p = paths.local_defaults_path
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def build_default_app_settings(paths: AppPaths) -> dict[str, Any]:
    local = load_local_defaults(paths)
    irodori_dir = local.get("irodori_tts_dir", "")
    irodori_python = local.get("irodori_python_path", "")
    if not irodori_dir:
        candidate = paths.repo_root.parent.parent / "Irodori-TTS"
        if candidate.is_dir():
            irodori_dir = str(candidate)
    if not irodori_python and irodori_dir:
        py_cand = Path(irodori_dir) / ".venv" / "Scripts" / "python.exe"
        if py_cand.is_file():
            irodori_python = str(py_cand)

    allowed_roots: list[str] = []
    for key in ("speaker_inversion_dir", "lora_dir"):
        val = local.get(key)
        if isinstance(val, str) and val.strip():
            allowed_roots.append(val.strip())
    for key in ("reference_audio_dirs", "character_image_dirs"):
        vals = local.get(key)
        if isinstance(vals, list):
            for v in vals:
                if isinstance(v, str) and v.strip():
                    allowed_roots.append(v.strip())

    return {
        "app_name": APP_DISPLAY_NAME,
        "engine_mode": "local_worker",  # local_worker | irodori_server
        "irodori_tts_dir": irodori_dir,
        "irodori_python_path": irodori_python,
        "irodori_server_url": "http://127.0.0.1:8088",
        "default_base_model": local.get("default_base_model", "Aratako/Irodori-TTS-v4.1-Small"),
        "default_model_precision": "fp32",
        "default_codec_device": "cuda",
        "default_model_device": "cuda",
        "default_speed": 1.0,
        "default_num_steps": 40,
        "default_cfg_scale_text": 3.0,
        "default_cfg_scale_caption": 3.0,
        "default_cfg_scale_speaker": 5.0,
        "default_cfg_guidance_mode": "independent",
        "default_t_schedule_mode": "linear",
        "default_sway_coeff": -1.0,
        "default_trim_tail": True,
        "default_speaker_uncond_mode": "mask",
        "speaker_inversion_dir": local.get("speaker_inversion_dir", ""),
        "lora_dir": local.get("lora_dir", ""),
        "reference_audio_dirs": local.get("reference_audio_dirs", []),
        "character_image_dirs": local.get("character_image_dirs", []),
        "allowed_asset_roots": allowed_roots,
        "take_filename_template": "{line_id}_{character}_{take}.wav",
        "export_filename_template": "{line_id}_{character}.wav",
        "max_concurrent_jobs": 1,
        "auto_backup_enabled": True,
        "auto_backup_retention": 10,
        "min_free_disk_mb": 500,
    }
