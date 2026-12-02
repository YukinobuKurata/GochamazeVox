import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../api/client';
import {
  clickEl,
  findButtonByText,
  renderDom,
  setInputValue,
  setSelectValue,
  setupDomTestEnv,
} from '../../test/domHelpers';
import type { Character, GoogleSheetsStatus, TabularImportPreviewResponse } from '../../types/api';
import { ScriptImportModal } from './ScriptImportModal';

vi.mock('../../api/client', () => ({
  api: {
    listImportMappings: vi.fn().mockResolvedValue([]),
    listProjectImportSources: vi.fn().mockResolvedValue([]),
    getGoogleSheetsStatus: vi.fn(),
    previewTabularImport: vi.fn(),
    commitTabularImport: vi.fn(),
    inspectGoogleSheet: vi.fn(),
    fetchGoogleSheet: vi.fn(),
    createImportMapping: vi.fn(),
    deleteImportMapping: vi.fn(),
  },
}));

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
    presets: [],
  },
];

function makeSheetsStatus(connected: boolean): GoogleSheetsStatus {
  return {
    oauth_dir: 'C:/tmp/google_oauth',
    has_client_secret: connected,
    client_type: connected ? 'installed' : null,
    connected,
    token_expiry: null,
    scopes: connected ? ['https://www.googleapis.com/auth/spreadsheets.readonly'] : [],
    readonly_only: true,
    auth_flow_status: 'idle',
    auth_flow_error: null,
  };
}

function makePreview(canCommit = true): TabularImportPreviewResponse {
  return {
    detected_encoding: 'utf-8',
    detected_delimiter: 'tab',
    format_type: 'wide',
    header_row_index: 0,
    headers: ['id', 'text', 'speaker_a_caption'],
    column_mappings: [
      { column_index: 0, header: 'id', target: 'external_id', character_slug: null, character_field: null },
      { column_index: 1, header: 'text', target: 'text', character_slug: null, character_field: null },
      { column_index: 2, header: 'speaker_a_caption', target: 'character', character_slug: 'speaker_a', character_field: 'caption' },
    ],
    total_input_rows: 2,
    skipped_empty_rows: 0,
    duplicate_external_ids: [],
    sample_raw_rows: [
      ['0001', '新規セリフ', '明るく'],
      ['0002', '更新セリフ', '落ち着いて'],
    ],
    summary: {
      total_dialogues: 2,
      create_count: 1,
      update_count: 1,
      skip_count: 0,
      assignment_count: 2,
      error_count: canCommit ? 0 : 1,
      warning_count: 0,
      unknown_character_count: 0,
      diff_counts: {
        added: 1,
        text_changed: 1,
        settings_changed: 0,
        character_added: 0,
        metadata_only: 0,
        unchanged: 0,
        missing_in_source: 0,
      },
    },
    unknown_characters: [],
    errors: canCommit ? [] : [{ row_number: 2, severity: 'error', code: 'empty_text', message: '本文が空です' }],
    warnings: [],
    can_commit: canCommit,
    preview_rows: [
      {
        row_numbers: [2],
        action: 'create',
        diff_status: 'added',
        external_id: '0001',
        category: '導入',
        text: '新規セリフ',
        original_speaker: '',
        extra_metadata_keys: [],
        assignments: [{ character_slug: 'speaker_a', character_name: 'キャラクターA', resolution: 'matched', caption: '明るく' }],
      },
      {
        row_numbers: [3],
        action: 'update',
        diff_status: 'text_changed',
        external_id: '0002',
        category: '解説',
        text: '更新セリフ',
        original_speaker: '',
        extra_metadata_keys: [],
        assignments: [{ character_slug: 'speaker_a', character_name: 'キャラクターA', resolution: 'matched', caption: '落ち着いて' }],
      },
    ],
    total_preview_rows: 2,
    preview_truncated: false,
    missing_in_source: [],
    available_targets: {
      dialogue_fields: { external_id: 'ID', text: '本文' },
      long_fields: {},
      character_fields: { caption: 'Caption' },
    },
  };
}

