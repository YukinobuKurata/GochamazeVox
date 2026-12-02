import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { Character, Dialogue, Project } from '../types/api';
import { PresetsView } from './PresetsView';
import { WorkspaceView } from './WorkspaceView';

// Mock API calls triggered on mount
vi.mock('../api/client', () => ({
  api: {
    listDialogues: vi.fn().mockResolvedValue([]),
    getEffectiveConfig: vi.fn().mockResolvedValue(null),
    listTakes: vi.fn().mockResolvedValue([]),
    listVariants: vi.fn().mockResolvedValue([]),
    listReadingOverrides: vi.fn().mockResolvedValue([]),
    listDictionaries: vi.fn().mockResolvedValue([]),
    listPresetDictionaries: vi.fn().mockResolvedValue([]),
    assignCharacter: vi.fn().mockResolvedValue({ id: 'dc-new' }),
    bulkAssignCharacters: vi.fn().mockResolvedValue({ created_ids: ['dc-new'], created_count: 1, skipped_count: 0 }),
    renameProjectCategory: vi.fn().mockResolvedValue({ old_category: '解説', new_category: '本編解説', updated_count: 1 }),
    reorderCharacters: vi.fn().mockResolvedValue([]),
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
  },
  mediaUrl: (p: string) => p,
  takeAudioUrl: (id: string) => `/api/v1/takes/${id}/audio`,
  variantAudioUrl: (id: string) => `/api/v1/variants/${id}/audio`,
  audioStreamUrl: (ref: { audioType: string; audioId: string }) =>
    ref.audioType === 'variant'
      ? `/api/v1/variants/${ref.audioId}/audio`
      : `/api/v1/takes/${ref.audioId}/audio`,
}));

