import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import {
  clickEl,
  findButtonByText,
  renderDom,
  setInputValue,
  setupDomTestEnv,
} from '../test/domHelpers';
import type { Character } from '../types/api';
import { PresetsView } from './PresetsView';

vi.mock('../api/client', () => ({
  api: {
    listDictionaries: vi.fn().mockResolvedValue([]),
    createCharacter: vi.fn(),
    updateCharacter: vi.fn(),
    reorderCharacters: vi.fn().mockResolvedValue([]),
    createPreset: vi.fn(),
    updatePreset: vi.fn(),
    duplicatePreset: vi.fn(),
    deletePreset: vi.fn().mockResolvedValue({ ok: true }),
    previewSynthesize: vi.fn(),
    bootstrapLocalDefaults: vi.fn(),
    listAudioAssets: vi.fn().mockResolvedValue([]),
  },
  mediaUrl: (p: string) => `/api/v1/files/media?path=${encodeURIComponent(p)}`,
}));

function makePreset(
  id: string,
  charId: string,
  name: string,
  isDefault: boolean,
  loraCompat: 'unset' | 'ok' | 'mismatch' = 'unset',
) {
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
    lora_adapter_path: loraCompat === 'mismatch' ? 'C:/models/large-lora' : null,
    lora_enabled: true,
    base_caption: '明るく',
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
      lora_adapter_status: loraCompat === 'mismatch' ? ('ok' as const) : ('unset' as const),
      lora_compat_status: loraCompat,
      lora_compat_message: loraCompat === 'mismatch' ? 'Large用LoRAのためSmallと不一致です' : '',
      lora_expected_family: loraCompat === 'mismatch' ? 'Large' : null,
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
    presets: [
      makePreset('preset-a1', 'char-a', 'Small 既定', true, 'mismatch'),
      makePreset('preset-a2', 'char-a', 'Small 別版', false),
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
    presets: [makePreset('preset-b1', 'char-b', 'キャラクターC 既定', true)],
  },
];

describe('PresetsView characterization tests', () => {
  const onRefreshCharacters = vi.fn(async () => {});
  const onNotify = vi.fn();

  beforeEach(() => {
    setupDomTestEnv();
    vi.clearAllMocks();
    vi.mocked(api.listDictionaries).mockResolvedValue([]);
  });

  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('creates character, reorders characters, creates/duplicates/deletes/saves preset, and runs audition preview', async () => {
    vi.mocked(api.createCharacter).mockResolvedValue({
      ...CHARS[0],
      id: 'char-c',
      slug: 'speaker_b',
      name: '傘音',
      presets: [],
    });
    vi.mocked(api.createPreset).mockResolvedValue(
      makePreset('preset-a3', 'char-a', 'ナレーション用', false),
    );
    vi.mocked(api.duplicatePreset).mockResolvedValue(
      makePreset('preset-a-dup', 'char-a', 'Small 既定 (複製)', false),
    );
    vi.mocked(api.updatePreset).mockResolvedValue(CHARS[0].presets[0]);
    vi.mocked(api.previewSynthesize).mockResolvedValue({
      preview_id: 'prev-1',
      file_path: 'C:/tmp/preview.wav',
      duration_ms: 1500,
      used_seed: 42,
      elapsed_sec: 0.4,
      resolved_tts_text: '試し読みテキスト',
      final_caption: '明るく',
      is_mock: true,
    });

    const view = await renderDom(
      <PresetsView
        characters={CHARS}
        diagnostics={null}
        onRefreshCharacters={onRefreshCharacters}
        onNotify={onNotify}
      />,
    );

    // LoRA mismatch warning banner renders for preset-a1
    expect(view.container.textContent).toContain('ベースモデルと LoRA の系統（Small / Large）が一致していません');

    // Reorder char-a down
    await clickEl(view.container.querySelector('button[aria-label="キャラクターA を下へ移動"]'));
    expect(api.reorderCharacters).toHaveBeenCalledWith(['char-b', 'char-a']);

    // Open New Character modal and register
    await clickEl(findButtonByText(view.container, '追加'));
    const charDialog = view.container.querySelector('dialog[open]')!;
    const charInputs = Array.from(charDialog.querySelectorAll('input'));
    await setInputValue(charInputs[0], 'speaker_b');
    await setInputValue(charInputs[1], '傘音');
    await clickEl(findButtonByText(charDialog, '登録'));
    expect(api.createCharacter).toHaveBeenCalledWith({ slug: 'speaker_b', name: '傘音' });

    // Create preset
    await clickEl(findButtonByText(view.container, '新規'));
    const presetDialog = view.container.querySelector('dialog[open]')!;
    await setInputValue(presetDialog.querySelector('input'), 'ナレーション用');
    await clickEl(findButtonByText(presetDialog, '作成'));
    expect(api.createPreset).toHaveBeenCalledWith(
      'char-a',
      expect.objectContaining({ name: 'ナレーション用' }),
    );

    // Duplicate preset
    await clickEl(findButtonByText(view.container, '複製'));
    expect(api.duplicatePreset).toHaveBeenCalledWith('preset-a1');

    // Save preset
    await clickEl(findButtonByText(view.container, '保存'));
    expect(api.updatePreset).toHaveBeenCalledWith(
      'preset-a1',
      expect.objectContaining({ name: 'Small 既定' }),
    );

    // Run live preview synthesis -> saves preset first then calls previewSynthesize
    vi.mocked(api.updatePreset).mockClear();
    await clickEl(findButtonByText(view.container, '設定を保存して試し読み生成'));
    expect(api.updatePreset).toHaveBeenCalledWith('preset-a1', expect.any(Object));
    expect(api.previewSynthesize).toHaveBeenCalledWith(
      expect.objectContaining({ preset_id: 'preset-a1', apply_dictionary: true }),
    );
    expect(view.container.querySelector('audio')).not.toBeNull();

    // Delete preset via confirmation modal
    await clickEl(findButtonByText(view.container, '削除'));
    const delDialog = view.container.querySelector('dialog[open]')!;
    await clickEl(findButtonByText(delDialog, '削除する'));
    expect(api.deletePreset).toHaveBeenCalledWith('preset-a1');

    await view.unmount();
  });
});
