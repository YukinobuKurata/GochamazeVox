import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { clickEl, renderDom, setInputValue, setupDomTestEnv } from '../test/domHelpers';
import type { Dialogue, DialogueAssignment } from '../types/api';
import { AudioReuseModal } from './ui/AudioReuseModal';
import { LibraryView } from './LibraryView';

vi.mock('../api/client', () => ({
  api: {
    findReuseCandidates: vi.fn(),
    searchLibraryAudio: vi.fn().mockResolvedValue({
      total: 1,
      categories: ['相づち'],
      items: [
        {
          item_key: 'take:t-1',
          audio_type: 'take',
          audio_id: 't-1',
          take_id: 't-1',
          variant_id: null,
          take_number: 1,
          post_speed: null,
          variant_type: null,
          project_id: 'p-1',
          project_name: '挨拶素材集',
          project_type: 'voice_library',
          dialogue_id: 'd-1',
          dialogue_character_id: 'dc-1',
          external_id: '0001',
          character_id: 'c-1',
          character_slug: 'speaker_a',
          character_name: 'キャラクターA',
          preset_id: 'pr-1',
          preset_name: '標準',
          category: '相づち',
          tags: [],
          text: 'なるほどね！',
          resolved_tts_text: 'なるほどね！',
          caption: '明るく相づち',
          emotion: '明るい',
          acting_instruction: '',
          speed: 1.0,
          duration_ms: 1200,
          sample_rate: 48000,
          channels: 1,
          file_path: 'C:\\fake\\take_001.wav',
          file_exists: true,
          review_status: 'adopted',
          issue_tags: [],
          is_adopted: true,
          reuse_count: 2,
          notes: '',
          created_at: '2026-12-01T00:00:00Z',
        },
      ],
    }),
    listAudioAssets: vi.fn().mockResolvedValue([
      {
        id: 'a-1',
        character_id: 'c-1',
        character_name: 'キャラクターA',
        character_slug: 'speaker_a',
        asset_type: 'reference',
        storage_mode: 'managed',
        filename: 'speaker_a_ref_01.wav',
        file_path: 'C:\\fake\\speaker_a_ref_01.wav',
        file_exists: true,
        is_missing: false,
        sha256: 'abc123',
        duplicate_count: 1,
        duration_ms: 3500,
        sample_rate: 48000,
        channels: 1,
        file_size: 123456,
        content_text: 'こんにちは、キャラクターAです。',
        category: '参照',
        emotion: '',
        acting_instruction: '',
        source_info: '手動登録',
        source_project_id: null,
        source_take_id: null,
        source_variant_id: null,
        tags: [],
        notes: '',
        created_at: '2026-12-01T00:00:00Z',
        updated_at: '2026-12-01T00:00:00Z',
      },
    ]),
  },
  audioStreamUrl: (ref: { audioType: string; audioId: string }) => `/stream/${ref.audioType}/${ref.audioId}`,
  audioAssetUrl: (id: string) => `/asset/${id}`,
}));

