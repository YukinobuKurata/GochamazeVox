import type { Character } from '../types/api';

export const SYSTEM_UNASSIGNED_SLUG = '_unassigned';

export function isSystemCharacter(char: Pick<Character, 'slug' | 'is_system'> | null | undefined): boolean {
  return Boolean(char && (char.is_system || char.slug === SYSTEM_UNASSIGNED_SLUG));
}

export function splitCharacters(characters: Character[]): {
  userCharacters: Character[];
  unassignedCharacter: Character | null;
} {
  const userCharacters: Character[] = [];
  let unassignedCharacter: Character | null = null;
  for (const c of characters) {
    if (isSystemCharacter(c)) {
      unassignedCharacter = c;
    } else {
      userCharacters.push(c);
    }
  }
  return { userCharacters, unassignedCharacter };
}
