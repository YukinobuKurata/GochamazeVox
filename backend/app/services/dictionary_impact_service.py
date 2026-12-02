"""Dictionary change impact analysis and staleness synchronization (Phase 3C).

Design invariants (Requirements 17.12, 22.1, 22.2, 22.5):
- Never flags unchanged lines merely because a dictionary's version incremented,
  notes were edited, or an unused term changed.
- Compares the newly resolved TTS text against the immutable snapshot of the
  assignment's baseline Take (adopted Take — or source Take if a Variant is adopted —
  falling back to the latest Take).
- Supports persisting user acknowledgement (`staleness_ack_json`) keyed by the SHA-256
  hash of the new resolved text so the user can consciously keep an adopted Take while
  still being alerted if a *subsequent* dictionary change alters the text again.
- Uses bulk loading (no N+1 SQLite queries) so 1,000+ assignments scan in milliseconds.
"""
from __future__ import annotations

import hashlib
from typing import Any

from app.db.database import dumps_json, loads_json, utc_now_iso
from app.services.dictionary_service import (
    SCOPE_TO_TIER,
    DictionaryRule,
    apply_dictionary_rules,
)
from app.services.repository import StudioRepository

FLAG_DICTIONARY_CHANGED = "dictionary_changed"


def _sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _extract_causing_entries(
    before_applied: list[dict[str, Any]],
    after_applied: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Diff applied replacement entries between baseline Take snapshot and current rules."""
    before_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in before_applied:
        if not isinstance(item, dict):
            continue
        k = (
            str(item.get("surface") or ""),
            str(item.get("reading") or ""),
            str(item.get("dictionary_name") or ""),
        )
        before_map[k] = item

    after_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in after_applied:
        if not isinstance(item, dict):
            continue
        k = (
            str(item.get("surface") or ""),
            str(item.get("reading") or ""),
            str(item.get("dictionary_name") or ""),
        )
        after_map[k] = item

    causes: list[dict[str, Any]] = []
    seen_surfaces: set[str] = set()

    # Added or changed entries
    for k in after_map:
        if k not in before_map:
            surf = k[0]
            prev_same_surf = next((b for bk, b in before_map.items() if bk[0] == surf), None)
            causes.append(
                {
                    "change_type": "updated" if prev_same_surf else "added",
                    "surface": surf,
                    "before_reading": str(prev_same_surf.get("reading") or "") if prev_same_surf else "",
                    "after_reading": k[1],
                    "dictionary_name": k[2],
                }
            )
            seen_surfaces.add(surf)

    # Removed entries
    for k in before_map:
        if k not in after_map and k[0] not in seen_surfaces:
            causes.append(
                {
                    "change_type": "removed",
                    "surface": k[0],
                    "before_reading": k[1],
                    "after_reading": "",
                    "dictionary_name": k[2],
                }
            )

    return causes


def scan_dictionary_impact(
    repo: StudioRepository,
    *,
    project_id: str | None = None,
    sync_flags: bool = True,
    include_acknowledged: bool = True,
) -> dict[str, Any]:
    """Scan generated assignments for actual resolved_tts_text changes caused by dictionary state."""
    with repo.db.readonly() as conn:
        # 1. Load projects
        if project_id:
            proj_rows = conn.execute(
                "SELECT id, name FROM projects WHERE id = ?", (project_id,)
            ).fetchall()
        else:
            proj_rows = conn.execute(
                "SELECT id, name FROM projects WHERE archived = 0"
            ).fetchall()
        proj_names = {r["id"]: r["name"] for r in proj_rows}
        if not proj_names:
            return {
                "scanned_count": 0,
                "affected_count": 0,
                "unacknowledged_count": 0,
                "acknowledged_count": 0,
                "affected_projects": [],
                "affected_characters": [],
                "items": [],
            }

        # 2. Load candidate assignments that have at least 1 Take
        ph = ",".join("?" for _ in proj_names)
        dc_rows = conn.execute(
            f"""
            SELECT dc.id AS dc_id, dc.dialogue_id, dc.character_id, dc.preset_id,
                   dc.tts_text AS dc_tts_text, dc.dictionary_enabled, dc.apply_dictionary_to_manual_tts,
                   dc.selected_audio_type, dc.selected_audio_id,
                   dc.staleness_flags_json, dc.staleness_ack_json,
                   d.project_id, d.external_id, d.text AS dlg_text, d.tts_text AS dlg_tts_text,
                   d.sort_order,
                   c.name AS character_name, c.slug AS character_slug,
                   (SELECT COUNT(*) FROM audio_takes t WHERE t.dialogue_character_id = dc.id) AS take_count
            FROM dialogue_characters dc
            JOIN dialogues d ON d.id = dc.dialogue_id
            JOIN characters c ON c.id = dc.character_id
            WHERE d.project_id IN ({ph})
              AND EXISTS (SELECT 1 FROM audio_takes t WHERE t.dialogue_character_id = dc.id)
            ORDER BY d.project_id ASC, d.sort_order ASC, c.sort_order ASC, c.name ASC
            """,
            list(proj_names.keys()),
        ).fetchall()

        if not dc_rows:
            return {
                "scanned_count": 0,
                "affected_count": 0,
                "unacknowledged_count": 0,
                "acknowledged_count": 0,
                "affected_projects": [],
                "affected_characters": [],
                "items": [],
            }

        # Precompute dialogue order_index per project
        dlg_order_map: dict[str, int] = {}
        for pid in proj_names:
            d_ord_rows = conn.execute(
                "SELECT id FROM dialogues WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (pid,),
            ).fetchall()
            for idx, dr in enumerate(d_ord_rows, start=1):
                dlg_order_map[dr["id"]] = idx

        # Default presets per character (for assignments where preset_id is NULL)
        default_preset_by_char: dict[str, str] = {}
        preset_dict_ids_map: dict[str, list[str]] = {}
        for pr in conn.execute(
            "SELECT id, character_id, is_default, dictionary_ids_json FROM character_presets WHERE archived = 0 ORDER BY is_default DESC, created_at ASC"
        ).fetchall():
            preset_dict_ids_map[pr["id"]] = loads_json(pr["dictionary_ids_json"], [])
            if pr["character_id"] not in default_preset_by_char:
                default_preset_by_char[pr["character_id"]] = pr["id"]

        # Load all enabled dictionaries, entries, assignments, and overrides in bulk
        dict_rows = conn.execute(
            "SELECT * FROM dictionaries WHERE enabled = 1 AND archived = 0 ORDER BY priority ASC"
        ).fetchall()
        dicts_by_id = {r["id"]: r for r in dict_rows}
        global_dict_ids = [r["id"] for r in dict_rows if r["scope"] == "global"]

        entries_by_dict: dict[str, list[Any]] = {}
        for er in conn.execute("SELECT * FROM dictionary_entries WHERE enabled = 1").fetchall():
            entries_by_dict.setdefault(er["dictionary_id"], []).append(er)

        assigns_by_target: dict[tuple[str, str], list[tuple[str, int]]] = {}
        for ar in conn.execute(
            "SELECT dictionary_id, target_type, target_id, priority FROM dictionary_assignments WHERE enabled = 1"
        ).fetchall():
            assigns_by_target.setdefault((ar["target_type"], ar["target_id"]), []).append(
                (ar["dictionary_id"], int(ar["priority"]))
            )

        overrides_by_target: dict[tuple[str, str], list[Any]] = {}
        for ov in conn.execute("SELECT * FROM reading_overrides WHERE enabled = 1").fetchall():
            overrides_by_target.setdefault((ov["target_type"], ov["target_id"]), []).append(ov)

        # Load variants (to resolve source_take_id when adopted audio is a variant) and takes
        dc_ids = [r["dc_id"] for r in dc_rows]
        dc_ph = ",".join("?" for _ in dc_ids)
        variant_to_take: dict[str, str] = {
            vr["id"]: vr["source_take_id"]
            for vr in conn.execute(
                f"SELECT id, source_take_id FROM audio_variants WHERE dialogue_character_id IN ({dc_ph})",
                dc_ids,
            ).fetchall()
        }
        takes_by_id: dict[str, Any] = {}
        latest_take_by_dc: dict[str, Any] = {}
        for tr in conn.execute(
            f"SELECT id, dialogue_character_id, take_number, snapshot_json FROM audio_takes WHERE dialogue_character_id IN ({dc_ph}) ORDER BY take_number DESC",
            dc_ids,
        ).fetchall():
            takes_by_id[tr["id"]] = tr
            if tr["dialogue_character_id"] not in latest_take_by_dc:
                latest_take_by_dc[tr["dialogue_character_id"]] = tr

    # Cache base rules (Tiers 3..6) per (project_id, preset_id)
    base_rules_cache: dict[tuple[str, str | None], list[DictionaryRule]] = {}

    def _get_base_rules(pid: str, pr_id: str | None) -> list[DictionaryRule]:
        cache_key = (pid, pr_id)
        if cache_key in base_rules_cache:
            return base_rules_cache[cache_key]

        active_dicts: dict[str, tuple[int, int]] = {}

        def _reg(did: str, tier: int, dprio: int) -> None:
            if did not in dicts_by_id:
                return
            prev = active_dicts.get(did)
            if prev is None or (tier, dprio) < prev:
                active_dicts[did] = (tier, dprio)

        for did in global_dict_ids:
            _reg(did, SCOPE_TO_TIER["global"], int(dicts_by_id[did]["priority"]))

        for did, prio in assigns_by_target.get(("project", pid), []):
            d = dicts_by_id.get(did)
            if d is not None and d["scope"] in {"project", "domain"}:
                _reg(did, SCOPE_TO_TIER[d["scope"]], prio)

        if pr_id:
            assigned_pr: set[str] = set()
            for did, prio in assigns_by_target.get(("preset", pr_id), []):
                d = dicts_by_id.get(did)
                if d is not None and d["scope"] in {"character", "domain"}:
                    assigned_pr.add(did)
                    _reg(did, SCOPE_TO_TIER[d["scope"]], prio)
            for did in preset_dict_ids_map.get(pr_id, []):
                if did in assigned_pr:
                    continue
                d = dicts_by_id.get(did)
                if d is not None and d["scope"] in {"character", "domain"}:
                    _reg(did, SCOPE_TO_TIER[d["scope"]], int(d["priority"]))

        built: list[DictionaryRule] = []
        for did, (tier, dprio) in active_dicts.items():
            d = dicts_by_id[did]
            for e in entries_by_dict.get(did, []):
                built.append(
                    DictionaryRule(
                        entry_id=e["id"],
                        dictionary_id=did,
                        dictionary_name=d["name"],
                        dictionary_version=int(d["version"]),
                        surface=e["surface"],
                        reading=e["reading"],
                        tier=tier,
                        priority=int(e["priority"]),
                        match_type=e["match_type"],
                        dict_priority=dprio,
                    )
                )
        base_rules_cache[cache_key] = built
        return built

    items: list[dict[str, Any]] = []
    flag_updates: list[tuple[str, str]] = []  # (new_flags_json, dc_id)
    proj_counts: dict[str, dict[str, Any]] = {}
    char_counts: dict[str, dict[str, Any]] = {}
    unacknowledged_count = 0
    acknowledged_count = 0

    for row in dc_rows:
        dc_id = row["dc_id"]
        pid = row["project_id"]
        pr_id = row["preset_id"] or default_preset_by_char.get(row["character_id"])

        # Determine baseline Take (adopted Take or source Take of adopted Variant, else latest Take)
        sel_id = row["selected_audio_id"]
        sel_type = row["selected_audio_type"] or "take"
        has_adopted = bool(sel_id)
        baseline_take = None
        if sel_id:
            if sel_type == "variant":
                src_tid = variant_to_take.get(sel_id)
                baseline_take = takes_by_id.get(src_tid) if src_tid else None
            else:
                baseline_take = takes_by_id.get(sel_id)
        if baseline_take is None:
            baseline_take = latest_take_by_dc.get(dc_id)
        if baseline_take is None:
            continue

        snap = loads_json(baseline_take["snapshot_json"], {})
        before_resolved = str(snap.get("resolved_tts_text") or "")
        before_input = str(snap.get("input_text_before_dict") or snap.get("text") or "")
        before_applied = (
            (snap.get("dictionary_result") or {}).get("applied")
            if isinstance(snap.get("dictionary_result"), dict)
            else []
        )

        # Resolve current TTS text under current dictionary rules + overrides
        dc_manual = row["dc_tts_text"]
        dlg_manual = row["dlg_tts_text"]
        is_manual = False
        if dc_manual is not None and str(dc_manual).strip() != "":
            raw_text = str(dc_manual)
            is_manual = True
        elif dlg_manual is not None and str(dlg_manual).strip() != "":
            raw_text = str(dlg_manual)
            is_manual = True
        else:
            raw_text = str(row["dlg_text"] or "")

        should_apply_dict = bool(row["dictionary_enabled"]) and (
            not is_manual or bool(row["apply_dictionary_to_manual_tts"])
        )

        rules = list(_get_base_rules(pid, pr_id))
        excluded: set[str] = set()
        for ttype, tid, tier in (("dialogue", row["dialogue_id"], 2), ("dialogue_character", dc_id, 1)):
            for ov in overrides_by_target.get((ttype, tid), []):
                if ov["override_type"] == "exclude_entry" and ov["excluded_entry_id"]:
                    excluded.add(ov["excluded_entry_id"])
                elif ov["override_type"] == "replace" and ov["surface"]:
                    rules.append(
                        DictionaryRule(
                            entry_id=f"override:{ov['id']}",
                            dictionary_id=f"override:{ttype}",
                            dictionary_name=(
                                "このセリフ×キャラ固有上書き"
                                if ttype == "dialogue_character"
                                else "このセリフ共通上書き"
                            ),
                            dictionary_version=1,
                            surface=ov["surface"],
                            reading=ov["reading"],
                            tier=tier,
                            priority=1,
                            match_type="exact",
                            dict_priority=1,
                        )
                    )

        dict_res = apply_dictionary_rules(
            raw_text, rules, excluded_entry_ids=excluded, enabled=should_apply_dict
        )
        after_resolved = dict_res.resolved_text
        after_applied = [
            {
                "surface": a.surface,
                "reading": a.reading,
                "dictionary_name": a.dictionary_name,
            }
            for a in dict_res.applied
        ]
        causes = _extract_causing_entries(before_applied or [], after_applied)

        existing_flags: list[str] = loads_json(row["staleness_flags_json"], [])
        ack_map: dict[str, Any] = loads_json(row["staleness_ack_json"], {})
        # Only attribute to dictionary_changed when either input text is unchanged
        # (so dictionary rules alone caused the change) OR dictionary applications actually changed.
        input_changed = raw_text != before_input
        text_changed = (after_resolved != before_resolved) and (not input_changed or bool(causes))
        after_hash = _sha256_text(after_resolved)
        ack_info = ack_map.get(FLAG_DICTIONARY_CHANGED)
        script_ack_info = ack_map.get("script_changed")
        is_ack = bool(
            text_changed
            and (
                (
                    isinstance(ack_info, dict)
                    and ack_info.get("resolved_tts_text_sha256") == after_hash
                )
                or (
                    isinstance(script_ack_info, dict)
                    and script_ack_info.get("resolved_tts_text_sha256") == after_hash
                )
            )
        )

        # Compute desired staleness_flags
        should_flag = text_changed and not is_ack
        has_flag = FLAG_DICTIONARY_CHANGED in existing_flags
        if should_flag and not has_flag:
            new_flags = [*existing_flags, FLAG_DICTIONARY_CHANGED]
            flag_updates.append((dumps_json(new_flags), dc_id))
        elif not should_flag and has_flag:
            new_flags = [f for f in existing_flags if f != FLAG_DICTIONARY_CHANGED]
            flag_updates.append((dumps_json(new_flags), dc_id))

        if text_changed:
            if is_ack:
                acknowledged_count += 1
            else:
                unacknowledged_count += 1

            if include_acknowledged or not is_ack:
                items.append(
                    {
                        "project_id": pid,
                        "project_name": proj_names[pid],
                        "dialogue_id": row["dialogue_id"],
                        "external_id": row["external_id"],
                        "order_index": dlg_order_map.get(row["dialogue_id"], 1),
                        "dialogue_character_id": dc_id,
                        "character_id": row["character_id"],
                        "character_slug": row["character_slug"],
                        "character_name": row["character_name"],
                        "text": row["dlg_text"],
                        "before_resolved_tts_text": before_resolved,
                        "after_resolved_tts_text": after_resolved,
                        "causing_entries": causes,
                        "take_count": int(row["take_count"]),
                        "has_adopted": has_adopted,
                        "acknowledged": is_ack,
                    }
                )
                if not is_ack:
                    pc = proj_counts.setdefault(
                        pid, {"project_id": pid, "project_name": proj_names[pid], "count": 0}
                    )
                    pc["count"] += 1
                    cc = char_counts.setdefault(
                        row["character_id"],
                        {
                            "character_id": row["character_id"],
                            "character_name": row["character_name"],
                            "count": 0,
                        },
                    )
                    cc["count"] += 1

    if sync_flags and flag_updates:
        now = utc_now_iso()
        with repo.db.transaction() as conn:
            for flags_json, dc_id in flag_updates:
                conn.execute(
                    "UPDATE dialogue_characters SET staleness_flags_json = ?, updated_at = ? WHERE id = ?",
                    (flags_json, now, dc_id),
                )

    return {
        "scanned_count": len(dc_rows),
        "affected_count": unacknowledged_count,
        "unacknowledged_count": unacknowledged_count,
        "acknowledged_count": acknowledged_count,
        "affected_projects": list(proj_counts.values()),
        "affected_characters": list(char_counts.values()),
        "items": items,
    }


def acknowledge_staleness(
    repo: StudioRepository,
    dc_id: str,
    *,
    flag: str = FLAG_DICTIONARY_CHANGED,
) -> dict[str, Any]:
    """Mark a staleness warning as acknowledged by the user so the existing adopted audio is kept."""
    resolved, ctx = repo.resolve_for_dialogue_character(dc_id)
    dc = ctx["dialogue_character"]
    now = utc_now_iso()
    ack = dict(dc.get("staleness_ack") or {})
    ack[flag] = {
        "resolved_tts_text_sha256": _sha256_text(resolved.resolved_tts_text),
        "effective_generation_hash": resolved.effective_generation_hash,
        "acknowledged_at": now,
    }
    remaining_flags = [f for f in (dc.get("staleness_flags") or []) if f != flag]
    with repo.db.transaction() as conn:
        conn.execute(
            """
            UPDATE dialogue_characters
            SET staleness_flags_json = ?, staleness_ack_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (dumps_json(remaining_flags), dumps_json(ack), now, dc_id),
        )
    updated = repo.get_dialogue_character(dc_id)
    assert updated is not None
    return updated