describe('LibraryView (Phase 4B)', () => {
  let container: HTMLDivElement;

  beforeEach(() => {
    (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  it('renders cross-project generated audio and switches to external asset ledger', async () => {
    const root = createRoot(container);
    await act(async () => {
      root.render(
        <LibraryView
          projects={[]}
          characters={[
            {
              id: 'c-1',
              slug: 'speaker_a',
              name: 'キャラクターA',
              thumbnail_path: null,
              description: '',
              tags: [],
              notes: '',
              archived: false,
              presets: [],
            },
          ]}
          onRefreshCharacters={vi.fn().mockResolvedValue(undefined)}
          onNotify={vi.fn()}
        />,
      );
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(container.textContent).toContain('なるほどね！');
    expect(container.textContent).toContain('挨拶素材集');
    expect(container.textContent).toContain('再利用 2件');

    const assetTabBtn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('外部音声・参照音声台帳'),
    );
    expect(assetTabBtn).toBeTruthy();

    await act(async () => {
      assetTabBtn!.click();
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(container.textContent).toContain('speaker_a_ref_01.wav');
    expect(container.textContent).toContain('こんにちは、キャラクターAです。');

    await act(async () => {
      root.unmount();
    });
  });
});

describe('Audio search requests', () => {
  const notify = vi.fn();
  const search = vi.mocked(api.searchLibraryAudio);
  const list = vi.mocked(api.listAudioAssets);
  const candidates = vi.mocked(api.findReuseCandidates);

  beforeEach(() => {
    setupDomTestEnv();
    vi.clearAllMocks();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it.each(['generated', 'assets'] as const)('debounces typing and ignores stale %s results', async (tab) => {
    const library = await search.getMockImplementation()!();
    const assets = await list.getMockImplementation()!();
    let finishOld = () => {};
    if (tab === 'generated') {
      search.mockImplementationOnce(() => new Promise((resolve) => {
        finishOld = () => resolve(library);
      })).mockResolvedValueOnce({
        ...library,
        items: [{ ...library.items[0], text: '最新の生成音声', resolved_tts_text: '最新の生成音声' }],
      });
    } else {
      list.mockImplementationOnce(() => new Promise((resolve) => {
        finishOld = () => resolve(assets);
      })).mockResolvedValueOnce([{ ...assets[0], filename: 'latest-asset.wav', file_path: 'C:/fake/latest-asset.wav' }]);
    }
    const view = await renderDom(
      <LibraryView projects={[]} characters={[]} onRefreshCharacters={vi.fn()} onNotify={notify} />,
    );
    try {
      if (tab === 'assets') {
        const tabButton = Array.from(view.container.querySelectorAll('button')).find(
          (button) => button.textContent?.includes('外部音声・参照音声台帳'),
        );
        await clickEl(tabButton ?? null);
      }
      const request = tab === 'generated' ? search : list;
      expect(request).toHaveBeenCalledTimes(1);
      const oldSignal = request.mock.calls[0][1]?.signal;
      const input = view.container.querySelector<HTMLInputElement>('input[type="search"]');
      await setInputValue(input, 'n');
      expect(oldSignal?.aborted).toBe(true);
      await act(async () => vi.advanceTimersByTimeAsync(100));
      await setInputValue(input, 'new');
      await act(async () => vi.advanceTimersByTimeAsync(249));
      expect(request).toHaveBeenCalledTimes(1);
      await act(async () => vi.advanceTimersByTimeAsync(1));
      expect(request).toHaveBeenCalledTimes(2);
      expect(request).toHaveBeenLastCalledWith(
        expect.objectContaining({ q: 'new' }), expect.objectContaining({ signal: expect.any(AbortSignal) }),
      );

      await act(async () => finishOld());
      expect(view.container.textContent).toContain(tab === 'generated' ? '最新の生成音声' : 'latest-asset.wav');
      expect(view.container.textContent).not.toContain(tab === 'generated' ? 'なるほどね！' : 'speaker_a_ref_01.wav');
      expect(notify).not.toHaveBeenCalled();
    } finally {
      await view.unmount();
    }
  });

  it('keeps reuse notes through searches and filters and ignores stale candidates', async () => {
    const library = await search.getMockImplementation()!();
    const result = (text: string) => ({
      dialogue_character_id: 'dc-1',
      target_text: '対象の台詞',
      character_id: 'c-1',
      candidates: [{ ...library.items[0], text, match_reason: '一致', match_score: 100 }],
    });
    let finishOld = () => {};
    candidates.mockImplementationOnce(() => new Promise((resolve) => {
      finishOld = () => resolve(result('古い候補'));
    })).mockResolvedValueOnce(result('新しい候補')).mockResolvedValueOnce(result('絞り込み後'));
    const props = {
      dialogue: { text: '対象の台詞' } as Dialogue,
      assignment: { id: 'dc-1', character_id: 'c-1', character_name: 'キャラクターA' } as DialogueAssignment,
      onClose: vi.fn(),
      onReused: vi.fn(),
      onNotify: notify,
    };
    const view = await renderDom(<AudioReuseModal {...props} open />);
    try {
      expect(candidates).toHaveBeenCalledTimes(1);
      const notes = view.container.querySelector<HTMLInputElement>('input[type="text"]');
      const searchInput = view.container.querySelector<HTMLInputElement>('input[type="search"]');
      await setInputValue(notes, '残したいメモ');
      await setInputValue(searchInput, '新しい検索語');
      expect(candidates.mock.calls[0][2]?.signal?.aborted).toBe(true);
      await act(async () => vi.advanceTimersByTimeAsync(249));
      expect(candidates).toHaveBeenCalledTimes(1);
      await act(async () => vi.advanceTimersByTimeAsync(1));
      expect(candidates).toHaveBeenCalledTimes(2);
      expect(view.container.textContent).toContain('新しい候補');

      await act(async () => finishOld());
      expect(view.container.textContent).not.toContain('古い候補');
      await clickEl(view.container.querySelector('input[type="checkbox"]'));
      expect(candidates).toHaveBeenCalledTimes(3);
      expect(view.container.textContent).toContain('絞り込み後');
      expect(notes?.value).toBe('残したいメモ');
      expect(notify).not.toHaveBeenCalled();

      candidates.mockResolvedValueOnce(result('別の対象'));
      await view.rerender(<AudioReuseModal {...props} assignment={{ ...props.assignment, id: 'dc-2' }} open />);
      expect(notes?.value).toBe('');
    } finally {
      await view.unmount();
    }
  });
});