describe('ScriptImportModal characterization tests', () => {
  const onClose = vi.fn();
  const onImported = vi.fn(async () => {});
  const onGoSettings = vi.fn();
  const onNotify = vi.fn();

  beforeEach(() => {
    setupDomTestEnv();
    vi.clearAllMocks();
    vi.mocked(api.listImportMappings).mockResolvedValue([]);
    vi.mocked(api.listProjectImportSources).mockResolvedValue([]);
    vi.mocked(api.getGoogleSheetsStatus).mockResolvedValue(makeSheetsStatus(false));
  });

  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('walks through Step 1 (TSV) -> Step 2 (Mapping) -> Step 3 (Filter & Commit)', async () => {
    vi.mocked(api.previewTabularImport).mockResolvedValue(makePreview(true));
    vi.mocked(api.commitTabularImport).mockResolvedValue({
      project_id: 'proj-1',
      format_type: 'wide',
      created_dialogues: 1,
      updated_dialogues: 1,
      skipped_dialogues: 0,
      upserted_assignments: 2,
      created_characters: [],
      auto_generation_started: false,
    });

    const view = await renderDom(
      <ScriptImportModal
        open
        projectId="proj-1"
        characters={CHARS}
        onClose={onClose}
        onImported={onImported}
        onGoSettings={onGoSettings}
        onNotify={onNotify}
      />,
    );

    // Step 1: Switch to TSV tab and paste content
    await clickEl(findButtonByText(view.container, 'TSV コピペ'));
    const textarea = view.container.querySelector<HTMLTextAreaElement>('textarea');
    await setInputValue(textarea, 'id\ttext\tspeaker_a_caption\n0001\t新規セリフ\t明るく');
    await clickEl(findButtonByText(view.container, '列マッピングへ進む'));

    expect(api.previewTabularImport).toHaveBeenCalledWith(
      'proj-1',
      expect.objectContaining({
        raw_text: expect.stringContaining('新規セリフ'),
        source_meta: expect.objectContaining({ source_type: 'tsv' }),
      }),
    );
    expect(view.container.textContent).toContain('検証プレビューへ進む');

    // Step 2: Advance to Step 3
    await clickEl(findButtonByText(view.container, '検証プレビューへ進む'));
    expect(view.container.textContent).toContain('新規セリフ: 1 件');
    expect(view.container.textContent).toContain('既存更新: 1 件');

    // Step 3: Filter by 'create' only -> 1 / 2 件表示
    await clickEl(findButtonByText(view.container, '新規 (1)'));
    expect(view.container.textContent).toContain('1 / 2 件表示');

    // Commit import
    await clickEl(findButtonByText(view.container, 'インポートを実行'));
    expect(api.commitTabularImport).toHaveBeenCalledWith(
      'proj-1',
      expect.objectContaining({
        format_type: 'wide',
        source_meta: expect.objectContaining({ source_type: 'tsv' }),
      }),
    );
    expect(onImported).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);

    await view.unmount();
  });

  it('blocks commit when preview has errors (can_commit=false) and shows Google Sheets unconnected guidance', async () => {
    vi.mocked(api.previewTabularImport).mockResolvedValue(makePreview(false));

    const view = await renderDom(
      <ScriptImportModal
        open
        projectId="proj-1"
        characters={CHARS}
        onClose={onClose}
        onImported={onImported}
        onGoSettings={onGoSettings}
        onNotify={onNotify}
      />,
    );

    // Google Sheets unconnected card -> navigate to settings
    await clickEl(findButtonByText(view.container, 'Google スプレッドシート'));
    expect(view.container.textContent).toContain('未連携');
    await clickEl(findButtonByText(view.container, '設定画面で Google 連携を設定する'));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onGoSettings).toHaveBeenCalledTimes(1);

    // TSV with error -> Step 3 commit button must be disabled
    await clickEl(findButtonByText(view.container, 'TSV コピペ'));
    await setInputValue(view.container.querySelector('textarea'), 'id\ttext\n0001\t');
    await clickEl(findButtonByText(view.container, '列マッピングへ進む'));
    await clickEl(findButtonByText(view.container, '検証プレビューへ進む'));
    const commitBtn = findButtonByText(view.container, 'インポートを実行');
    expect(commitBtn?.disabled).toBe(true);
    expect(view.container.textContent).toContain('本文が空です');

    await view.unmount();
  });

  it('fetches connected Google Sheet and allows changing duplicate policy in Step 2', async () => {
    vi.mocked(api.getGoogleSheetsStatus).mockResolvedValue(makeSheetsStatus(true));
    vi.mocked(api.inspectGoogleSheet).mockResolvedValue({
      spreadsheet_id: 'sheet-123',
      title: 'テスト台本シート',
      url_gid: 0,
      default_sheet_name: '本編',
      default_sheet_gid: 0,
      sheets: [{ sheet_id: 0, title: '本編', index: 0, row_count: 100, column_count: 16 }],
    });
    vi.mocked(api.fetchGoogleSheet).mockResolvedValue({
      spreadsheet_id: 'sheet-123',
      title: 'テスト台本シート',
      sheet_name: '本編',
      sheet_gid: 0,
      cell_range: '',
      resolved_range: '本編!A1:B2',
      row_count: 2,
      column_count: 2,
      rows: [
        ['id', 'text'],
        ['0001', 'シート本文'],
      ],
    });
    vi.mocked(api.previewTabularImport).mockResolvedValue(makePreview(true));

    const view = await renderDom(
      <ScriptImportModal
        open
        projectId="proj-1"
        characters={CHARS}
        onClose={onClose}
        onImported={onImported}
        onGoSettings={onGoSettings}
        onNotify={onNotify}
      />,
    );

    await clickEl(findButtonByText(view.container, 'Google スプレッドシート'));
    expect(view.container.textContent).toContain('Google 連携済');
    const urlInput = view.container.querySelector<HTMLInputElement>(
      'input[placeholder*="spreadsheets/d/"]',
    );
    await setInputValue(urlInput, 'https://docs.google.com/spreadsheets/d/sheet-123/edit#gid=0');
    await clickEl(findButtonByText(view.container, 'シート一覧を取得'));
    expect(api.inspectGoogleSheet).toHaveBeenCalled();

    await clickEl(findButtonByText(view.container, '列マッピングへ進む'));
    expect(api.fetchGoogleSheet).toHaveBeenCalledWith(
      expect.objectContaining({ sheet_name: '本編' }),
    );
    expect(api.previewTabularImport).toHaveBeenCalledWith(
      'proj-1',
      expect.objectContaining({
        source_meta: expect.objectContaining({ source_type: 'google_sheets' }),
      }),
    );

    // Change duplicate policy in Step 2 -> triggers re-preview
    const dupSelect = Array.from(view.container.querySelectorAll('select')).find((s) =>
      Array.from(s.options).some((o) => o.value === 'append_new'),
    );
    expect(dupSelect).not.toBeUndefined();
    await setSelectValue(dupSelect!, 'append_new');
    expect(api.previewTabularImport).toHaveBeenLastCalledWith(
      'proj-1',
      expect.objectContaining({ duplicate_policy: 'append_new' }),
    );

    await view.unmount();
  });
});
