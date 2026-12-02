import { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api/client';
import { App } from './App';
import {
  clickEl,
  findButtonByText,
  MockEventSource,
  renderDom,
  setInputValue,
  setupDomTestEnv,
} from './test/domHelpers';
import type { Character, DiagnosticsResponse, Project } from './types/api';

vi.mock('./api/client', () => ({
  api: {
    listProjects: vi.fn().mockResolvedValue([]),
    listCharacters: vi.fn().mockResolvedValue([]),
    getDiagnostics: vi.fn().mockResolvedValue(null),
    createProject: vi.fn(),
    updateProject: vi.fn(),
    duplicateProject: vi.fn(),
    deleteProject: vi.fn(),
    listDictionaries: vi.fn().mockResolvedValue([]),
    listProjectDictionaries: vi.fn().mockResolvedValue([]),
    updateProjectDictionaries: vi.fn().mockResolvedValue([]),
    listDialogues: vi.fn().mockResolvedValue([]),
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
    listJobs: vi.fn().mockResolvedValue({ jobs: [], summary: { queued: 0, running: 0, completed: 0, failed: 0, interrupted: 0, cancelled: 0, paused: false, engine: { name: 'mock', worker_running: false, loaded_model: null, is_mock: true } } }),
    getSettings: vi.fn().mockResolvedValue({}),
    listBackups: vi.fn().mockResolvedValue({ backups: [], estimate: { db_bytes: 0, takes_bytes: 0, variants_bytes: 0, total_with_audio_bytes: 0, db_only_bytes: 0 }, auto_backup: { enabled: true, max_generations: 10 } }),
    getSystemIntegrity: vi.fn().mockResolvedValue({
      db_ok: true,
      db_messages: ['ok'],
      foreign_key_ok: true,
      foreign_key_violations: 0,
      disk: {
        total_bytes: 100_000_000_000,
        used_bytes: 50_000_000_000,
        free_bytes: 50_000_000_000,
        min_free_bytes: 500_000_000,
        low_space_warning: false,
      },
      storage: {
        cache_previews: { files: 0, bytes: 0 },
        cache_waveforms: { files: 0, bytes: 0 },
      },
      audio_check: {
        total_takes: 0,
        missing_takes: 0,
        incomplete_takes: 0,
        total_variants: 0,
        missing_variants: 0,
        incomplete_variants: 0,
        issues: [],
      },
      orphan_tmp_files: { count: 0, bytes: 0 },
    }),
    getSystemLogs: vi.fn().mockResolvedValue({ lines: [], log_path: '', exists: false }),
    getGoogleSheetsStatus: vi.fn().mockResolvedValue({ connected: false, has_credentials: false, scopes: [] }),
    searchLibraryAudio: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listAudioAssets: vi.fn().mockResolvedValue([]),
    listDictionaryConflicts: vi.fn().mockResolvedValue({ exact_duplicates: [], cross_dictionary: [], total_conflicts: 0 }),
    listDictionaryEntries: vi.fn().mockResolvedValue([]),
    openProjectOutputFolder: vi.fn().mockResolvedValue({ ok: true, created: false, path: 'C:/tmp' }),
  },
  mediaUrl: (p: string) => p,
  takeAudioUrl: (id: string) => `/api/v1/takes/${id}/audio`,
  variantAudioUrl: (id: string) => `/api/v1/variants/${id}/audio`,
  audioAssetUrl: (id: string) => `/api/v1/audio-assets/${id}/audio`,
  audioStreamUrl: (ref: { audioType: string; audioId: string }) =>
    `/api/v1/${ref.audioType}s/${ref.audioId}/audio`,
  audioWaveformUrl: (ref: { audioType: string; audioId: string }) =>
    `/api/v1/${ref.audioType}s/${ref.audioId}/waveform`,
}));

const SAMPLE_PROJECTS: Project[] = [
  {
    id: 'proj-1',
    name: 'メイン企画',
    description: 'テスト説明',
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

const SAMPLE_CHARS: Character[] = [
  {
    id: 'char-a',
    slug: 'speaker_a',
    name: 'キャラクターA',
    thumbnail_path: null,
    description: '',
    tags: [],
    notes: '',
    archived: false,
    presets: [],
  },
];

const SAMPLE_DIAG: DiagnosticsResponse = {
  app_name: 'GochamazeVox',
  version: '0.5.0',
  user_data_dir: 'C:/tmp/user-data',
  db_path: 'C:/tmp/user-data/database/irodori_studio.db',
  ffmpeg: { available: true, path: 'ffmpeg', version: '7.0' },
  engine_status: {
    name: 'mock',
    worker_running: true,
    loaded_model: 'Aratako/Irodori-TTS-v4.1-Small',
    is_mock: true,
  },
  engine_capabilities: { notes: [] },
  worker_probe: null,
  worker_probe_error: null,
  known_models: [],
  style_emojis: [],
  paths_check: {},
  local_defaults_available: false,
};

describe('App characterization tests', () => {
  const OriginalEventSource = globalThis.EventSource;

  beforeEach(() => {
    setupDomTestEnv();
    localStorage.setItem('ui-locale', 'ja');
    vi.clearAllMocks();
    MockEventSource.instances = [];
    (globalThis as Record<string, unknown>).EventSource = MockEventSource;
    vi.mocked(api.listProjects).mockResolvedValue(SAMPLE_PROJECTS);
    vi.mocked(api.listCharacters).mockResolvedValue(SAMPLE_CHARS);
    vi.mocked(api.getDiagnostics).mockResolvedValue(SAMPLE_DIAG);
  });

  afterEach(() => {
    (globalThis as Record<string, unknown>).EventSource = OriginalEventSource;
    document.body.innerHTML = '';
  });

  it('loads initial data, connects SSE, updates queue progress/VRAM, and switches tabs', async () => {
    const view = await renderDom(<App />);

    expect(api.listProjects).toHaveBeenCalledTimes(1);
    expect(api.listCharacters).toHaveBeenCalledTimes(1);
    expect(api.getDiagnostics).toHaveBeenCalledWith(false);
    expect(MockEventSource.instances).toHaveLength(1);
    expect(MockEventSource.instances[0].url).toBe('/api/v1/events');

    // Emit SSE queue_state with active job + VRAM telemetry
    await act(async () => {
      MockEventSource.instances[0].emit('queue_state', {
        summary: {
          queued: 2,
          running: 1,
          completed: 0,
          failed: 0,
          interrupted: 0,
          cancelled: 0,
          paused: false,
          engine: {
            name: 'local',
            worker_running: true,
            loaded_model: 'Aratako/Irodori-TTS-v4.1-Small',
            is_mock: true,
            vram: { cuda_available: true, allocated_mib: 4096, total_mib: 24576 },
          },
        },
      });
    });

    expect(view.container.textContent).toContain('MOCK');
    expect(view.container.textContent).toContain('1/3');
    expect(view.container.textContent).toContain('4096/24576M');
    expect(view.container.textContent).toContain('Irodori-TTS-v4.1-Small');

    // Switch across main tabs
    await clickEl(findButtonByText(view.container, 'プリセット (1)'));
    expect(view.container.textContent).toContain('キャラクター (1)');

    await clickEl(findButtonByText(view.container, 'キュー'));
    expect(api.listJobs).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, '読み上げ辞書'));
    expect(api.listDictionaries).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, '設定・診断'));
    expect(api.getSettings).toHaveBeenCalled();

    await view.unmount();
    expect(MockEventSource.instances[0].closed).toBe(true);
  });

  it('supports creating, duplicating, and deleting projects via topbar modals', async () => {
    const createdProj: Project = {
      ...SAMPLE_PROJECTS[0],
      id: 'proj-2',
      name: '新規案件',
    };
    vi.mocked(api.createProject).mockImplementation(async () => {
      vi.mocked(api.listProjects).mockResolvedValue([...SAMPLE_PROJECTS, createdProj]);
      return createdProj;
    });
    const dupProj: Project = {
      ...SAMPLE_PROJECTS[0],
      id: 'proj-3',
      name: '新規案件 (複製)',
    };
    vi.mocked(api.duplicateProject).mockImplementation(async () => {
      vi.mocked(api.listProjects).mockResolvedValue([...SAMPLE_PROJECTS, createdProj, dupProj]);
      return {
        project: dupProj,
        imported_dialogues: 2,
        imported_assignments: 2,
        created_characters: [],
      };
    });
    vi.mocked(api.deleteProject).mockResolvedValue({ deleted: true });

    const view = await renderDom(<App />);

    // Create new project
    await clickEl(view.container.querySelector('button[aria-label="新規プロジェクト作成"]'));
    const newDialog = view.container.querySelector('dialog[open]')!;
    await setInputValue(newDialog.querySelector('input'), '新規案件');
    await clickEl(findButtonByText(newDialog, '作成'));
    expect(api.createProject).toHaveBeenCalledWith({
      name: '新規案件',
      project_type: 'video_script',
    });
    expect(view.container.textContent).toContain('プロジェクト「新規案件」を作成しました');

    // Duplicate project (via compact project actions menu)
    await clickEl(view.container.querySelector('button[aria-label="プロジェクト操作メニュー"]'));
    await clickEl(findButtonByText(view.container, 'プロジェクトを複製'));
    const dupDialog = view.container.querySelector('dialog[open]')!;
    await clickEl(findButtonByText(dupDialog, '複製する'));
    expect(api.duplicateProject).toHaveBeenCalledWith('proj-2', expect.any(String));

    // Delete project (currently selected proj-3)
    await clickEl(view.container.querySelector('button[aria-label="プロジェクト操作メニュー"]'));
    await clickEl(findButtonByText(view.container, 'プロジェクトを削除'));
    const delDialog = view.container.querySelector('dialog[open]')!;
    await clickEl(findButtonByText(delDialog, 'このプロジェクトを削除'));
    expect(api.deleteProject).toHaveBeenCalledWith('proj-3');

    await view.unmount();
  });
});
