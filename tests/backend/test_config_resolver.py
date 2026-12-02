"""Unit tests for 6-tier config resolution, Caption modes, mutual exclusion, and staleness hash."""
from __future__ import annotations

from pathlib import Path

from app.domain.config_resolver import resolve_caption, resolve_effective_config
from app.services.dictionary_service import DictionaryRule


def test_caption_five_modes() -> None:
    assert resolve_caption(
        caption_mode="preset_only",
        preset_caption="明るい声",
        dialogue_common_caption="共通",
        dc_caption="固有",
    ) == ("明るい声", "preset")

    assert resolve_caption(
        caption_mode="preset_plus_dialogue",
        preset_caption="明るい声",
        dialogue_common_caption="ゆっくり",
        dc_caption="固有",
    ) == ("明るい声 ゆっくり", "preset+dialogue")

    assert resolve_caption(
        caption_mode="preset_plus_character_line",
        preset_caption="明るい声",
        dialogue_common_caption="",
        dc_caption="驚きながら",
    ) == ("明るい声 驚きながら", "preset+dialogue_character")

    assert resolve_caption(
        caption_mode="override",
        preset_caption="明るい声",
        dialogue_common_caption="共通",
        dc_caption="完全に上書き",
    ) == ("完全に上書き", "dialogue_character_override")

    assert resolve_caption(
        caption_mode="none",
        preset_caption="明るい声",
        dialogue_common_caption="共通",
        dc_caption="固有",
    ) == (None, "explicit_none")


def test_speed_duration_scale_and_exclusive_seconds() -> None:
    base_kwargs = dict(
        app_settings={"default_base_model": "Aratako/Irodori-TTS-v4.1-Small", "default_speed": 1.0},
        project_defaults={},
        preset={"base_model": "Aratako/Irodori-TTS-v4.1-Small", "speaker_mode": "no_ref", "default_speed": 1.0},
        dialogue={"text": "こんにちは"},
        dictionary_rules=[],
    )
    res_speed = resolve_effective_config(
        **base_kwargs,
        dialogue_character={"duration_mode": "speed", "speed": 1.25},
    )
    assert res_speed.errors == []
    assert res_speed.seconds is None
    assert abs(res_speed.duration_scale - 0.8) < 1e-5
    assert res_speed.provenance["speed"] == "dialogue_character"

    res_sec = resolve_effective_config(
        **base_kwargs,
        dialogue_character={"duration_mode": "seconds", "target_seconds": 4.5, "speed": 1.5},
    )
    assert res_sec.errors == []
    assert res_sec.seconds == 4.5
    # Must NOT double-apply duration_scale when seconds mode is active
    assert res_sec.duration_scale == 1.0


def test_missing_assets_and_lora_validation(tmp_path: Path) -> None:
    bad_lora = tmp_path / "empty_lora"
    bad_lora.mkdir()
    res = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={
            "base_model": "Aratako/Irodori-TTS-v4.1-Small",
            "speaker_mode": "ref_embed",
            "speaker_inversion_path": str(tmp_path / "missing.speaker.safetensors"),
            "lora_adapter_path": str(bad_lora),
        },
        dialogue={"text": "テスト"},
        dialogue_character={},
        dictionary_rules=[],
    )
    assert len(res.errors) == 2
    assert any("Speaker Inversion" in e for e in res.errors)
    assert any("adapter_config.json" in e for e in res.errors)


def test_staleness_hash_ignores_subtitle_only_edit() -> None:
    rule = DictionaryRule("e1", "d1", "共通", 1, "役小角", "えんのおづぬ", tier=6)
    common = dict(
        app_settings={"default_base_model": "Aratako/Irodori-TTS-v4.1-Small"},
        project_defaults={},
        preset={"base_model": "Aratako/Irodori-TTS-v4.1-Small", "speaker_mode": "no_ref", "base_caption": "穏やか"},
        dialogue_character={"tts_text": "役小角は開祖です", "apply_dictionary_to_manual_tts": True},
        dictionary_rules=[rule],
    )
    r1 = resolve_effective_config(**common, dialogue={"text": "役小角は開祖です。"})
    # Changing subtitle punctuation only (manual tts_text unchanged) -> same hash!
    r2 = resolve_effective_config(**common, dialogue={"text": "役小角は、開祖です！"})
    assert r1.resolved_tts_text == "えんのおづぬは開祖です"
    assert r1.effective_generation_hash == r2.effective_generation_hash

    # Disabling dictionary on manual tts_text -> protects manual text & changes hash
    r3 = resolve_effective_config(
        **{**common, "dialogue_character": {"tts_text": "役小角は開祖です", "apply_dictionary_to_manual_tts": False}},
        dialogue={"text": "役小角は開祖です。"},
    )
    assert r3.resolved_tts_text == "役小角は開祖です"
    assert r3.effective_generation_hash != r1.effective_generation_hash
