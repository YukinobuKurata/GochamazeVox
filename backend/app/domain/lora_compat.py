"""LoRA & Speaker Inversion vs base-model architecture compatibility (GPU-free, header-only)."""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.core.i18n import bi

ModelFamily = Literal["small", "large", "unknown"]
CompatStatus = Literal["unset", "ok", "mismatch", "unknown"]

RECOMMENDED_SMALL_MODEL = "Aratako/Irodori-TTS-v4.1-Small"
ERROR_CODE_LORA_MISMATCH = "LORA_MODEL_MISMATCH"
ERROR_CODE_SI_MISMATCH = "SI_MODEL_MISMATCH"

FAMILY_DIM: dict[str, int] = {"small": 1280, "large": 2048}
DIM_FAMILY: dict[int, ModelFamily] = {1280: "small", 2048: "large"}

# Speaker Inversion embedding dimension per model family
FAMILY_SI_DIM: dict[str, int] = {"small": 768, "large": 1280}
SI_DIM_FAMILY: dict[int, ModelFamily] = {768: "small", 1280: "large"}

FAMILY_LABEL: dict[str, str] = {
    "small": "v4.1 Small 系",
    "large": "v4 Large 系",
    "unknown": "不明",
}

FAMILY_LABEL_EN: dict[str, str] = {
    "small": "v4.1 Small family",
    "large": "v4 Large family",
    "unknown": "Unknown",
}


def family_label(family: str) -> str:
    return bi(
        FAMILY_LABEL.get(family, family),
        FAMILY_LABEL_EN.get(family, family),
    )

KNOWN_SMALL_IDS = frozenset(
    {
        "Aratako/Irodori-TTS-v4.1-Small",
        "Aratako/Irodori-TTS-v4-Small",
        "phasefield-audio/Irodori-TTS-v4.1-Anime",
        "Aratako/Irodori-TTS-v4.1-Small-Quantized/int8-weight-only",
    }
)
KNOWN_LARGE_IDS = frozenset(
    {
        "Aratako/Irodori-TTS-v4-Large",
        "Aratako/Irodori-TTS-v4-Large-Quantized/int8-weight-only",
    }
)

_MAX_SAFETENSORS_HEADER = 16 * 1024 * 1024


def infer_model_family(base_model: str | None) -> ModelFamily:
    """Classify a checkpoint id as small / large / unknown without loading weights."""
    if not base_model:
        return "unknown"
    ident = str(base_model).strip()
    if ident in KNOWN_LARGE_IDS:
        return "large"
    if ident in KNOWN_SMALL_IDS:
        return "small"
    if "v4-Large" in ident or "v4.1-Large" in ident:
        return "large"
    if "v4.1-Anime" in ident or "v4.1-Small" in ident or "v4-Small" in ident:
        return "small"
    return "unknown"


def read_safetensors_header(path: Path) -> dict[str, Any]:
    """Read the JSON header of a safetensors file without loading tensor payloads."""
    with path.open("rb") as fh:
        raw_len = fh.read(8)
        if len(raw_len) < 8:
            raise ValueError("safetensors ヘッダ長が壊れています")
        header_len = struct.unpack("<Q", raw_len)[0]
        if header_len == 0 or header_len > _MAX_SAFETENSORS_HEADER:
            raise ValueError(f"safetensors ヘッダサイズが異常です: {header_len}")
        blob = fh.read(header_len)
        if len(blob) < header_len:
            raise ValueError("safetensors ヘッダが途中で切れています")
    data = json.loads(blob)
    if not isinstance(data, dict):
        raise ValueError("safetensors ヘッダがオブジェクトではありません")
    return data


def infer_lora_dim_from_header(header: dict[str, Any]) -> int | None:
    """Return PEFT LoRA A in-features (model_dim) from a safetensors header."""
    preferred: list[int] = []
    fallback: list[int] = []
    for key, info in header.items():
        if key == "__metadata__" or not isinstance(info, dict):
            continue
        if not str(key).endswith("lora_A.weight"):
            continue
        shape = info.get("shape")
        if not isinstance(shape, list) or len(shape) < 2:
            continue
        try:
            dim = int(shape[1])
        except (TypeError, ValueError):
            continue
        if "attention.wq.lora_A" in key or "attention.wo.lora_A" in key:
            preferred.append(dim)
        else:
            fallback.append(dim)
    for dim in preferred + fallback:
        if dim in DIM_FAMILY:
            return dim
    if preferred:
        return preferred[0]
    if fallback:
        return fallback[0]
    return None


def _family_from_irodori_metadata(lora_dir: Path) -> ModelFamily:
    meta_path = lora_dir / "irodori_lora_metadata.json"
    if not meta_path.is_file():
        return "unknown"
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "unknown"
    if not isinstance(data, dict):
        return "unknown"
    base_init = data.get("base_init") if isinstance(data.get("base_init"), dict) else {}
    checkpoint = str(base_init.get("checkpoint_path") or "")
    if checkpoint:
        return infer_model_family(checkpoint)
    return "unknown"


