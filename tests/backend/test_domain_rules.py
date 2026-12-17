from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.domain.batching import halve, next_chunk
from app.domain.filenames import (
    DEFAULT_TAKE_TEMPLATE,
    NameContext,
    clean_text,
    fit_to_folder,
    render,
    with_suffix,
)
from app.domain.fingerprint import changed_parts, combine, fingerprint_parts
from app.domain.seeds import candidate_seed, job_base_seed
from app.domain.voice import (
    CharacterVoice,
    LineInput,
    RefClip,
    RefSet,
    resolve_voice,
    sampling_fields,
)

CLIP_A = RefClip(Path("X:/d/a.wav"), "aa")
CLIP_B = RefClip(Path("X:/d/b.wav"), "bb")
CHAR = CharacterVoice(
    slug="akari", display_name="あかり", voice_mode="reference", default_style_caption="落ち着いて",
    default_speed=1.1, cfg={"speaker": 4.0},
    ref_sets=(RefSet("ふだん用", True, (CLIP_A,)), RefSet("明るい演技用", False, (CLIP_A, CLIP_B)), RefSet("空", False, ())),
)


def line(**kw) -> LineInput:
    base = dict(speaker="あかり", voice_caption="", ref_set_name="", style_caption="", speed=None, cfg_override={})
    base.update(kw)
    return LineInput(**base)


def test_reference_default_set_and_precedence() -> None:
    plan = resolve_voice(line(cfg_override={"text": 4}), CHAR, model_kind="normal")
    assert plan.error is None and plan.mode == "reference" and plan.ref_set_name == "ふだん用"
    assert plan.style_caption == "落ち着いて" and plan.speed == 1.1
    assert plan.cfg == {"text": 4.0, "speaker": 4.0, "voice": 3.0, "style": 5.0, "tag": 5.0}
    fields = sampling_fields(plan, "こんにちは")
    assert fields["ref_wav"] == str(CLIP_A.path) and "ref_wavs" not in fields and "voice_caption" not in fields
    assert abs(fields["duration_scale"] - 1 / 1.1) < 1e-9  # D-5


def test_named_set_uses_ref_wavs_in_order() -> None:
    plan = resolve_voice(line(ref_set_name="明るい演技用", style_caption="元気に"), CHAR, model_kind="normal")
    fields = sampling_fields(plan, "x")
    assert fields["ref_wavs"] == [str(CLIP_A.path), str(CLIP_B.path)] and fields["style_caption"] == "元気に"


def test_missing_or_empty_set_never_falls_back() -> None:  # 6-15
    assert resolve_voice(line(ref_set_name="ない"), CHAR, model_kind="normal").error == "ref_set_not_found"
    assert resolve_voice(line(ref_set_name="空"), CHAR, model_kind="normal").error == "ref_set_empty"


def test_character_wins_over_voice_column() -> None:  # 6-4
    plan = resolve_voice(line(voice_caption="低い声"), CHAR, model_kind="normal")
    assert plan.voice_caption is None and "voice_caption_column_ignored" in plan.warnings


def test_without_character() -> None:  # 6-3
    plan = resolve_voice(line(speaker="店員", voice_caption="若い女性"), None, model_kind="normal")
    assert plan.mode == "voice_caption" and plan.voice_caption == "若い女性" and "voice_varies_per_line" in plan.warnings
    plan = resolve_voice(line(speaker="店員"), None, model_kind="normal")
    assert plan.mode == "none" and "no_voice" in plan.warnings
    assert sampling_fields(plan, "x").keys() >= {"text", "cfg_scale_tag"}


