import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LibraryView } from './LibraryView';

vi.mock('../api/client', () => ({
  api: {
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
