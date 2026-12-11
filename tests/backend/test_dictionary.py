from __future__ import annotations

from app.domain.dictionary import Entry, Matcher


def test_preserves_tags_and_ruby_and_replaces_longest_original_match_once() -> None:
    matcher = Matcher([
        Entry("short", "赤", "あか"),
        Entry("long", "赤い花", "赤バラ"),
        Entry("chain", "赤バラ", "連鎖"),
        Entry("ruby", "レッドフラワー", "置き換えない"),
    ])
    result = matcher.apply("[赤い花]<赤バラ> 赤い花、赤、赤バラ、｜赤い花《レッドフラワー》")
    assert result.text == "[赤い花]<赤バラ> 赤バラ、あか、連鎖、レッドフラワー"
    assert result.applied == {"short", "long", "chain"}


def test_match_modes_and_dictionary_priority() -> None:
    matcher = Matcher([
        Entry("disabled", "AI", "disabled", enabled=False),
        Entry("word", "AI", "エーアイ", "word_boundary"),
        Entry("lower_priority", "AI", "lower"),
        Entry("case", "voice", "ボイス", "case_insensitive"),
        Entry("exact", "GPU", "ジーピーユー"),
    ])
    result = matcher.apply("AI TRAIN AI_2 会話AI ［AI］ voice Voice vOiCe gpu GPUs")
    assert result.text == "エーアイ TRAIN AI_2 会話エーアイ ［エーアイ］ ボイス ボイス ボイス gpu ジーピーユーs"
    assert result.applied == {"word", "case", "exact"}


def test_ruby_works_with_an_empty_dictionary() -> None:
    spoken = Matcher(()).apply("|赤い花《レッドフラワー》")
    assert spoken.text == "レッドフラワー"
    assert not spoken.applied