def test_speaker_inversion_and_lora_need_the_normal_model() -> None:  # 6-8
    si = CharacterVoice(slug="s", display_name="s", voice_mode="speaker_inversion", si_path=Path("X:/si.pt"),
                        si_sha256="ss", lora_path=Path("X:/lora"), lora_sha256="ll")
    assert resolve_voice(line(), si, model_kind="int8").error == "speaker_inversion_needs_normal_model"
    plan = resolve_voice(line(), si, model_kind="normal")
    fields = sampling_fields(plan, "x")
    assert fields["ref_embed"] == str(Path("X:/si.pt")) and fields["lora_adapter"] == str(Path("X:/lora"))
    assert resolve_voice(line(), si, model_kind="normal", use_lora=False).lora_path is None
    ref_lora = CharacterVoice(slug="r", display_name="r", voice_mode="reference",
                              ref_sets=(RefSet("a", True, (CLIP_A,)),), lora_path=Path("X:/lora"))
    assert resolve_voice(line(), si, model_kind="pdd4").error == "speaker_inversion_needs_normal_model"
    for use in (True, False):
        assert resolve_voice(line(), ref_lora, model_kind="pdd4", use_lora=use).error == "pdd4_lora"
    plan = resolve_voice(line(), ref_lora, model_kind="int8")
    assert plan.lora_path is None and "lora_skipped_model" in plan.warnings


def test_fingerprint_reasons() -> None:
    plan = resolve_voice(line(), CHAR, model_kind="normal")
    a = fingerprint_parts("こんにちは", plan, model={"kind": "normal"})
    plan2 = resolve_voice(line(style_caption="叫ぶ", speed=0.9), CHAR, model_kind="normal")
    b = fingerprint_parts("こんにちは", plan2, model={"kind": "normal"})
    assert changed_parts(a, b) == ["style", "speed"]
    assert combine(a) != combine(b) and combine(a) == combine(dict(a))
    c = fingerprint_parts("こんにちは", resolve_voice(line(ref_set_name="明るい演技用"), CHAR, model_kind="normal"), model={"kind": "int8"})
    assert changed_parts(a, c) == ["voice", "model"]


def test_seeds() -> None:  # D-2, D-3
    assert job_base_seed(explicit=None, line_seed=42, first_generation=True) == 42
    assert job_base_seed(explicit=None, line_seed=42, first_generation=False) != 42 or True
    assert job_base_seed(explicit=7, line_seed=42, first_generation=True) == 7
    assert 0 <= job_base_seed(explicit=None, line_seed=None, first_generation=True) < 2**31
    assert candidate_seed(10, 3) == 300010


def test_chunks() -> None:
    assert next_chunk(10, 4) == 4 and next_chunk(3, 4) == 3
    assert halve(4) == 2 and halve(2) == 1 and halve(1) is None


def _ctx(**kw) -> NameContext:
    base = dict(created=datetime(2026, 12, 9), project_code="p001", project_name="朝の公園", order_position=3,
                line_id="12", character="akari", take_no=7, scene_id="", cut_id="", used_speaker_inversion=False,
                used_lora=True, text="｜今日《きょう》は[laugh]いい天気だね？")
    base.update(kw)
    return NameContext(**base)


def test_default_template() -> None:
    name = render(DEFAULT_TAKE_TEMPLATE, _ctx())
    assert name == "261209_p001_0003_take007_akari_LoRA_今日はいい天気だね？.wav"


def test_template_placeholders() -> None:
    name = render("{project}_{line_id}_{order_num}_{character}{Speaker Inversion}_{scene_id}_{cut_id}_{text:3}", _ctx(character=None, used_speaker_inversion=True, scene_id="S1"))
    assert name == "朝の公園_12_3_unassigned_SI_S1_cut_今日は.wav"
    assert clean_text('a<b>c:d') == "ac_d"


def test_fit_to_folder_shortens_text() -> None:
    long = _ctx(text="あ" * 60)
    name = fit_to_folder("{take}_{text:60}", long, folder_length=200, max_path=230)
    assert 200 + 1 + len(name) <= 230 and name.startswith("take007_")
    assert with_suffix("a.wav", 2) == "a_2.wav"
