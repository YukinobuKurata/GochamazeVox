**English** | [日本語](ja/DICTIONARY.md)

# User Dictionary & Reading Control Specification

This document specifies GochamazeVox's engine-independent user dictionary engine, inline ruby notation, 6-tier priority resolution, and dictionary impact diff detection.

---

## 1. Core Principles (Protecting Original & Subtitle Text)

- Dictionary replacements apply **only to `resolved_tts_text`** sent to the TTS engine; `original_text` and subtitle/display `text` are never modified.
- Each Take's immutable snapshot (`audio_takes.snapshot_json`) records the exact `resolved_tts_text` and applied entries at generation time.

---

## 2. Replacement Algorithm (Deterministic, Longest-Match, Non-Chaining)

1. **Inline Ruby Resolution (Tier 0 — Highest Priority)**
   - Supported syntax: `|親文字《ルビ》`, `｜親文字《ルビ》`, `漢字《かんじ》`
   - TTS speaks only the ruby reading; subtitle export (`strip_ruby_to_subtitle`) outputs only the clean base text.
   - Resolved ruby spans are protected from subsequent dictionary replacement (non-chaining).
2. **Emoji & ZWJ Protection**
   - All 45 official Irodori-TTS style emojis (including ZWJ sequences like `😮‍💨`) and control tokens are tokenized and protected.
3. **Single-Pass Longest-Match Non-Chaining Replacement**
   - At the same start offset, candidates are selected deterministically by **higher priority tier → longer surface string → dictionary priority → entry priority**.
   - Replacement outputs are never re-scanned, preventing infinite loops and unintended double replacements.
4. **Match Types (`match_type`)**
   - `exact`: exact substring match (default for Japanese terms)
   - `word_boundary`: English word boundary match (prevents `AI` from matching inside `MAIL`)
   - `case_insensitive`: case-insensitive match

---

## 3. Strict 6-Tier Priority & Scope

Applied from highest to lowest priority:

| Tier | Scope | Applies To |
|---:|---|---|
| 0 | **Inline Ruby** (`|surface《reading》`) | Single dialogue line (non-chaining) |
| 1 | **Per-Assignment Override** (`reading_overrides` / `dialogue_character`) | One dialogue × one character |
| 2 | **Per-Dialogue Override** (`reading_overrides` / `dialogue`) | All characters on one dialogue |
| 3 | **Project Dictionary** (`scope = project`) | Assigned projects only |
| 4 | **Character Dictionary** (`scope = character`) | Assigned presets only |
| 5 | **Domain Dictionary** (`scope = domain`) | Assigned projects / presets only |
| 6 | **Global Dictionary** (`scope = global`) | Always applied across all projects |

- **Per-Entry Exclusion (`override_type = exclude_entry`)**: Exclude a specific global/domain entry on one dialogue × character in 1 click.
- **Manual `tts_text` Control**: `apply_dictionary_to_manual_tts` controls whether dictionaries also run on manual TTS text.
- **Conflict & Duplicate Detection**: `GET /api/v1/dictionaries/conflicts` surfaces conflicting readings and duplicate entries.

---

## 4. Dictionary Impact Diff Detection

- After editing dictionary entries, `POST /api/v1/dictionaries/impact-scan` compares each generated Take's immutable `resolved_tts_text` against the newly resolved text.
- Only Takes whose **actual spoken text changed** receive `dictionary_changed` (notes edits or unused terms do not cause false positives).
- From the impact modal, choose either **Regenerate Affected Takes** or **Acknowledge & Keep Current** (`staleness_ack_json`).

---

## 5. Import/Export & Quick Fix From Audition

- **Formats**: JSON (single/all), CSV (UTF-8 / BOM / CP932), TSV copy-paste, and read-only Google Sheets.
- **Quick Fix & Retake**: While auditioning, open **Fix Reading & Retake** to register a pronunciation fix with live preview and immediately queue a retake.