function makePreset(id: string, charId: string, name: string, isDefault: boolean) {
  return {
    id,
    character_id: charId,
    name,
    is_default: isDefault,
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

const SAMPLE_CHARACTERS: Character[] = [
  {
    id: 'char-a',
    slug: 'speaker_a',
    name: 'キャラクターA',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [
      makePreset('preset-a1', 'char-a', 'Small 既定', true),
      makePreset('preset-a2', 'char-a', 'Large テスト', false),
    ],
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
    presets: [
      makePreset('preset-b1', 'char-b', 'キャラクターC 既定', true),
      makePreset('preset-b2', 'char-b', 'キャラクターC 別版', false),
    ],
  },
];

const SAMPLE_PROJECTS: Project[] = [
  {
    id: 'proj-1',
    name: 'テストプロジェクト',
    description: '',
    project_type: 'video_script',
    thumbnail_path: null,
    tags: [],
    output_dir: null,
    notes: '',
    default_settings: {},
    archived: false,
    created_at: '2026-11-30T00:00:00Z',
    updated_at: '2026-11-30T00:00:00Z',
  },
];

describe('WorkspaceView & PresetsView regression tests', () => {
  let container: HTMLDivElement;

  beforeEach(() => {
    (globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
    localStorage.clear();
    if (typeof HTMLDialogElement !== 'undefined') {
      if (!HTMLDialogElement.prototype.showModal) {
        HTMLDialogElement.prototype.showModal = function showModal() {
          this.setAttribute('open', '');
        };
      }
      if (!HTMLDialogElement.prototype.close) {
        HTMLDialogElement.prototype.close = function close() {
          this.removeAttribute('open');
        };
      }
    }
    container = document.createElement('div');
    document.body.appendChild(container);
  });

  afterEach(() => {
    container.remove();
  });

  it('transitions WorkspaceView from empty initial load to populated workspace without Rules-of-Hooks crash', async () => {
    const root = createRoot(container);
    const noopAsync = async () => {};
    const noop = () => {};

    await act(async () => {
      root.render(
        <WorkspaceView
          projects={[]}
          selectedProjectId={null}
          onSelectProject={noop}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={noop}
          characters={[]}
          diagnostics={null}
          queueSummary={null}
          queueRevision={0}
          onNotify={noop}
        />,
      );
    });

    // Transition to loaded projects & characters (this previously crashed with blank screen)
    await act(async () => {
      root.render(
        <WorkspaceView
          projects={SAMPLE_PROJECTS}
          selectedProjectId="proj-1"
          onSelectProject={noop}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={noop}
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          queueSummary={null}
          queueRevision={0}
          onNotify={noop}
        />,
      );
    });

    expect(container.querySelector('input[aria-label="セリフ検索"]')).not.toBeNull();
    await act(async () => {
      root.unmount();
    });
  });

  it('remembers selected preset per character when switching characters in PresetsView', async () => {
    const root = createRoot(container);
    const noopAsync = async () => {};
    const noop = () => {};

    await act(async () => {
      root.render(
        <PresetsView
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          onRefreshCharacters={noopAsync}
          onNotify={noop}
        />,
      );
    });

    const getPresetSelect = () =>
      container.querySelector('select[aria-label="プリセット選択"]') as HTMLSelectElement;
    expect(getPresetSelect().value).toBe('preset-a1');

    // Change char-a's preset to preset-a2
    await act(async () => {
      const sel = getPresetSelect();
      sel.value = 'preset-a2';
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(getPresetSelect().value).toBe('preset-a2');

    // Switch to char-b
    const items = Array.from(container.querySelectorAll('.list-item'));
    await act(async () => {
      items[1].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(getPresetSelect().value).toBe('preset-b1');

    // Switch back to char-a -> preset-a2 must STILL be selected!
    await act(async () => {
      items[0].dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(getPresetSelect().value).toBe('preset-a2');

    await act(async () => {
      root.unmount();
    });
  });

  it('preserves selected dialogue, settings tab, and checkboxes when queueRevision or onNotify updates', async () => {
    const sampleDialogues: Dialogue[] = [
      {
        id: 'dlg-1',
        project_id: 'proj-1',
        external_id: '0001',
        category: '',
        original_text: 'セリフ1',
        text: 'セリフ1',
        tts_text: null,
        original_speaker: '',
        scene_id: '',
        cut_id: '',
        sort_order: 10,
        order_index: 1,
        common_caption: null,
        common_speed: null,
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
            generation_status: 'not_generated',
            review_status: 'unreviewed',
            staleness_flags: [],
            selected_audio_type: null,
            selected_audio_id: null,
            take_count: 0,
          },
        ],
      },
    ];
    vi.mocked(api.listDialogues).mockResolvedValue(sampleDialogues);

    const root = createRoot(container);
    const noopAsync = async () => {};

    await act(async () => {
      root.render(
        <WorkspaceView
          projects={SAMPLE_PROJECTS}
          selectedProjectId="proj-1"
          onSelectProject={() => {}}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={() => {}}
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          queueSummary={null}
          queueRevision={0}
          onNotify={() => {}}
        />,
      );
    });

    // Click dialogue row -> selects dc-1 and opens settings tab (since take_count === 0)
    const row = container.querySelector('tbody tr') as HTMLTableRowElement;
    await act(async () => {
      row.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    expect(container.textContent).not.toContain('左の一覧からセリフを選択すると');

    // Simulate SSE job_started / job_completed: queueRevision increments AND brand-new onNotify reference
    await act(async () => {
      root.render(
        <WorkspaceView
          projects={SAMPLE_PROJECTS}
          selectedProjectId="proj-1"
          onSelectProject={() => {}}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={() => {}}
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          queueSummary={null}
          queueRevision={1}
          onNotify={() => {}}
        />,
      );
    });

    // Selection MUST still be preserved!
    expect(container.textContent).not.toContain('左の一覧からセリフを選択すると');
    const settingsTab = Array.from(container.querySelectorAll('[role="tab"]')).find((el) =>
      el.textContent?.includes('詳細設定・辞書'),
    );
    expect(settingsTab?.getAttribute('aria-selected')).toBe('true');

    // Switching to another project DOES reset selection
    await act(async () => {
      root.render(
        <WorkspaceView
          projects={SAMPLE_PROJECTS}
          selectedProjectId="proj-2"
          onSelectProject={() => {}}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={() => {}}
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          queueSummary={null}
          queueRevision={1}
          onNotify={() => {}}
        />,
      );
    });
    expect(container.textContent).toContain('左の一覧からセリフを選択すると');

    await act(async () => {
      root.unmount();
    });
  });

  it('switches to Matrix view, supports row/column bulk selection, category filter, and per-character summary', async () => {
    const matrixDialogues: Dialogue[] = [
      {
        id: 'dlg-1',
        project_id: 'proj-1',
        external_id: '0001',
        category: '導入',
        original_text: 'こんにちは！',
        text: 'こんにちは！',
        tts_text: null,
        original_speaker: '',
        scene_id: '',
        cut_id: '',
        sort_order: 10,
        order_index: 1,
        common_caption: null,
        common_speed: null,
        notes: '',
        assignments: [
          {
            id: 'dc-1a',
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
            generation_status: 'not_generated',
            review_status: 'unreviewed',
            staleness_flags: [],
            selected_audio_type: null,
            selected_audio_id: null,
            take_count: 0,
          },
          {
            id: 'dc-1b',
            dialogue_id: 'dlg-1',
            character_id: 'char-b',
            character_slug: 'speaker_c',
            character_name: '苔椿キャラクターC',
            character_thumbnail_path: null,
            preset_id: 'preset-b1',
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
            review_status: 'adopted',
            staleness_flags: [],
            selected_audio_type: 'take',
            selected_audio_id: 't-1',
            take_count: 1,
          },
        ],
      },
      {
        id: 'dlg-2',
        project_id: 'proj-1',
        external_id: '0002',
        category: '解説',
        original_text: 'なるほどね！',
        text: 'なるほどね！',
        tts_text: null,
        original_speaker: '',
        scene_id: '',
        cut_id: '',
        sort_order: 20,
        order_index: 2,
        common_caption: null,
        common_speed: null,
        notes: '',
        assignments: [
          {
            id: 'dc-2a',
            dialogue_id: 'dlg-2',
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
            generation_status: 'not_generated',
            review_status: 'unreviewed',
            staleness_flags: [],
            selected_audio_type: null,
            selected_audio_id: null,
            take_count: 0,
          },
        ],
      },
    ];
    vi.mocked(api.listDialogues).mockResolvedValue(matrixDialogues);

    const root = createRoot(container);
    const noopAsync = async () => {};

    await act(async () => {
      root.render(
        <WorkspaceView
          projects={SAMPLE_PROJECTS}
          selectedProjectId="proj-1"
          onSelectProject={() => {}}
          onRefreshProjects={noopAsync}
          onRefreshCharacters={noopAsync}
          onGoPresets={() => {}}
          characters={SAMPLE_CHARACTERS}
          diagnostics={null}
          queueSummary={null}
          queueRevision={0}
          onNotify={() => {}}
        />,
      );
    });

    // Switch to Matrix view
    const matrixBtn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('マトリックス'),
    );
    expect(matrixBtn).toBeDefined();
    await act(async () => {
      matrixBtn!.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });

    expect(container.querySelector('.matrix-table')).not.toBeNull();
    // Matrix table sits directly inside .scroll-area (no inner overflow trap breaking sticky header)
    expect(container.querySelector('.matrix-scroll-wrap')).toBeNull();
    // Clicking a cell opens inspector with editable category input
    const firstCell = container.querySelector('.matrix-cell') as HTMLTableCellElement;
    await act(async () => {
      firstCell.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const catInput = container.querySelector(
      'input[aria-label="セリフカテゴリー"]',
    ) as HTMLInputElement;
    expect(catInput).not.toBeNull();
    expect(catInput.value).toBe('導入');
    // Clicking the populated category input opens custom listbox with ALL project categories
    await act(async () => {
      catInput.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
    const comboMenu = container.querySelector('[aria-label="既存カテゴリー候補"]');
    expect(comboMenu).not.toBeNull();
    expect(comboMenu!.textContent).toContain('導入');
    expect(comboMenu!.textContent).toContain('解説');
    // Selecting '解説' updates the input immediately
    const kaisetsuOpt = Array.from(comboMenu!.querySelectorAll('[role="option"]')).find((el) =>
      el.textContent?.includes('解説'),
    ) as HTMLButtonElement;
    await act(async () => {
      kaisetsuOpt.click();
    });
    expect(catInput.value).toBe('解説');
    // Row 1 bulk checkbox selects both speaker_a & speaker_c -> total 2, per-character counts shown
    const row1Checkbox = container.querySelector(
      'input[aria-label="#1 の全表示キャラを選択"]',
    ) as HTMLInputElement;
    expect(row1Checkbox).not.toBeNull();
    await act(async () => {
      row1Checkbox.click();
    });
    expect(container.textContent).toContain('生成対象: 合計 2 件');
    expect(container.textContent).toContain('キャラクターA');
    expect(container.textContent).toContain('苔椿キャラクターC');

    // Filter by category '解説' -> Row 1 is hidden, so summary warns "うち表示外 2 件"
    const catSelect = container.querySelector(
      'select[aria-label="カテゴリー絞り込み"]',
    ) as HTMLSelectElement;
    expect(catSelect).not.toBeNull();
    await act(async () => {
      catSelect.value = '解説';
      catSelect.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(container.textContent).toContain('うち表示外 2 件');

    // Column bulk checkbox for speaker_a adds dc-2a -> total 3
    const speakerAColCheckbox = container.querySelector(
      'input[aria-label="キャラクターA 列を全選択"]',
    ) as HTMLInputElement;
    expect(speakerAColCheckbox).not.toBeNull();
    await act(async () => {
      speakerAColCheckbox.click();
    });
    expect(container.textContent).toContain('生成対象: 合計 3 件');

    // Bulk rename category '解説' -> '本編解説' from toolbar button & verify filter tracks new name
    const renameSpy = vi.spyOn(api, 'renameProjectCategory').mockResolvedValue({
      old_category: '解説',
      new_category: '本編解説',
      updated_count: 1,
    });
    const renameBtn = container.querySelector(
      'button[aria-label="カテゴリー名を一括変更"]',
    ) as HTMLButtonElement;
    expect(renameBtn).not.toBeNull();
    await act(async () => {
      renameBtn.click();
    });
    const newCatInput = container.querySelector(
      'input[aria-label="変更後のカテゴリー名"]',
    ) as HTMLInputElement;
    expect(newCatInput).not.toBeNull();
    expect(newCatInput.value).toBe('解説');
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(
        HTMLInputElement.prototype,
        'value',
      )?.set;
      setter?.call(newCatInput, '本編解説');
      newCatInput.dispatchEvent(new Event('input', { bubbles: true }));
    });
    const execRenameBtn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('一括変更を実行'),
    );
    expect(execRenameBtn).toBeDefined();
    await act(async () => {
      execRenameBtn!.click();
    });
    expect(renameSpy).toHaveBeenCalledWith('proj-1', '解説', '本編解説');

    await act(async () => {
      root.unmount();
    });
  });
});
