import { useEffect, useState } from 'react';
import type { Character } from '../types/api';

const PRESETS_SELECTED_CHAR_KEY = 'irodori:presets-selected-char-id';
const PRESETS_BY_CHAR_KEY = 'irodori:presets-selected-by-char';

function readStoredCharId(): string | null {
  try {
    return localStorage.getItem(PRESETS_SELECTED_CHAR_KEY);
  } catch {
    return null;
  }
}

function readStoredPresetByChar(): Record<string, string> {
  try {
    const raw = localStorage.getItem(PRESETS_BY_CHAR_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, string>;
    }
  } catch {
    // ignore
  }
  return {};
}

export function resolvePresetIdForChar(
  charObj: Character | null | undefined,
  map: Record<string, string>,
): string | null {
  if (!charObj || charObj.presets.length === 0) return null;
  const remembered = map[charObj.id];
  if (remembered && charObj.presets.some((p) => p.id === remembered)) {
    return remembered;
  }
  return charObj.presets.find((p) => p.is_default)?.id ?? charObj.presets[0]?.id ?? null;
}

export function usePresetSelection(characters: Character[]) {
  const [selectedCharId, setSelectedCharId] = useState<string | null>(() => readStoredCharId());
  const [presetByChar, setPresetByChar] = useState<Record<string, string>>(() =>
    readStoredPresetByChar(),
  );
  const [selectedPresetId, setSelectedPresetId] = useState<string | null>(() => {
    const cid = readStoredCharId();
    const map = readStoredPresetByChar();
    return cid && map[cid] ? map[cid] : null;
  });

  const selectPresetForChar = (charId: string, presetId: string | null) => {
    setSelectedPresetId(presetId);
    setPresetByChar((prev) => {
      const next = { ...prev };
      if (presetId) {
        next[charId] = presetId;
      } else {
        delete next[charId];
      }
      try {
        localStorage.setItem(PRESETS_BY_CHAR_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  const selectCharacter = (charObj: Character) => {
    setSelectedCharId(charObj.id);
    setSelectedPresetId(resolvePresetIdForChar(charObj, presetByChar));
  };

  const selectedChar = characters.find((c) => c.id === selectedCharId) ?? characters[0] ?? null;
  const resolvedPresetId = resolvePresetIdForChar(selectedChar, presetByChar);
  const selectedPreset =
    selectedChar?.presets.find((p) => p.id === selectedPresetId) ??
    selectedChar?.presets.find((p) => p.id === resolvedPresetId) ??
    selectedChar?.presets[0] ??
    null;

  useEffect(() => {
    if (selectedChar && selectedChar.id !== selectedCharId) {
      setSelectedCharId(selectedChar.id);
    }
    if (selectedChar) {
      try {
        localStorage.setItem(PRESETS_SELECTED_CHAR_KEY, selectedChar.id);
      } catch {
        // ignore
      }
    }
  }, [characters, selectedChar, selectedCharId]);

  return {
    selectedCharId,
    setSelectedCharId,
    selectedChar,
    selectedPresetId,
    setSelectedPresetId,
    selectedPreset,
    selectPresetForChar,
    selectCharacter,
  };
}
