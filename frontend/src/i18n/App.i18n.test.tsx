import { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { App } from '../App';
import {
  MockEventSource,
  clickEl,
  findButtonByText,
  renderDom,
  setupDomTestEnv,
} from '../test/domHelpers';
import type { Character, DiagnosticsResponse, Project } from '../types/api';
import { LOCALE_STORAGE_KEY } from './locale';

vi.mock('../api/client', () => ({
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
    listJobs: vi.fn().mockResolvedValue({
      jobs: [],
      summary: {
        queued: 0,
        running: 0,
        completed: 0,
        failed: 0,
        interrupted: 0,
        cancelled: 0,
        paused: false,
        engine: { name: 'mock', worker_running: false, loaded_model: null, is_mock: true },
      },
    }),
    getSettings: vi.fn().mockResolvedValue({}),
    listBackups: vi.fn().mockResolvedValue({
      backups: [],
      estimate: {
        db_bytes: 0,
        takes_bytes: 0,
        variants_bytes: 0,
        total_with_audio_bytes: 0,
        db_only_bytes: 0,
      },
      auto_backup: { enabled: true, max_generations: 10 },
    }),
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
    getGoogleSheetsStatus: vi
      .fn()
      .mockResolvedValue({ connected: false, has_credentials: false, scopes: [] }),
    searchLibraryAudio: vi.fn().mockResolvedValue({ items: [], total: 0, categories: [] }),
    listAudioAssets: vi.fn().mockResolvedValue([]),
    listDictionaryConflicts: vi.fn().mockResolvedValue({
      conflict_count: 0,
      duplicate_count: 0,
      conflicts: [],
      duplicates: [],
    }),
    listDictionaryEntries: vi.fn().mockResolvedValue([]),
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
    name: 'Demo Project',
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

const SAMPLE_CHARS: Character[] = [
  {
    id: 'char-a',
    slug: 'speaker_a',
    name: 'Speaker A',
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
  version: '0.6.0',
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

function stubNavigatorLanguages(language: string, languages: string[] = [language]) {
  Object.defineProperty(window.navigator, 'language', {
    configurable: true,
    value: language,
  });
  Object.defineProperty(window.navigator, 'languages', {
    configurable: true,
    value: languages,
  });
}

describe('App bilingual i18n (JA / EN) integration', () => {
  const OriginalEventSource = globalThis.EventSource;

  beforeEach(() => {
    setupDomTestEnv();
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
    localStorage.clear();
  });

  it('auto-detects English from navigator.language and renders all 6 tabs in English', async () => {
    stubNavigatorLanguages('en-US', ['en-US', 'en']);
    const view = await renderDom(<App />);

    expect(document.documentElement.lang).toBe('en');
    expect(view.container.textContent).toContain('Dialogues');
    expect(view.container.textContent).toContain('Library');
    expect(view.container.textContent).toContain('Presets (1)');
    expect(view.container.textContent).toContain('Dictionary');
    expect(view.container.textContent).toContain('Queue');
    expect(view.container.textContent).toContain('Settings');

    // Switch through all tabs in English mode
    await clickEl(findButtonByText(view.container, 'Library'));
    expect(api.searchLibraryAudio).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, 'Presets (1)'));
    expect(view.container.textContent).toContain('Characters (1)');

    await clickEl(findButtonByText(view.container, 'Dictionary'));
    expect(api.listDictionaries).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, 'Queue'));
    expect(api.listJobs).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, 'Settings'));
    expect(api.getSettings).toHaveBeenCalled();
    expect(view.container.textContent).toContain('Display Language');
    expect(view.container.textContent).toContain('Browser Auto');

    // Open New Project modal in English
    await clickEl(view.container.querySelector('button[aria-label="Create new project"]'));
    const dialog = view.container.querySelector('dialog[open]');
    expect(dialog?.textContent).toContain('Create New Project');

    await view.unmount();
  });

  it('toggles JA / EN via topbar button, persists to localStorage, and syncs across tabs', async () => {
    stubNavigatorLanguages('ja-JP', ['ja-JP', 'ja']);
    const view = await renderDom(<App />);

    // Initial auto-detected Japanese
    expect(document.documentElement.lang).toBe('ja');
    expect(view.container.textContent).toContain('セリフ・音声生成');
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBeNull();

    // Click topbar JA / EN toggle -> switches to English and persists
    const toggleBtn = view.container.querySelector('[data-testid="language-toggle"]');
    expect(toggleBtn).not.toBeNull();
    await clickEl(toggleBtn);

    expect(document.documentElement.lang).toBe('en');
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe('en');
    expect(view.container.textContent).toContain('Dialogues');

    // Cross-tab sync via StorageEvent -> switches back to Japanese
    await act(async () => {
      localStorage.setItem(LOCALE_STORAGE_KEY, 'ja');
      window.dispatchEvent(
        new StorageEvent('storage', {
          key: LOCALE_STORAGE_KEY,
          newValue: 'ja',
        }),
      );
    });

    expect(document.documentElement.lang).toBe('ja');
    expect(view.container.textContent).toContain('セリフ・音声生成');

    await view.unmount();
  });
});