def inspect_lora_adapter(lora_path: str | Path) -> tuple[ModelFamily, int | None]:
    """Inspect a PEFT adapter directory. Never loads GPU weights."""
    lora_dir = Path(lora_path)
    dim: int | None = None
    weights = lora_dir / "adapter_model.safetensors"
    if weights.is_file():
        try:
            dim = infer_lora_dim_from_header(read_safetensors_header(weights))
        except (OSError, ValueError, json.JSONDecodeError):
            dim = None
    if dim in DIM_FAMILY:
        return DIM_FAMILY[dim], dim
    meta_family = _family_from_irodori_metadata(lora_dir)
    if meta_family != "unknown":
        return meta_family, FAMILY_DIM.get(meta_family)
    return "unknown", dim


def inspect_speaker_inversion(si_path: str | Path) -> tuple[ModelFamily, int | None]:
    """Inspect a .speaker.safetensors file header for speaker_embedding dimension."""
    path = Path(si_path)
    if not path.is_file():
        return "unknown", None
    try:
        header = read_safetensors_header(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return "unknown", None
    info = header.get("speaker_embedding")
    if isinstance(info, dict):
        shape = info.get("shape")
        if isinstance(shape, list) and len(shape) >= 2:
            try:
                dim = int(shape[-1])
                if dim in SI_DIM_FAMILY:
                    return SI_DIM_FAMILY[dim], dim
                return "unknown", dim
            except (TypeError, ValueError):
                pass
    return "unknown", None


@dataclass(frozen=True)
class LoraCompatResult:
    status: CompatStatus
    lora_family: ModelFamily
    model_family: ModelFamily
    lora_dim: int | None
    model_dim: int | None
    error: str | None = None
    warning: str | None = None


def check_lora_model_compat(*, base_model: str | None, lora_path: str | None) -> LoraCompatResult:
    """Compare LoRA architecture against the selected base model."""
    model_family = infer_model_family(base_model)
    model_dim = FAMILY_DIM.get(model_family)
    if not lora_path or not str(lora_path).strip():
        return LoraCompatResult(
            status="unset",
            lora_family="unknown",
            model_family=model_family,
            lora_dim=None,
            model_dim=model_dim,
        )
    lora_family, lora_dim = inspect_lora_adapter(lora_path)
    if lora_family == "unknown" or model_family == "unknown":
        warning = bi(
            f"LoRA とベースモデルの系統を自動判定できませんでした"
            f"（LoRA={FAMILY_LABEL[lora_family]} / モデル={FAMILY_LABEL[model_family]}）。"
            "互換性が不明なため生成は止めませんが、サイズ不一致で失敗する可能性があります。",
            f"Could not automatically detect LoRA and base model architecture compatibility "
            f"(LoRA={FAMILY_LABEL_EN[lora_family]} / Model={FAMILY_LABEL_EN[model_family]}). "
            "Generation is not blocked, but a tensor size mismatch may occur.",
        )
        return LoraCompatResult(
            status="unknown",
            lora_family=lora_family,
            model_family=model_family,
            lora_dim=lora_dim,
            model_dim=model_dim,
            warning=warning,
        )
    if lora_family != model_family:
        error = bi(
            f"LoRA「{Path(lora_path).name}」は {FAMILY_LABEL[lora_family]}（次元 {lora_dim or FAMILY_DIM[lora_family]}）用です。"
            f"現在のベースモデルは {FAMILY_LABEL[model_family]}（次元 {model_dim or FAMILY_DIM[model_family]}）のため載せられません。"
            "ベースモデルを合わせるか、LoRA をオフにして生成してください。",
            f'LoRA "{Path(lora_path).name}" is built for {FAMILY_LABEL_EN[lora_family]} '
            f"(dim {lora_dim or FAMILY_DIM[lora_family]}). "
            f"It cannot be loaded on the current base model ({FAMILY_LABEL_EN[model_family]}, "
            f"dim {model_dim or FAMILY_DIM[model_family]}). "
            "Switch to a matching base model or disable LoRA before generating.",
        )
        return LoraCompatResult(
            status="mismatch",
            lora_family=lora_family,
            model_family=model_family,
            lora_dim=lora_dim,
            model_dim=model_dim,
            error=error,
        )
    return LoraCompatResult(
        status="ok",
        lora_family=lora_family,
        model_family=model_family,
        lora_dim=lora_dim,
        model_dim=model_dim,
    )


def check_speaker_inversion_model_compat(
    *, base_model: str | None, si_path: str | None
) -> LoraCompatResult:
    """Compare Speaker Inversion embedding dim against the selected base model."""
    model_family = infer_model_family(base_model)
    model_si_dim = FAMILY_SI_DIM.get(model_family)
    if not si_path or not str(si_path).strip():
        return LoraCompatResult(
            status="unset",
            lora_family="unknown",
            model_family=model_family,
            lora_dim=None,
            model_dim=model_si_dim,
        )
    si_family, si_dim = inspect_speaker_inversion(si_path)
    if si_family == "unknown" or model_family == "unknown":
        return LoraCompatResult(
            status="unknown",
            lora_family=si_family,
            model_family=model_family,
            lora_dim=si_dim,
            model_dim=model_si_dim,
        )
    if si_family != model_family:
        error = bi(
            f"Speaker Inversion「{Path(si_path).name}」は {FAMILY_LABEL[si_family]}（話者次元 {si_dim}）用です。"
            f"現在のベースモデルは {FAMILY_LABEL[model_family]}（話者次元 {model_si_dim}）のため使用できません。"
            "ベースモデルを合わせるか、話者指定方式を「参照音声 (単一WAV)」へ変更してください。",
            f'Speaker Inversion "{Path(si_path).name}" is built for {FAMILY_LABEL_EN[si_family]} '
            f"(speaker dim {si_dim}). "
            f"It is incompatible with the current base model ({FAMILY_LABEL_EN[model_family]}, "
            f"speaker dim {model_si_dim}). "
            "Switch to a matching base model or change speaker mode to Reference Audio (Single WAV).",
        )
        return LoraCompatResult(
            status="mismatch",
            lora_family=si_family,
            model_family=model_family,
            lora_dim=si_dim,
            model_dim=model_si_dim,
            error=error,
        )
    return LoraCompatResult(
        status="ok",
        lora_family=si_family,
        model_family=model_family,
        lora_dim=si_dim,
        model_dim=model_si_dim,
    )


def classify_generation_error(err_msg: str) -> tuple[str, str]:
    """Map a worker exception to (error_code, short user-facing message)."""
    lower = err_msg.lower()
    if "out of memory" in lower:
        return "CUDA_OOM", err_msg[:500]
    if "size mismatch" in lower and "lora" in lower:
        return (
            ERROR_CODE_LORA_MISMATCH,
            bi(
                "LoRA とベースモデルのサイズが一致しません。"
                "プリセットでベースモデルを合わせるか、LoRA をオフにしてから"
                "セリフ画面で新規生成してください（再試行は同じ条件を繰り返します）。",
                "LoRA adapter dimensions do not match the base model. "
                "Switch to a matching base model or disable LoRA in Presets, then generate a new Take "
                "(Retry repeats the previous parameters).",
            ),
        )
    if "speaker" in lower and ("size mismatch" in lower or "shape" in lower or "dim" in lower):
        return (
            ERROR_CODE_SI_MISMATCH,
            bi(
                "Speaker Inversion とベースモデルの話者次元が一致しません。"
                "ベースモデルを合わせるか、話者指定方式を参照音声へ変更してから新規生成してください。",
                "Speaker Inversion embedding dimensions do not match the base model. "
                "Switch to a matching base model or change speaker mode to Reference Audio before generating.",
            ),
        )
    return "GENERATION_FAILED", err_msg[:500]


def write_tiny_lora_adapter(
    dest: Path,
    *,
    model_dim: int = 1280,
    rank: int = 16,
    include_weights: bool = True,
) -> Path:
    """Create a minimal PEFT-like directory for tests (header-only safetensors)."""
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "adapter_config.json").write_text("{}", encoding="utf-8")
    if include_weights:
        numel = rank * model_dim
        header = {
            "base_model.model.blocks.0.attention.wq.lora_A.weight": {
                "dtype": "F32",
                "shape": [rank, model_dim],
                "data_offsets": [0, numel * 4],
            }
        }
        header_bytes = json.dumps(header, separators=(",", ":")).encode("utf-8")
        payload = struct.pack("<Q", len(header_bytes)) + header_bytes + (b"\x00" * (numel * 4))
        (dest / "adapter_model.safetensors").write_bytes(payload)
    return dest


def write_tiny_speaker_inversion(dest: Path, *, speaker_dim: int = 768, tokens: int = 16) -> Path:
    """Create a minimal .speaker.safetensors file for tests."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    numel = tokens * speaker_dim
    header = {
        "speaker_embedding": {
            "dtype": "F32",
            "shape": [tokens, speaker_dim],
            "data_offsets": [0, numel * 4],
        }
    }
    header_bytes = json.dumps(header, separators=(",", ":")).encode("utf-8")
    payload = struct.pack("<Q", len(header_bytes)) + header_bytes + (b"\x00" * (numel * 4))
    dest.write_bytes(payload)
    return dest
