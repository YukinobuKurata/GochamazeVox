import { describe, expect, it } from 'vitest';
import type { Character } from '../types/api';
import { parseBulkScript } from './scriptParser';

const MOCK_CHARS: Character[] = [
  {
    id: 'c-sp-a',
    slug: 'speaker_a',
    name: 'キャラクターA',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [],
  },
  {
    id: 'c-sp-b',
    slug: 'speaker_b',
    name: 'キャラクターB',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [],
  },
];

describe('parseBulkScript', () => {
  it('parses slug, Japanese name, bracket prefixes, and plain lines', () => {
    const input = [
      'speaker_a: こんにちは！',
      'キャラクターB：よろしくね。',
      '【キャラクターA】今日は能舞台の解説だよ。',
      '',
      '話者なしのセリフ',
    ].join('\n');

    const rows = parseBulkScript(input, MOCK_CHARS, 'c-sp-b');
    expect(rows).toHaveLength(4);
    expect(rows[0]).toMatchObject({
      speakerHint: 'speaker_a',
      text: 'こんにちは！',
      matchedCharacterId: 'c-sp-a',
    });
    expect(rows[1]).toMatchObject({
      speakerHint: 'キャラクターB',
      text: 'よろしくね。',
      matchedCharacterId: 'c-sp-b',
    });
    expect(rows[2]).toMatchObject({
      speakerHint: 'キャラクターA',
      text: '今日は能舞台の解説だよ。',
      matchedCharacterId: 'c-sp-a',
    });
    expect(rows[3]).toMatchObject({
      speakerHint: null,
      text: '話者なしのセリフ',
      matchedCharacterId: 'c-sp-b',
    });
  });

  it('does not treat timestamps as speaker prefixes', () => {
    const rows = parseBulkScript('12:30 に集合します', MOCK_CHARS, 'c-sp-a');
    expect(rows).toHaveLength(1);
    expect(rows[0].speakerHint).toBeNull();
    expect(rows[0].text).toBe('12:30 に集合します');
  });
});
