import { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import {
  clickEl,
  findButtonByText,
  pressWindowKey,
  renderDom,
  setInputValue,
  setSelectValue,
  setupDomTestEnv,
} from '../test/domHelpers';
import type {
  AudioTake,
  AudioVariant,
  Character,
  Dialogue,
  EffectiveConfig,
  Project,
} from '../types/api';
import { WorkspaceView } from './WorkspaceView';

vi.mock('../api/client', () => ({
  api: {
    listDialogues: vi.fn().mockResolvedValue([]),
    getEffectiveConfig: vi.fn().mockResolvedValue(null),
    listTakes: vi.fn().mockResolvedValue([]),
    listVariants: vi.fn().mockResolvedValue([]),
    listReadingOverrides: vi.fn().mockResolvedValue([]),
    listDictionaries: vi.fn().mockResolvedValue([]),
    scanProjectStaleness: vi.fn().mockResolvedValue({
      scanned_count: 0,
      stale_count: 0,
      regen_recommended_count: 0,
      reprocess_recommended_count: 0,
      acknowledged_count: 0,
      counts_by_flag: {},
      affected_characters: [],
      items: [],
    }),
    enqueueJobs: vi.fn().mockResolvedValue({ batch_id: 'b-1', queued_count: 1, jobs: [] }),
    retake: vi.fn().mockResolvedValue({ batch_id: 'b-r', queued_count: 1, jobs: [] }),
    adoptTake: vi.fn().mockResolvedValue({ id: 'dc-1', selected_audio_id: 'take-1' }),
    adoptVariant: vi.fn().mockResolvedValue({ id: 'dc-1', selected_audio_id: 'var-1' }),
    clearAudioReuse: vi.fn().mockResolvedValue({ id: 'dc-3' }),
    updateTakeReview: vi.fn().mockResolvedValue({ id: 'take-1' }),
    updateVariantReview: vi.fn().mockResolvedValue({ id: 'var-1' }),
    updateDialogue: vi.fn().mockResolvedValue({ id: 'dlg-1' }),
    updateAssignment: vi.fn().mockResolvedValue({ id: 'dc-1' }),
    bulkEditProject: vi.fn().mockResolvedValue({
      updated_assignments: 2,
      updated_dialogues: 2,
      staleness_scanned: 2,
    }),
    createDialogue: vi.fn().mockResolvedValue({ id: 'dlg-new' }),
    reorderDialogues: vi.fn().mockResolvedValue([]),
    normalizeDialogueIds: vi.fn().mockResolvedValue({ updated_count: 0 }),
    openFolder: vi.fn().mockResolvedValue({ ok: true }),
    promoteToReferenceAsset: vi.fn().mockResolvedValue({ asset: { id: 'a-1' }, preset_updated: false }),
    listReuseLinks: vi.fn().mockResolvedValue([]),
    findReuseCandidates: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    getProjectStaleness: vi.fn().mockResolvedValue({
      scanned_count: 0,
      stale_count: 0,
      regen_recommended_count: 0,
      reprocess_recommended_count: 0,
      acknowledged_count: 0,
      counts_by_flag: {},
      affected_characters: [],
      items: [],
    }),
  },
  mediaUrl: (p: string) => p,
  takeAudioUrl: (id: string) => `/api/v1/takes/${id}/audio`,
  variantAudioUrl: (id: string) => `/api/v1/variants/${id}/audio`,
  audioStreamUrl: (ref: { audioType: string; audioId: string }) =>
    ref.audioType === 'variant'
      ? `/api/v1/variants/${ref.audioId}/audio`
      : ref.audioType === 'reuse'
        ? `/api/v1/reused-audio/${ref.audioId}/audio`
        : `/api/v1/takes/${ref.audioId}/audio`,
  audioWaveformUrl: (ref: { audioType: string; audioId: string }) =>
    `/api/v1/${ref.audioType}s/${ref.audioId}/waveform`,
}));

function makePreset(id: string, charId: string, name: string) {
  return {
    id,
    character_id: charId,
    name,
    is_default: true,
    base_model: 'Aratako/Irodori-TTS-v4.1-Small',
    model_precision: 'fp32',
    speaker_mode: 'no_ref' as const,
    ref_audio_paths: [],
    ref_latent_paths: [],
    speaker_inversion_path: null,
    lora_adapter_path: null,
    lora_enabled: true,
    base_caption: '',
    duration_mode: 'auto' as const,
    default_speed: 1.0,
    target_seconds: null,
    seed_mode: 'random' as const,
    fixed_seed: null,
    inference_params: {},
    dictionary_ids: [],
    notes: '',
    archived: false,
    version: 1,
    file_checks: {
      ref_audio_ok: true,
      ref_latent_ok: true,
      speaker_inversion_ok: true,
      lora_adapter_ok: true,
      ref_audio_status: 'unset' as const,
      speaker_inversion_status: 'unset' as const,
      lora_adapter_status: 'unset' as const,
      lora_compat_status: 'unset' as const,
      speaker_inversion_compat_status: 'unset' as const,
    },
  };
}

const CHARS: Character[] = [
  {
    id: 'char-a',
    slug: 'speaker_a',
    name: 'キャラクターA',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [makePreset('preset-a1', 'char-a', 'Small 既定')],
  },
  {
    id: 'char-b',
    slug: 'speaker_c',
    name: '苔椿キャラクターC',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [makePreset('preset-b1', 'char-b', 'キャラクターC 既定')],
  },
];

const PROJECTS: Project[] = [
  {
    id: 'proj-1',
    name: '検証プロジェクト',
    description: '',
    project_type: 'video_script',
    thumbnail_path: null,
    tags: [],
    output_dir: null,
    notes: '',
    default_settings: {},
    archived: false,
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
];

function makeSampleDialogues(): Dialogue[] {
  return [
    {
      id: 'dlg-1',
      project_id: 'proj-1',
      external_id: '0002',
      category: '導入',
      original_text: '最初のセリフです。',
      text: '最初のセリフです。',
      tts_text: null,
      original_speaker: '',
      scene_id: 'S01',
      cut_id: 'C01',
      sort_order: 10,
      order_index: 1,
      common_caption: '明るく',
      common_speed: null,
      tags: ['opening'],
      notes: '',
      assignments: [
        {
          id: 'dc-1',
          dialogue_id: 'dlg-1',
          character_id: 'char-a',
          character_slug: 'speaker_a',
          character_name: 'キャラクターA',
          character_thumbnail_path: null,
          preset_id: 'preset-a1',
          tts_text: null,
          apply_dictionary_to_manual_tts: true,
          dictionary_enabled: true,
          caption_mode: 'preset_plus_character_line',
          caption: null,
          emotion: '',
          acting_instruction: '',
          duration_mode: 'auto',
          speed: null,
          target_seconds: null,
          seed: null,
          enabled: true,
          generation_status: 'generated',
          review_status: 'unreviewed',
          staleness_flags: ['script_changed'],
          selected_audio_type: 'take',
          selected_audio_id: null,
          latest_take_id: 'take-1',
          playable_audio_type: 'take',
          playable_audio_id: 'take-1',
          playable_duration_ms: 2500,
          take_count: 2,
        },
      ],
    },
    {
      id: 'dlg-2',
      project_id: 'proj-1',
      external_id: '0001',
      category: '解説',
      original_text: '二番目の未生成セリフ。',
      text: '二番目の未生成セリフ。',
      tts_text: null,
      original_speaker: '',
      scene_id: 'S02',
      cut_id: 'C02',
      sort_order: 20,
      order_index: 2,
      common_caption: null,
      common_speed: null,
      tags: ['detail'],
      notes: '',
      assignments: [
        {
          id: 'dc-2',
          dialogue_id: 'dlg-2',
          character_id: 'char-b',
          character_slug: 'speaker_c',
          character_name: '苔椿キャラクターC',
          character_thumbnail_path: null,
          preset_id: 'preset-b1',
          tts_text: null,
          apply_dictionary_to_manual_tts: true,
          dictionary_enabled: false,
          caption_mode: 'preset_plus_character_line',
          caption: null,
          emotion: '',
          acting_instruction: '',
          duration_mode: 'auto',
          speed: null,
          target_seconds: null,
          seed: null,
          enabled: true,
          generation_status: 'not_generated',
          review_status: 'needs_retake',
          staleness_flags: [],
          selected_audio_type: null,
          selected_audio_id: null,
          take_count: 0,
        },
      ],
    },
    {
      id: 'dlg-3',
      project_id: 'proj-1',
      external_id: '0003',
      category: '解説',
      original_text: '三番目の採用済みセリフ。',
      text: '三番目の採用済みセリフ。',
      tts_text: null,
      original_speaker: '',
      scene_id: 'S01',
      cut_id: 'C03',
      sort_order: 30,
      order_index: 3,
      common_caption: null,
      common_speed: null,
      tags: ['opening'],
      notes: '',
      assignments: [
        {
          id: 'dc-3',
          dialogue_id: 'dlg-3',
          character_id: 'char-a',
          character_slug: 'speaker_a',
          character_name: 'キャラクターA',
          character_thumbnail_path: null,
          preset_id: 'preset-a1',
          tts_text: null,
          apply_dictionary_to_manual_tts: true,
          dictionary_enabled: true,
          caption_mode: 'preset_plus_character_line',
          caption: null,
          emotion: '',
          acting_instruction: '',
          duration_mode: 'auto',
          speed: null,
          target_seconds: null,
          seed: null,
          enabled: true,
          generation_status: 'failed',
          review_status: 'adopted',
          staleness_flags: [],
          selected_audio_type: 'reuse',
          selected_audio_id: 'reuse-1',
          playable_audio_type: 'reuse',
          playable_audio_id: 'reuse-1',
          playable_duration_ms: 1200,
          reused_source_project_name: '別プロジェクト',
          reused_source_character_name: 'キャラクターA',
          take_count: 1,
        },
      ],
    },
  ];
}

const SAMPLE_TAKES: AudioTake[] = [
  {
    id: 'take-1',
    dialogue_character_id: 'dc-1',
    job_id: 'job-1',
    take_number: 1,
    file_path: 'C:/tmp/take1.wav',
    file_exists: true,
    file_size: 48000,
    duration_ms: 2500,
    sample_rate: 24000,
    channels: 1,
    used_seed: 12345,
    snapshot: { engine_is_mock: false },
    effective_generation_hash: 'hash-1',
    review_status: 'unreviewed',
    issue_tags: [],
    notes: '',
    created_at: '2026-12-01T00:00:00Z',
  },
  {
    id: 'take-2',
    dialogue_character_id: 'dc-1',
    job_id: 'job-2',
    take_number: 2,
    file_path: 'C:/tmp/take2.wav',
    file_exists: true,
    file_size: 48000,
    duration_ms: 2200,
    sample_rate: 24000,
    channels: 1,
    used_seed: 67890,
    snapshot: { engine_is_mock: false },
    effective_generation_hash: 'hash-1',
    review_status: 'unreviewed',
    issue_tags: [],
    notes: '',
    created_at: '2026-12-01T00:01:00Z',
  },
];

const SAMPLE_VARIANTS: AudioVariant[] = [
  {
    id: 'var-1',
    source_take_id: 'take-1',
    dialogue_character_id: 'dc-1',
    variant_number: 1,
    variant_type: 'post_speed',
    post_speed: 1.15,
    params: {},
    file_path: 'C:/tmp/var1.wav',
    file_exists: true,
    file_size: 42000,
    duration_ms: 2170,
    sample_rate: 24000,
    channels: 1,
    review_status: 'unreviewed',
    issue_tags: [],
    notes: '速めテスト',
    created_at: '2026-12-01T00:02:00Z',
  },
];

const SAMPLE_EFFECTIVE: EffectiveConfig = {
  base_model: 'Aratako/Irodori-TTS-v4.1-Small',
  model_precision: 'fp32',
  speaker_mode: 'no_ref',
  lora_adapter: null,
  lora_enabled: true,
  caption: '明るく',
  duration_mode: 'auto',
  speed: 1.0,
  duration_scale: 1.0,
  seconds: null,
  seed: null,
  input_text_before_dict: '最初のセリフです。',
  resolved_tts_text: '最初のセリフです。',
  dictionary_result: {
    source_text: '最初のセリフです。',
    resolved_text: '最初のセリフです。',
    applied: [],
    conflicts: [],
    dictionary_versions: {},
    engine_version: '1.0',
  },
  provenance: {
    caption: 'dialogue',
    duration_mode: 'preset',
    speed: 'preset',
  },
  warnings: [],
  errors: [],
  error_codes: [],
  effective_generation_hash: 'hash-1',
  character_name: 'キャラクターA',
  preset_name: 'Small 既定',
};

describe('WorkspaceView characterization tests', () => {
  const onNotify = vi.fn();

  beforeEach(() => {
    setupDomTestEnv();
    vi.clearAllMocks();
    vi.mocked(api.listDialogues).mockResolvedValue(makeSampleDialogues());
    vi.mocked(api.listTakes).mockImplementation(async (dcId: string) =>
      dcId === 'dc-1' ? SAMPLE_TAKES : [],
    );
    vi.mocked(api.listVariants).mockImplementation(async (dcId: string) =>
      dcId === 'dc-1' ? SAMPLE_VARIANTS : [],
    );
    vi.mocked(api.getEffectiveConfig).mockResolvedValue(SAMPLE_EFFECTIVE);
    vi.mocked(api.listReadingOverrides).mockResolvedValue([]);
    vi.mocked(api.listDictionaries).mockResolvedValue([]);
  });

  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = '';
  });

  async function mountWorkspace() {
    return renderDom(
      <WorkspaceView
        projects={PROJECTS}
        selectedProjectId="proj-1"
        onSelectProject={() => {}}
        onRefreshProjects={async () => {}}
        onRefreshCharacters={async () => {}}
        onGoPresets={() => {}}
        characters={CHARS}
        diagnostics={null}
        queueSummary={null}
        queueRevision={0}
        onNotify={onNotify}
      />,
    );
  }

  it('supports selection menu predicates, character chip removal, and enqueue with batch options', async () => {
    const view = await mountWorkspace();

    // Initially nothing checked -> "未生成を一括生成 (1件)" is available
    const ungenBtn = findButtonByText(view.container, '未生成を一括生成 (1件)');
    expect(ungenBtn).not.toBeNull();
    await clickEl(ungenBtn);
    expect(api.enqueueJobs).toHaveBeenLastCalledWith(
      ['dc-2'],
      1,
      false,
      undefined,
      'script_order',
    );

    // Open Selection menu -> select "再生成推奨のみ選択"
    await clickEl(findButtonByText(view.container, '選択 (0)'));
    await clickEl(findButtonByText(view.container, '再生成推奨のみ選択'));
    expect(findButtonByText(view.container, '選択 (1)')).not.toBeNull();

    // Open Selection menu -> select "表示中を全選択"
    await clickEl(findButtonByText(view.container, '選択 (1)'));
    await clickEl(findButtonByText(view.container, '表示中を全選択'));
    expect(findButtonByText(view.container, '選択 (3)')).not.toBeNull();

    // Remove char-b via summary chip clear button
    const clearSpeakerC = view.container.querySelector(
      'button[aria-label="苔椿キャラクターC の選択を解除"]',
    );
    await clickEl(clearSpeakerC);
    expect(findButtonByText(view.container, '選択 (2)')).not.toBeNull();

    // Configure order_strategy, batchCandidates, and skipLoraOnce
    await setSelectValue(
      view.container.querySelector('select[aria-label="一括生成の実行順"]'),
      'optimize_model_lora',
    );
    await setSelectValue(
      view.container.querySelector('select[aria-label="一括生成の候補数"]'),
      '3',
    );
    const skipLoraInput = Array.from(view.container.querySelectorAll('label')).find((l) =>
      l.textContent?.includes('今回だけLoRAなし'),
    )?.querySelector('input');
    await clickEl(skipLoraInput ?? null);

    await clickEl(findButtonByText(view.container, '選択を生成 (2件)'));
    expect(api.enqueueJobs).toHaveBeenLastCalledWith(
      expect.arrayContaining(['dc-1', 'dc-3']),
      3,
      false,
      false,
      'optimize_model_lora',
    );

    await view.unmount();
  });

  it('supports audition playback, take/variant adoption, reuse clearing, and retake flows', async () => {
    const view = await mountWorkspace();

    // Select first row (dc-1)
    const rows = Array.from(view.container.querySelectorAll('tbody tr'));
    await clickEl(rows[0]);
    expect(api.listTakes).toHaveBeenCalledWith('dc-1');

    // Audition Take 1 via inspector "試聴" button
    const takeCard = view.container.querySelector('.take-item');
    expect(takeCard).not.toBeNull();
    await clickEl(findButtonByText(takeCard!, '試聴'));
    expect(view.container.textContent).toContain('Take 001');

    // Adopt Take 1
    await clickEl(findButtonByText(takeCard!, '採用'));
    expect(api.adoptTake).toHaveBeenCalledWith('dc-1', 'take-1');

    // Adopt Variant 1
    const variantButtons = Array.from(takeCard!.querySelectorAll('button')).filter(
      (b) => (b.textContent ?? '').trim() === '採用',
    );
    expect(variantButtons.length).toBeGreaterThanOrEqual(2);
    await clickEl(variantButtons[1]);
    expect(api.adoptVariant).toHaveBeenCalledWith('dc-1', 'var-1');

    // Retake with new seed & same seed
    await clickEl(findButtonByText(view.container, '新Seedでリテイク'));
    expect(api.retake).toHaveBeenCalledWith(
      'dc-1',
      expect.objectContaining({ seed_mode: 'new', num_candidates: 1 }),
    );
    await clickEl(findButtonByText(takeCard!, '同Seed'));
    expect(api.retake).toHaveBeenCalledWith(
      'dc-1',
      expect.objectContaining({ seed_mode: 'same', base_take_id: 'take-1' }),
    );

    // Select third row (dc-3 with reuse link) and clear reuse
    await clickEl(rows[2]);
    await clickEl(findButtonByText(view.container, '再利用を解除'));
    expect(api.clearAudioReuse).toHaveBeenCalledWith('dc-3');

    await view.unmount();
  });

  it('filters, sorts, toggles advanced filters & columns, and runs bulk edit from toolbar', async () => {
    const view = await mountWorkspace();

    // Search filter
    const searchInput = view.container.querySelector<HTMLInputElement>('input[aria-label="セリフ検索"]');
    await setInputValue(searchInput, '未生成');
    expect(view.container.querySelectorAll('tbody tr').length).toBe(1);
    await setInputValue(searchInput, '');
    expect(view.container.querySelectorAll('tbody tr').length).toBe(3);

    // Sort by external_id ascending -> 0001 (dlg-2) becomes first row
    await setSelectValue(
      view.container.querySelector('select[aria-label="並び替え"]'),
      'external_id',
    );
    const firstRowText = view.container.querySelector('tbody tr')?.textContent ?? '';
    expect(firstRowText).toContain('二番目の未生成セリフ');

    // Open advanced filters and filter by scene_id = S01 & dict = on
    await clickEl(findButtonByText(view.container, '詳細絞込'));
    await setInputValue(
      view.container.querySelector('input[aria-label="シーンID絞り込み"]'),
      'S01',
    );
    expect(view.container.querySelectorAll('tbody tr').length).toBe(2);
    await setSelectValue(
      view.container.querySelector('select[aria-label="不整合種別絞り込み"]'),
      'script_changed',
    );
    expect(view.container.querySelectorAll('tbody tr').length).toBe(1);

    // Clear advanced filters
    await clickEl(findButtonByText(view.container, '詳細条件クリア'));
    expect(view.container.querySelectorAll('tbody tr').length).toBe(3);

    // Toggle column visibility menu
    await clickEl(view.container.querySelector('button[aria-label="列表示設定"]'));
    const takeCountLabel = Array.from(view.container.querySelectorAll('label')).find((l) =>
      l.textContent?.includes('Take数'),
    );
    await clickEl(takeCountLabel?.querySelector('input') ?? null);
    expect(localStorage.getItem('irodori:list-columns-v1')).toContain('"takeCount":false');

    // Select 2 rows and open BulkEditModal from toolbar
    const checkboxes = Array.from(
      view.container.querySelectorAll<HTMLInputElement>('tbody input[type="checkbox"]'),
    );
    await clickEl(checkboxes[0]);
    await clickEl(checkboxes[1]);
    await clickEl(findButtonByText(view.container, '一括編集 (2件)'));
    const openDialog = view.container.querySelector('dialog[open]');
    expect(openDialog).not.toBeNull();
    expect(openDialog?.textContent).toContain('一括編集');

    await view.unmount();
  });

  it('handles keyboard shortcuts and ignores them when focused in inputs or when a dialog is open', async () => {
    const view = await mountWorkspace();

    // Select first row (dc-1)
    const rows = Array.from(view.container.querySelectorAll('tbody tr'));
    await clickEl(rows[0]);

    // 'a' adopts playable Take 1
    await pressWindowKey('a');
    expect(api.adoptTake).toHaveBeenCalledWith('dc-1', 'take-1');

    // 'r' triggers retake
    await pressWindowKey('r');
    expect(api.retake).toHaveBeenCalledWith('dc-1', expect.objectContaining({ seed_mode: 'new' }));

    // '2' sets review status to hold
    await pressWindowKey('2');
    expect(api.updateTakeReview).toHaveBeenCalledWith('take-1', { review_status: 'hold' });

    // ']' cycles to take-2, then '3' sets review on take-2
    await pressWindowKey(']');
    await pressWindowKey('3');
    expect(api.updateTakeReview).toHaveBeenLastCalledWith('take-2', {
      review_status: 'needs_retake',
    });

    // 'j' steps down to second row (dc-2)
    await pressWindowKey('j');
    expect(api.listTakes).toHaveBeenCalledWith('dc-2');

    // 'k' steps back up to dc-1
    await pressWindowKey('k');

    // '?' opens shortcut help modal
    await pressWindowKey('?');
    expect(view.container.querySelector('dialog[open]')?.textContent).toContain(
      'キーボードショートカット',
    );

    // While dialog[open] exists, pressing 'r' must be ignored
    const retakeCallsBefore = vi.mocked(api.retake).mock.calls.length;
    await pressWindowKey('r');
    expect(vi.mocked(api.retake).mock.calls.length).toBe(retakeCallsBefore);

    // Close modal via close button
    await clickEl(
      view.container.querySelector('dialog[open] button[aria-label="閉じる"]') ??
        findButtonByText(view.container.querySelector('dialog[open]')!, '閉じる'),
    );

    // Focus search input -> pressing 'r' must be ignored
    const searchInput = view.container.querySelector<HTMLInputElement>('input[aria-label="セリフ検索"]')!;
    searchInput.focus();
    await pressWindowKey('r');
    expect(vi.mocked(api.retake).mock.calls.length).toBe(retakeCallsBefore);

    await view.unmount();
  });

  it('auto-saves inspector edits after 700ms debounce and flushes pending edits on row switch', async () => {
    vi.useFakeTimers();
    const view = await mountWorkspace();
    await act(async () => {
      await Promise.resolve();
    });

    const rows = Array.from(view.container.querySelectorAll('tbody tr'));
    await clickEl(rows[0]);
    await clickEl(findButtonByText(view.container, '詳細設定・辞書'));

    // Edit external_id input (or subtitle textarea) -> triggers markDirty
    const textareas = Array.from(view.container.querySelectorAll<HTMLTextAreaElement>('textarea'));
    expect(textareas.length).toBeGreaterThan(0);
    await setInputValue(textareas[0], '編集後のセリフです。');
    expect(api.updateDialogue).not.toHaveBeenCalled();

    // Advance 750ms -> debounced auto-save fires
    await act(async () => {
      vi.advanceTimersByTime(750);
      await Promise.resolve();
    });
    expect(api.updateDialogue).toHaveBeenCalledWith(
      'dlg-1',
      expect.objectContaining({ text: '編集後のセリフです。' }),
    );

    // Edit again and switch row before 700ms -> flushPendingSave fires immediately
    vi.mocked(api.updateDialogue).mockClear();
    await setInputValue(textareas[0], '行切替フラッシュテスト');
    expect(api.updateDialogue).not.toHaveBeenCalled();
    await clickEl(rows[1]);
    expect(api.updateDialogue).toHaveBeenCalledWith(
      'dlg-1',
      expect.objectContaining({ text: '行切替フラッシュテスト' }),
    );

    await view.unmount();
  });

  it('removes an issue tag when clicking its removable badge on TakeCard', async () => {
    vi.mocked(api.listTakes).mockResolvedValue([
      {
        ...SAMPLE_TAKES[0],
        issue_tags: ['読み間違い', 'その他: 語尾'],
      },
      SAMPLE_TAKES[1],
    ]);

    const view = await mountWorkspace();
    const rows = Array.from(view.container.querySelectorAll('tbody tr'));
    await clickEl(rows[0]);

    const removeBtn = view.container.querySelector<HTMLButtonElement>(
      'button[aria-label="問題タグ「読み間違い」を削除"]',
    );
    expect(removeBtn).not.toBeNull();

    await clickEl(removeBtn!);
    expect(api.updateTakeReview).toHaveBeenCalledWith('take-1', {
      issue_tags: ['その他: 語尾'],
    });

    await view.unmount();
  });
});
