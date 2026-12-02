import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DictionaryView } from './DictionaryView';

vi.mock('../api/client', () => ({
  api: {
    listDictionaries: vi.fn().mockResolvedValue([
      {
        id: 'dict-global',
        name: '共通辞書',
        scope: 'global',
        description: '全プロジェクト共通',
        enabled: true,
        priority: 100,
        version: 1,
        entry_count: 2,
        assigned_project_count: 0,
        assigned_preset_count: 0,
      },
      {
        id: 'dict-noh',
        name: '能楽辞書',
        scope: 'domain',
        description: '能楽専門用語',
        enabled: true,
        priority: 50,
        version: 1,
        entry_count: 1,
        assigned_project_count: 1,
        assigned_preset_count: 0,
      },
    ]),
    listDictionaryEntries: vi.fn().mockResolvedValue([
      {
        id: 'e-1',
        dictionary_id: 'dict-global',
        surface: '役小角',
        reading: 'えんのおづぬ',
        category: '歴史',
        tags: ['人物'],
        priority: 100,
        match_type: 'exact',
        enabled: true,
        notes: '修験道の開祖',
        source: '',
      },
      {
        id: 'e-2',
        dictionary_id: 'dict-global',
        surface: 'LoRA',
        reading: 'ローラ',
        category: 'AI・IT',
        tags: [],
        priority: 100,
        match_type: 'word_boundary',
        enabled: true,
        notes: '',
        source: '',
      },
    ]),
    previewDictionary: vi.fn().mockResolvedValue({
      source_text: '役小角はLoRAを使う',
      resolved_text: 'えんのおづぬはローラを使う',
      applied: [],
      conflicts: [],
      dictionary_versions: {},
      engine_version: '1.1.0',
    }),
    listDictionaryConflicts: vi.fn().mockResolvedValue({
      conflict_count: 1,
      duplicate_count: 1,
      conflicts: [],
      duplicates: [
        {
          surface: '上手',
          is_conflict: true,
          winner_entry_id: 'e-a',
          winner_reading: 'かみて',
          winner_dictionary_name: '能楽辞書',
          entries: [
            {
              entry_id: 'e-a',
              dictionary_id: 'dict-noh',
              dictionary_name: '能楽辞書',
              reading: 'かみて',
              tier: 5,
              dict_priority: 50,
              priority: 100,
              match_type: 'exact',
            },
          ],
        },
      ],
    }),
  },
  mediaUrl: (p: string) => p,
}));

describe('DictionaryView (Phase 3B/3C)', () => {
  let container: HTMLDivElement;
  let root: ReturnType<typeof createRoot>;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
  });

  it('renders multiple dictionaries, entries, conflict warning, and search/impact controls', async () => {
    await act(async () => {
      root.render(
        <DictionaryView
          characters={[]}
          projects={[]}
          selectedProjectId={null}
          onNotify={() => {}}
        />,
      );
    });
    await act(async () => {
      await Promise.resolve();
    });

    const text = container.textContent ?? '';
    expect(text).toContain('共通辞書');
    expect(text).toContain('能楽辞書');
    expect(text).toContain('役小角');
    expect(text).toContain('えんのおづぬ');
    expect(text).toContain('同一優先度の読み競合が 1 件あります');
    expect(text).toContain('影響範囲を確認');
    expect(text).toContain('CSV出力');
  });
});
