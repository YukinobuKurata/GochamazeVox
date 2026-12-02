"""Unit tests for TTS-independent user dictionary text replacement."""
from __future__ import annotations

from app.services.dictionary_service import (
    DictionaryRule,
    apply_dictionary_rules,
    resolve_ruby_to_tts,
    strip_ruby_to_subtitle,
)


def _rule(
    entry_id: str,
    surface: str,
    reading: str,
    *,
    tier: int = 6,
    priority: int = 100,
    match_type: str = "exact",
    dict_id: str = "d1",
    dict_name: str = "共通辞書",
) -> DictionaryRule:
    return DictionaryRule(
        entry_id=entry_id,
        dictionary_id=dict_id,
        dictionary_name=dict_name,
        dictionary_version=1,
        surface=surface,
        reading=reading,
        tier=tier,
        priority=priority,
        match_type=match_type,
    )


def test_longest_match_and_non_chaining() -> None:
    rules = [
        _rule("e1", "神", "かみ"),
        _rule("e2", "神社", "じんじゃ"),
        _rule("e3", "神社本庁", "じんじゃほんちょう"),
        # Would cause unintended chaining if engine re-processed output
        _rule("e4", "じんじゃ", "チェーン誤変換"),
    ]
    res = apply_dictionary_rules("神社本庁と神社と神", rules)
    assert res.resolved_text == "じんじゃほんちょうとじんじゃとかみ"
    assert res.source_text == "神社本庁と神社と神"
    assert [a.entry_id for a in res.applied] == ["e3", "e2", "e1"]


def test_tier_precedence_and_conflict_detection() -> None:
    # Same surface across tiers: tier 1 (dialogue_character override) beats tier 6 (global)
    rules = [
        _rule("g1", "上手", "じょうず", tier=6, dict_id="global", dict_name="共通辞書"),
        _rule("o1", "上手", "かみて", tier=1, dict_id="override", dict_name="個別指定"),
    ]
    res = apply_dictionary_rules("上手から登場する", rules)
    assert res.resolved_text == "かみてから登場する"
    assert res.conflicts == []

    # Same surface, same tier, same priority -> conflict detected
    conflict_rules = [
        _rule("a1", "日本橋", "にほんばし", tier=5, priority=100, dict_id="dA", dict_name="東京"),
        _rule("b1", "日本橋", "にっぽんばし", tier=5, priority=100, dict_id="dB", dict_name="大阪"),
    ]
    res2 = apply_dictionary_rules("日本橋へ行く", conflict_rules)
    assert len(res2.conflicts) == 1
    assert res2.conflicts[0].surface == "日本橋"


def test_word_boundary_and_emoji_preservation() -> None:
    rules = [
        _rule("e_ai", "AI", "エーアイ", match_type="word_boundary"),
        _rule("e_lora", "LoRA", "ローラ", match_type="word_boundary"),
        _rule("e_en", "役小角", "えんのおづぬ"),
    ]
    text = "😮‍💨 MAINのAIとLoRAで役小角を解説！\n⏸️ 次の話題へ📖"
    res = apply_dictionary_rules(text, rules)
    assert res.resolved_text == "😮‍💨 MAINのエーアイとローラでえんのおづぬを解説！\n⏸️ 次の話題へ📖"


def test_excluded_entry_and_disabled_dictionary() -> None:
    rules = [_rule("e1", "修験道", "しゅげんどう")]
    res_excl = apply_dictionary_rules("修験道", rules, excluded_entry_ids={"e1"})
    assert res_excl.resolved_text == "修験道"

    res_off = apply_dictionary_rules("修験道", rules, enabled=False)
    assert res_off.resolved_text == "修験道"


def test_inline_ruby_resolution_precedence_and_dictionary_coexistence() -> None:
    rules = [
        _rule("e1", "赤い花", "あかいはな"),
        _rule("e2", "レッドフラワー", "チェーン誤変換"),
        _rule("e3", "役小角", "えんのおづぬ"),
        _rule("e4", "大仏殿", "だいぶつでん"),
    ]
    text = "今日は|赤い花《レッドフラワー》と｜青い空《ブルースカイ》と役小角と漢字《かんじ》と《引用》です。"
    res = apply_dictionary_rules(text, rules)
    assert (
        res.resolved_text
        == "今日はレッドフラワーとブルースカイとえんのおづぬとかんじと《引用》です。"
    )
    assert strip_ruby_to_subtitle(text) == "今日は赤い花と青い空と役小角と漢字と《引用》です。"
    assert (
        resolve_ruby_to_tts("|赤い花《レッドフラワー》が咲いた")
        == "レッドフラワーが咲いた"
    )

    # Inline ruby still resolves even when user dictionary is disabled or empty
    res_no_dict = apply_dictionary_rules("|赤い花《レッドフラワー》と役小角", rules, enabled=False)
    assert res_no_dict.resolved_text == "レッドフラワーと役小角"
    res_empty_rules = apply_dictionary_rules("|赤い花《レッドフラワー》", [])
    assert res_empty_rules.resolved_text == "レッドフラワー"
