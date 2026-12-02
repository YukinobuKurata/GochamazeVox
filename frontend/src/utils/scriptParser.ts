import type { Character } from '../types/api';

export interface ParsedScriptLine {
  rawLine: string;
  speakerHint: string | null;
  text: string;
  matchedCharacterId: string | null;
  matchedCharacterName: string | null;
}

/**
 * Parses multi-line dialogue scripts pasted by the user.
 * Supports:
 *   - "speaker_a: こんにちは"
 *   - "キャラクターA：やあ、元気？"
 *   - "[speaker_b] よろしくね"
 *   - "【キャラクターC】了解です"
 *   - Plain lines without speaker prefix (inherits defaultCharacterId)
 */
export function parseBulkScript(
  input: string,
  characters: Character[],
  defaultCharacterId: string | null,
): ParsedScriptLine[] {
  const defaultChar = characters.find((c) => c.id === defaultCharacterId) ?? characters[0] ?? null;
  const lines = input.split(/\r?\n/);
  const result: ParsedScriptLine[] = [];

  for (const raw of lines) {
    const trimmed = raw.trim();
    if (!trimmed) continue;

    let speakerHint: string | null = null;
    let text = trimmed;

    // Bracket prefix: [speaker_a] text  or  【キャラクターA】text
    const bracketMatch = trimmed.match(/^(?:\[([^\]]+)\]|【([^】]+)】)\s*(.+)$/);
    if (bracketMatch) {
      speakerHint = (bracketMatch[1] ?? bracketMatch[2] ?? '').trim();
      text = bracketMatch[3].trim();
    } else {
      // Colon prefix: speaker_a: text  or  キャラクターA：text
      const colonMatch = trimmed.match(/^([^:：\s]{1,24})\s*[:：]\s*(.+)$/);
      if (colonMatch) {
        const candidateSpeaker = colonMatch[1].trim();
        const candidateText = colonMatch[2].trim();
        // Avoid mis-parsing URLs like "http://..." or timestamps like "12:30"
        if (!/^https?$/i.test(candidateSpeaker) && !/^\d+$/.test(candidateSpeaker)) {
          speakerHint = candidateSpeaker;
          text = candidateText;
        }
      }
    }

    if (!text) continue;

    let matched: Character | null = null;
    if (speakerHint) {
      const hintLower = speakerHint.toLowerCase();
      matched =
        characters.find((c) => c.slug.toLowerCase() === hintLower) ??
        characters.find((c) => c.name.toLowerCase() === hintLower) ??
        characters.find(
          (c) =>
            c.name.toLowerCase().includes(hintLower) || hintLower.includes(c.slug.toLowerCase()),
        ) ??
        null;
    }

    const resolved = matched ?? defaultChar;
    result.push({
      rawLine: trimmed,
      speakerHint,
      text,
      matchedCharacterId: resolved?.id ?? null,
      matchedCharacterName: resolved?.name ?? null,
    });
  }

  return result;
}
