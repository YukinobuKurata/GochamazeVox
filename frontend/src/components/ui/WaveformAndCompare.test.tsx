import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AudioCompareModal } from './AudioCompareModal';
import { WaveformScrubber } from './WaveformScrubber';

vi.mock('../../api/client', () => ({
  api: {
    adoptTake: vi.fn().mockResolvedValue({}),
    adoptVariant: vi.fn().mockResolvedValue({}),
    updateTakeReview: vi.fn().mockResolvedValue({}),
    updateVariantReview: vi.fn().mockResolvedValue({}),
    deleteVariant: vi.fn().mockResolvedValue({ deleted: true }),
  },
  audioStreamUrl: (ref: { audioType: string; audioId: string }) => `/stream/${ref.audioType}/${ref.audioId}`,
  audioWaveformUrl: (ref: { audioType: string; audioId: string }) => `/wf/${ref.audioType}/${ref.audioId}`,
}));

describe('Phase 4C: WaveformScrubber & AudioCompareModal', () => {
  let container: HTMLDivElement;

  beforeEach(() => {
    (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    if (typeof HTMLDialogElement !== 'undefined') {
      HTMLDialogElement.prototype.showModal = function showModal() {
        this.setAttribute('open', '');
      };
      HTMLDialogElement.prototype.close = function close() {
        this.removeAttribute('open');
      };
    }
    container = document.createElement('div');
    document.body.appendChild(container);
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          points: 16,
          peaks: [0.1, 0.4, 0.8, 0.5, 0.2, 0.9, 0.6, 0.3],
          duration_ms: 1500,
          sample_rate: 48000,
          channels: 1,
        }),
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    container.remove();
  });

  it('renders WaveformScrubber slider and seeks with ArrowRight', async () => {
    const onSeek = vi.fn();
    const root = createRoot(container);
    await act(async () => {
      root.render(
        <WaveformScrubber
          waveformUrl="/wf/take/t-1"
          currentTime={0.5}
          duration={2.0}
          onSeek={onSeek}
        />,
      );
    });
    const canvas = container.querySelector('canvas[role="slider"]');
    expect(canvas).toBeTruthy();
    await act(async () => {
      canvas!.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    });
    expect(onSeek).toHaveBeenCalledWith(1.0);
    await act(async () => {
      root.unmount();
    });
  });

  it('renders AudioCompareModal with takes and processed variants side by side', async () => {
    const root = createRoot(container);
    await act(async () => {
      root.render(
        <AudioCompareModal
          open
          dialogue={{
            id: 'd-1',
            project_id: 'p-1',
            external_id: '0001',
            category: '',
            original_text: 'テストセリフ',
            text: 'テストセリフ',
            tts_text: null,
            original_speaker: '',
            scene_id: '',
            cut_id: '',
            sort_order: 1,
            common_caption: null,
            common_speed: null,
            notes: '',
            assignments: [],
          }}
          assignment={{
            id: 'dc-1',
            dialogue_id: 'd-1',
            character_id: 'c-1',
            character_slug: 'speaker_a',
            character_name: 'キャラクターA',
            character_thumbnail_path: null,
            preset_id: null,
            tts_text: null,
            apply_dictionary_to_manual_tts: true,
            dictionary_enabled: true,
            caption_mode: 'preset_only',
            caption: null,
            emotion: '',
            acting_instruction: '',
            duration_mode: null,
            speed: null,
            target_seconds: null,
            seed: null,
            enabled: true,
            generation_status: 'generated',
            review_status: 'adopted',
            staleness_flags: [],
            selected_audio_type: 'take',
            selected_audio_id: 't-1',
            take_count: 2,
          }}
          takes={[
            {
              id: 't-1',
              dialogue_character_id: 'dc-1',
              job_id: null,
              take_number: 1,
              file_path: 'C:\\tmp\\a.wav',
              file_exists: true,
              file_size: 1000,
              duration_ms: 1400,
              sample_rate: 24000,
              channels: 1,
              used_seed: 101,
              snapshot: { speed: 1.0, caption: '穏やか' },
              effective_generation_hash: 'h1',
              review_status: 'adopted',
              issue_tags: [],
              notes: '良さそう',
              created_at: '2026-12-01T00:00:00Z',
            },
          ]}
          variants={[
            {
              id: 'v-1',
              source_take_id: 't-1',
              dialogue_character_id: 'dc-1',
              variant_number: 1,
              variant_type: 'processed',
              post_speed: 1.15,
              params: { normalize_lufs: -16, target_sample_rate: 48000 },
              file_path: 'C:\\tmp\\v.wav',
              file_exists: true,
              file_size: 1200,
              duration_ms: 1200,
              sample_rate: 48000,
              channels: 1,
              review_status: 'unreviewed',
              issue_tags: ['その他: テスト確認'],
              notes: '',
              created_at: '2026-12-01T00:01:00Z',
            },
          ]}
          onClose={vi.fn()}
          onChanged={vi.fn().mockResolvedValue(undefined)}
          onNotify={vi.fn()}
        />,
      );
    });

    expect(document.body.textContent).toContain('Take 001');
    expect(document.body.textContent).toContain('Take 001 → V01');
    expect(document.body.textContent).toContain('正規化 -16LUFS');
    expect(document.body.textContent).toContain('その他: テスト確認');

    await act(async () => {
      root.unmount();
    });
  });
});
