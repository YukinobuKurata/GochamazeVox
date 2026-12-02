"""Unit tests for LoRA / Speaker Inversion compatibility and UTF-8 worker IPC safety."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from app.domain.config_resolver import resolve_effective_config
from app.domain.lora_compat import (
    ERROR_CODE_LORA_MISMATCH,
    ERROR_CODE_SI_MISMATCH,
    check_lora_model_compat,
    check_speaker_inversion_model_compat,
    classify_generation_error,
    write_tiny_lora_adapter,
    write_tiny_speaker_inversion,
)


def test_small_lora_matches_small_model(tmp_path: Path) -> None:
    lora = write_tiny_lora_adapter(tmp_path / "small_lora", model_dim=1280)
    res = check_lora_model_compat(
        base_model="Aratako/Irodori-TTS-v4.1-Small",
        lora_path=str(lora),
    )
    assert res.status == "ok"
    assert res.lora_family == "small"
    assert res.error is None


def test_small_lora_mismatches_large_model(tmp_path: Path) -> None:
    lora = write_tiny_lora_adapter(tmp_path / "small_lora", model_dim=1280)
    res = check_lora_model_compat(
        base_model="Aratako/Irodori-TTS-v4-Large",
        lora_path=str(lora),
    )
    assert res.status == "mismatch"
    assert res.error is not None
    assert "1280" in res.error
    assert "2048" in res.error
    assert "載せられません" in res.error


def test_small_si_mismatches_large_model(tmp_path: Path) -> None:
    si = write_tiny_speaker_inversion(tmp_path / "speaker_a.speaker.safetensors", speaker_dim=768)
    ok = check_speaker_inversion_model_compat(
        base_model="Aratako/Irodori-TTS-v4.1-Small",
        si_path=str(si),
    )
    assert ok.status == "ok"

    bad = check_speaker_inversion_model_compat(
        base_model="Aratako/Irodori-TTS-v4-Large",
        si_path=str(si),
    )
    assert bad.status == "mismatch"
    assert bad.error is not None
    assert "768" in bad.error and "1280" in bad.error


def test_unknown_model_is_warning_not_error(tmp_path: Path) -> None:
    lora = write_tiny_lora_adapter(tmp_path / "small_lora", model_dim=1280)
    res = check_lora_model_compat(base_model="local/mystery-ckpt", lora_path=str(lora))
    assert res.status == "unknown"
    assert res.error is None
    assert res.warning is not None


def test_classify_peft_size_mismatch() -> None:
    raw = (
        "RuntimeError: Error(s) in loading state_dict for PeftModel:\n"
        "\tsize mismatch for base_model.model.blocks.0.attention.wq.lora_A.weight"
    )
    code, msg = classify_generation_error(raw)
    assert code == ERROR_CODE_LORA_MISMATCH
    assert "再試行" in msg


def test_resolver_disables_lora_and_allows_job_override(tmp_path: Path) -> None:
    lora = write_tiny_lora_adapter(tmp_path / "small_lora", model_dim=1280)
    si = write_tiny_speaker_inversion(tmp_path / "speaker_a.speaker.safetensors", speaker_dim=768)
    wav = tmp_path / "ref.wav"
    wav.write_bytes(b"RIFF")

    # 1. lora_enabled=False keeps path configured but passes None to engine -> no mismatch error
    res_off = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={
            "base_model": "Aratako/Irodori-TTS-v4-Large",
            "speaker_mode": "ref_wav",
            "ref_audio_paths": [str(wav)],
            "lora_adapter_path": str(lora),
            "lora_enabled": False,
        },
        dialogue={"text": "こんにちは"},
        dialogue_character={},
        dictionary_rules=[],
    )
    assert res_off.errors == []
    assert res_off.lora_adapter is None
    assert res_off.lora_enabled is False
    assert res_off.lora_adapter_configured == str(lora)

    # 2. lora_enabled=True with Large + Small LoRA -> blocked with LORA_MODEL_MISMATCH
    res_bad = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={
            "base_model": "Aratako/Irodori-TTS-v4-Large",
            "speaker_mode": "ref_wav",
            "ref_audio_paths": [str(wav)],
            "lora_adapter_path": str(lora),
            "lora_enabled": True,
        },
        dialogue={"text": "こんにちは"},
        dialogue_character={},
        dictionary_rules=[],
    )
    assert ERROR_CODE_LORA_MISMATCH in res_bad.error_codes

    # 3. Job override lora_enabled=False skips mismatch without mutating preset
    res_once = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={
            "base_model": "Aratako/Irodori-TTS-v4-Large",
            "speaker_mode": "ref_wav",
            "ref_audio_paths": [str(wav)],
            "lora_adapter_path": str(lora),
            "lora_enabled": True,
        },
        dialogue={"text": "こんにちは"},
        dialogue_character={},
        dictionary_rules=[],
        job_overrides={"lora_enabled": False},
    )
    assert res_once.errors == []
    assert res_once.lora_adapter is None
    assert res_once.provenance["lora_adapter"] == "job_override"

    # 4. SI mode with Small SI on Large model -> blocked with SI_MODEL_MISMATCH
    res_si_bad = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={
            "base_model": "Aratako/Irodori-TTS-v4-Large",
            "speaker_mode": "ref_embed",
            "speaker_inversion_path": str(si),
            "lora_enabled": False,
        },
        dialogue={"text": "こんにちは"},
        dialogue_character={},
        dictionary_rules=[],
    )
    assert ERROR_CODE_SI_MISMATCH in res_si_bad.error_codes


def test_ascii_escaped_json_pipe_survives_cp932_locale() -> None:
    """Regression test: ensure_ascii=True + -X utf8 prevents CP932 lone-surrogate corruption."""
    sample = "一年通して枯れない、神様が宿る木とも言われてるんだね"
    env = os.environ.copy()
    env.pop("PYTHONUTF8", None)
    env.pop("PYTHONIOENCODING", None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    wire = json.dumps({"text": sample}, ensure_ascii=True, separators=(",", ":")) + "\n"
    proc = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-c",
            "import sys, json; d = json.loads(sys.stdin.readline()); "
            "assert d['text'].encode('utf-8'); "
            "sys.stdout.write(json.dumps(d, ensure_ascii=True) + '\\n')",
        ],
        input=wire,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    parsed = json.loads(proc.stdout)
    assert parsed["text"] == sample
