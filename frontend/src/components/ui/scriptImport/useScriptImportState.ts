import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { api } from '../../../api/client';
import { useI18n } from '../../../i18n';
import type {
  Character,
  ColumnMappingRule,
  GoogleSheetsInspectResponse,
  GoogleSheetsStatus,
  ImportMappingPreset,
  ImportSourceRecord,
  TabularImportPreviewResponse,
} from '../../../types/api';
import { buildTimestampedExportFilename, downloadJsonFile } from '../../../utils/format';
import {
  arrayBufferToBase64,
  decodeMappingValue,
  type CsvEncoding,
  type DuplicatePolicy,
  type FormatType,
  type LoadedSource,
  type PreviewActionFilter,
  type SourceMatchMode,
  type SourceTab,
  type WizardStep,
} from './types';

interface UseScriptImportStateArgs {
  open: boolean;
  projectId: string | null;
  characters: Character[];
  onClose: () => void;
  onImported: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function useScriptImportState({
  open,
  projectId,
  characters,
  onClose,
  onImported,
  onNotify,
}: UseScriptImportStateArgs) {
  const { t } = useI18n();
  const [step, setStep] = useState<WizardStep>(1);
  const [sourceTab, setSourceTab] = useState<SourceTab>('csv');

  // Step 1: CSV state
  const csvFileInputRef = useRef<HTMLInputElement | null>(null);
  const [csvFileName, setCsvFileName] = useState('');
  const [csvBase64, setCsvBase64] = useState<string | null>(null);
  const [csvEncoding, setCsvEncoding] = useState<CsvEncoding>('auto');
  const [csvDragOver, setCsvDragOver] = useState(false);

  // Step 1: TSV state
  const [tsvText, setTsvText] = useState('');

  // Step 1: Google Sheets state
  const [sheetsStatus, setSheetsStatus] = useState<GoogleSheetsStatus | null>(null);
  const [sheetsUrl, setSheetsUrl] = useState('');
  const [sheetsInspect, setSheetsInspect] = useState<GoogleSheetsInspectResponse | null>(null);
  const [selectedSheetName, setSelectedSheetName] = useState('');
  const [cellRange, setCellRange] = useState('');
  const [inspectingSheet, setInspectingSheet] = useState(false);
  const [fetchingSheet, setFetchingSheet] = useState(false);
  const [importSources, setImportSources] = useState<ImportSourceRecord[]>([]);

  // Loaded data shared across steps 2 & 3
  const [loadedSource, setLoadedSource] = useState<LoadedSource | null>(null);

  // Step 2: Mapping & options
  const [presets, setPresets] = useState<ImportMappingPreset[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState<string>('');
  const [formatType, setFormatType] = useState<FormatType>('auto');
  const [headerRowIndex, setHeaderRowIndex] = useState<number | null>(0);
  const [columnMappings, setColumnMappings] = useState<ColumnMappingRule[] | null>(null);
  const [duplicatePolicy, setDuplicatePolicy] = useState<DuplicatePolicy>('skip_existing');
  const [unknownCharActions, setUnknownCharActions] = useState<
    Record<string, Record<string, unknown>>
  >({});
  const [defaultCharIds, setDefaultCharIds] = useState<string[]>([]);
  const [zeroPadNumericIds, setZeroPadNumericIds] = useState(true);
  const [sourceMatchMode, setSourceMatchMode] = useState<SourceMatchMode>('prefer_same_source');
  const [matchImportSourceId, setMatchImportSourceId] = useState<string>('');

  // Mapping preset save UI
  const [newPresetName, setNewPresetName] = useState('');
  const [savingPreset, setSavingPreset] = useState(false);
  const mappingJsonInputRef = useRef<HTMLInputElement | null>(null);

  // Preview & Commit state
  const [preview, setPreview] = useState<TabularImportPreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewActionFilter, setPreviewActionFilter] = useState<PreviewActionFilter>('all');
  const [previewSearch, setPreviewSearch] = useState('');

  const loadAuxData = useCallback(async () => {
    if (!projectId) return;
    try {
      const [mList, sList, gsStatus] = await Promise.all([
        api.listImportMappings(),
        api.listProjectImportSources(projectId),
        api.getGoogleSheetsStatus(),
      ]);
      setPresets(mList);
      setImportSources(sList);
      setSheetsStatus(gsStatus);
    } catch {
      // non-fatal during open
    }
  }, [projectId]);

  // Reset state cleanly when modal opens
  useEffect(() => {
    if (!open) return;
    setStep(1);
    setCsvFileName('');
    setCsvBase64(null);
    setCsvEncoding('auto');
    setTsvText('');
    setSheetsInspect(null);
    setLoadedSource(null);
    setSelectedPresetId('');
    setFormatType('auto');
    setHeaderRowIndex(0);
    setColumnMappings(null);
    setDuplicatePolicy('skip_existing');
    setUnknownCharActions({});
    setDefaultCharIds([]);
    setZeroPadNumericIds(true);
    setSourceMatchMode('prefer_same_source');
    setMatchImportSourceId('');
    setPreview(null);
    setPreviewError(null);
    setPreviewActionFilter('all');
    setPreviewSearch('');
    setNewPresetName('');
    void loadAuxData();
  }, [open, projectId, loadAuxData]);

  const runPreview = useCallback(
    async (
      source: LoadedSource,
      opts?: {
        formatType?: FormatType;
        headerRowIndex?: number | null;
        columnMappings?: ColumnMappingRule[] | null;
        presetId?: string | null;
        duplicatePolicy?: DuplicatePolicy;
        unknownCharActions?: Record<string, Record<string, unknown>>;
        defaultCharIds?: string[];
        zeroPadNumericIds?: boolean;
        encoding?: CsvEncoding;
        sourceMatchMode?: SourceMatchMode;
        matchImportSourceId?: string;
      },
    ): Promise<TabularImportPreviewResponse | null> => {
      if (!projectId) return null;
      setLoadingPreview(true);
      setPreviewError(null);
      try {
        const res = await api.previewTabularImport(projectId, {
          raw_text: source.rawText ?? null,
          file_content_base64: source.fileContentBase64 ?? null,
          rows: source.rows ?? null,
          encoding: opts?.encoding ?? csvEncoding,
          delimiter: source.sourceType === 'tsv' ? 'tsv' : 'auto',
          format_type: opts?.formatType ?? formatType,
          header_row_index:
            opts?.headerRowIndex !== undefined ? opts.headerRowIndex : headerRowIndex,
          column_mappings:
            opts?.columnMappings !== undefined ? opts.columnMappings : columnMappings,
          preset_id: opts?.presetId !== undefined ? opts.presetId : selectedPresetId || null,
          duplicate_policy: opts?.duplicatePolicy ?? duplicatePolicy,
          unknown_character_actions: opts?.unknownCharActions ?? unknownCharActions,
          default_character_ids: opts?.defaultCharIds ?? defaultCharIds,
          zero_pad_numeric_ids:
            opts?.zeroPadNumericIds !== undefined ? opts.zeroPadNumericIds : zeroPadNumericIds,
          source_meta: {
            source_type: source.sourceType,
            source_identifier: source.sourceIdentifier,
            sheet_name: source.sheetName ?? null,
            sheet_gid: source.sheetGid ?? null,
            cell_range: source.cellRange ?? null,
            metadata: source.metadata ?? {},
          },
          match_import_source_id:
            (opts?.matchImportSourceId !== undefined
              ? opts.matchImportSourceId
              : matchImportSourceId) || null,
          source_match_mode: opts?.sourceMatchMode ?? sourceMatchMode,
        });
        setPreview(res);
        setFormatType(res.format_type);
        setColumnMappings(res.column_mappings);
        return res;
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        setPreviewError(msg);
        onNotify(msg, true);
        return null;
      } finally {
        setLoadingPreview(false);
      }
    },
    [
      projectId,
      csvEncoding,
      formatType,
      headerRowIndex,
      columnMappings,
      selectedPresetId,
      duplicatePolicy,
      unknownCharActions,
      defaultCharIds,
      zeroPadNumericIds,
      sourceMatchMode,
      matchImportSourceId,
      onNotify,
    ],
  );

  const handleCsvFileSelected = async (file: File) => {
    try {
      const buf = await file.arrayBuffer();
      const b64 = arrayBufferToBase64(buf);
      setCsvFileName(file.name);
      setCsvBase64(b64);
    } catch (err) {
      onNotify(t('modal.scriptImport.state.fileReadError', { error: String(err) }), true);
    }
  };

  const handleCsvInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (file) void handleCsvFileSelected(file);
  };

  const handleCsvDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setCsvDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleCsvFileSelected(file);
  };

  const handleInspectSheet = async (urlOverride?: string) => {
    const target = (urlOverride ?? sheetsUrl).trim();
    if (!target) {
      onNotify(t('modal.scriptImport.state.enterSheetsUrl'), true);
      return;
    }
    setInspectingSheet(true);
    try {
      const res = await api.inspectGoogleSheet(target);
      setSheetsInspect(res);
      setSelectedSheetName(res.default_sheet_name ?? res.sheets[0]?.title ?? '');
      onNotify(
        t('modal.scriptImport.state.sheetsInspectedNotify', {
          title: res.title,
          count: res.sheets.length,
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setInspectingSheet(false);
    }
  };

  const loadInitialPreviewForSource = async (src: LoadedSource) => {
    setLoadedSource(src);
    const res = await runPreview(src, {
      formatType: 'auto',
      headerRowIndex: 0,
      columnMappings: null,
      presetId: null,
      unknownCharActions: {},
    });
    if (res) setStep(2);
  };

  const handleProceedFromStep1 = async () => {
    if (!projectId) return;
    if (sourceTab === 'csv') {
      if (!csvBase64) {
        onNotify(t('modal.scriptImport.state.selectCsvFile'), true);
        return;
      }
      await loadInitialPreviewForSource({
        sourceType: 'csv',
        sourceIdentifier: csvFileName || 'upload.csv',
        fileContentBase64: csvBase64,
      });
      return;
    }

    if (sourceTab === 'tsv') {
      if (!tsvText.trim()) {
        onNotify(t('modal.scriptImport.state.enterTsvData'), true);
        return;
      }
      await loadInitialPreviewForSource({
        sourceType: 'tsv',
        sourceIdentifier: 'clipboard_tsv',
        rawText: tsvText,
      });
      return;
    }

    // Google Sheets
    const targetUrl = sheetsUrl.trim();
    if (!targetUrl) {
      onNotify(t('modal.scriptImport.state.enterSheetsUrl'), true);
      return;
    }
    setFetchingSheet(true);
    try {
      const fetched = await api.fetchGoogleSheet({
        url_or_id: targetUrl,
        sheet_name: selectedSheetName.trim() || null,
        cell_range: cellRange.trim() || null,
        project_id: projectId,
      });
      await loadInitialPreviewForSource({
        sourceType: 'google_sheets',
        sourceIdentifier: fetched.spreadsheet_id,
        rows: fetched.rows,
        sheetName: fetched.sheet_name,
        sheetGid: fetched.sheet_gid,
        cellRange: fetched.cell_range,
        metadata: { title: fetched.title, resolved_range: fetched.resolved_range },
      });
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setFetchingSheet(false);
    }
  };

  const handleLoadFromHistory = async (rec: ImportSourceRecord) => {
    setSourceTab('google_sheets');
    setSheetsUrl(rec.source_identifier);
    setSelectedSheetName(rec.sheet_name ?? '');
    setCellRange(rec.cell_range ?? '');
    if (!projectId) return;
    setFetchingSheet(true);
    try {
      const fetched = await api.fetchGoogleSheet({
        url_or_id: rec.source_identifier,
        sheet_name: rec.sheet_name ?? null,
        cell_range: rec.cell_range ?? null,
        project_id: projectId,
      });
      await loadInitialPreviewForSource({
        sourceType: 'google_sheets',
        sourceIdentifier: fetched.spreadsheet_id,
        rows: fetched.rows,
        sheetName: fetched.sheet_name,
        sheetGid: fetched.sheet_gid,
        cellRange: fetched.cell_range,
        metadata: { title: fetched.title },
      });
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setFetchingSheet(false);
    }
  };

  const handleApplyPreset = async (pid: string) => {
    setSelectedPresetId(pid);
    if (!loadedSource) return;
    const found = presets.find((p) => p.id === pid);
    const nextFmt: FormatType = found ? found.format_type : 'auto';
    await runPreview(loadedSource, {
      formatType: nextFmt,
      presetId: pid || null,
      columnMappings: null,
    });
  };

  const handleChangeFormat = async (nextFmt: 'wide' | 'long') => {
    setFormatType(nextFmt);
    setSelectedPresetId('');
    if (!loadedSource) return;
    await runPreview(loadedSource, {
      formatType: nextFmt,
      columnMappings: null,
      presetId: null,
    });
  };

  const handleChangeHeaderRow = async (nextHeaderRow: number | null) => {
    setHeaderRowIndex(nextHeaderRow);
    if (!loadedSource) return;
    await runPreview(loadedSource, {
      headerRowIndex: nextHeaderRow,
      columnMappings: null,
    });
  };

  const handleUpdateColumnMapping = async (colIndex: number, encodedVal: string) => {
    if (!columnMappings || !loadedSource) return;
    const next = columnMappings.map((m) =>
      m.column_index === colIndex ? decodeMappingValue(encodedVal, m) : m,
    );
    setColumnMappings(next);
    await runPreview(loadedSource, { columnMappings: next });
  };

  const handleChangeDuplicatePolicy = async (nextPolicy: DuplicatePolicy) => {
    setDuplicatePolicy(nextPolicy);
    if (!loadedSource) return;
    await runPreview(loadedSource, { duplicatePolicy: nextPolicy });
  };

  const handleChangeZeroPadNumericIds = (next: boolean) => {
    setZeroPadNumericIds(next);
    if (loadedSource) {
      void runPreview(loadedSource, { zeroPadNumericIds: next });
    }
  };

  const handleChangeSourceMatchMode = (next: SourceMatchMode) => {
    setSourceMatchMode(next);
    if (loadedSource) {
      void runPreview(loadedSource, { sourceMatchMode: next });
    }
  };

  const handleChangeMatchImportSourceId = (next: string) => {
    setMatchImportSourceId(next);
    if (loadedSource) {
      void runPreview(loadedSource, { matchImportSourceId: next });
    }
  };

  const handleChangeUnknownCharAction = async (
    ref: string,
    actionPayload: Record<string, unknown>,
  ) => {
    const next = { ...unknownCharActions, [ref]: actionPayload };
    setUnknownCharActions(next);
    if (!loadedSource) return;
    await runPreview(loadedSource, { unknownCharActions: next });
  };

  const handleToggleDefaultChar = async (cid: string) => {
    const next = defaultCharIds.includes(cid)
      ? defaultCharIds.filter((x) => x !== cid)
      : [...defaultCharIds, cid];
    setDefaultCharIds(next);
    if (!loadedSource) return;
    await runPreview(loadedSource, { defaultCharIds: next });
  };

  const handleSavePreset = async () => {
    const name = newPresetName.trim();
    if (!name || !columnMappings) {
      onNotify(t('modal.scriptImport.state.enterPresetName'), true);
      return;
    }
    setSavingPreset(true);
    try {
      const created = await api.createImportMapping({
        name,
        format_type: formatType === 'long' ? 'long' : 'wide',
        mapping: {
          header_row_index: headerRowIndex,
          column_mappings: columnMappings,
        },
      });
      setPresets((prev) => [...prev, created]);
      setSelectedPresetId(created.id);
      setNewPresetName('');
      onNotify(t('modal.scriptImport.state.presetSavedNotify', { name: created.name }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingPreset(false);
    }
  };

  const handleDeletePreset = async (pid: string) => {
    try {
      await api.deleteImportMapping(pid);
      setPresets((prev) => prev.filter((p) => p.id !== pid));
      if (selectedPresetId === pid) setSelectedPresetId('');
      onNotify(t('modal.scriptImport.state.presetDeletedNotify'));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleExportMappingJson = async () => {
    if (!columnMappings) return;
    const payload = {
      export_type: 'irodori_import_mapping',
      schema_version: 1,
      format_type: formatType === 'long' ? 'long' : 'wide',
      header_row_index: headerRowIndex,
      column_mappings: columnMappings,
    };
    const filename = buildTimestampedExportFilename(
      'import-mapping',
      '.irodori-mapping.json',
      'import-mapping',
    );
    try {
      const res = await api.saveJsonDialog(
        'mappings',
        filename,
        payload,
        t('modal.scriptImport.state.saveMappingDialogTitle'),
      );
      if (res.cancelled) return;
      onNotify(
        t('modal.scriptImport.state.mappingSavedNotify', { path: res.saved_path ?? '' }),
        false,
        res.saved_path
          ? {
              label: t('common.openFolder'),
              onClick: () => {
                void api.openFolder(res.saved_path!).catch((err) => {
                  onNotify(err instanceof Error ? err.message : String(err), true);
                });
              },
            }
          : undefined,
      );
    } catch {
      downloadJsonFile(payload, filename);
      onNotify(t('modal.scriptImport.state.mappingExportedNotify', { filename }));
    }
  };

  const applyImportedMappingJson = async (parsed: Record<string, unknown>) => {
    if (
      parsed.export_type !== 'irodori_import_mapping' ||
      !Array.isArray(parsed.column_mappings)
    ) {
      onNotify(t('modal.scriptImport.state.invalidMappingJson'), true);
      return;
    }
    const nextFmt: 'wide' | 'long' = parsed.format_type === 'long' ? 'long' : 'wide';
    const nextHdr =
      typeof parsed.header_row_index === 'number' || parsed.header_row_index === null
        ? (parsed.header_row_index as number | null)
        : 0;
    const nextCols = parsed.column_mappings as ColumnMappingRule[];
    setFormatType(nextFmt);
    setHeaderRowIndex(nextHdr);
    setColumnMappings(nextCols);
    if (loadedSource) {
      await runPreview(loadedSource, {
        formatType: nextFmt,
        headerRowIndex: nextHdr,
        columnMappings: nextCols,
      });
    }
    onNotify(t('modal.scriptImport.state.mappingLoadedNotify'));
  };

  const handleImportMappingJson = async () => {
    try {
      const res = await api.openJsonDialog(
        'mappings',
        t('modal.scriptImport.state.openMappingDialogTitle'),
      );
      if (res.cancelled || !res.payload) return;
      await applyImportedMappingJson(res.payload);
    } catch {
      mappingJsonInputRef.current?.click();
    }
  };

  const handleCommit = async () => {
    if (!projectId || !loadedSource) return;
    setCommitting(true);
    try {
      const res = await api.commitTabularImport(projectId, {
        raw_text: loadedSource.rawText ?? null,
        file_content_base64: loadedSource.fileContentBase64 ?? null,
        rows: loadedSource.rows ?? null,
        encoding: csvEncoding,
        delimiter: loadedSource.sourceType === 'tsv' ? 'tsv' : 'auto',
        format_type: formatType,
        header_row_index: headerRowIndex,
        column_mappings: columnMappings,
        preset_id: selectedPresetId || null,
        duplicate_policy: duplicatePolicy,
        unknown_character_actions: unknownCharActions,
        default_character_ids: defaultCharIds,
        zero_pad_numeric_ids: zeroPadNumericIds,
        source_meta: {
          source_type: loadedSource.sourceType,
          source_identifier: loadedSource.sourceIdentifier,
          sheet_name: loadedSource.sheetName ?? null,
          sheet_gid: loadedSource.sheetGid ?? null,
          cell_range: loadedSource.cellRange ?? null,
          metadata: loadedSource.metadata ?? {},
        },
        match_import_source_id: matchImportSourceId || null,
        source_match_mode: sourceMatchMode,
      });
      await onImported();
      const staleNote =
        res.staleness_summary && res.staleness_summary.stale_count > 0
          ? t('modal.scriptImport.state.commitStaleNote', {
              count: res.staleness_summary.stale_count,
            })
          : '';
      onNotify(
        t('modal.scriptImport.state.commitDoneNotify', {
          created: res.created_dialogues,
          updated: res.updated_dialogues,
          skipped: res.skipped_dialogues,
          assignments: res.upserted_assignments,
          staleNote,
        }),
      );
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setCommitting(false);
    }
  };

  // All character slugs available in column dropdown (registered + any slug detected in headers)
  const availableCharacterSlugs = useMemo(() => {
    const map = new Map<string, string>();
    for (const c of characters) {
      map.set(c.slug, `${c.name} (${c.slug})`);
    }
    for (const m of columnMappings ?? []) {
      if (m.character_slug && !map.has(m.character_slug)) {
        map.set(
          m.character_slug,
          t('modal.scriptImport.state.unregisteredSlug', { slug: m.character_slug }),
        );
      }
    }
    return Array.from(map.entries());
  }, [characters, columnMappings, t]);

  const hasWideCharColumns = useMemo(
    () => (columnMappings ?? []).some((m) => m.target === 'character_field'),
    [columnMappings],
  );

  const sheetsHistory = useMemo(
    () => importSources.filter((s) => s.source_type === 'google_sheets'),
    [importSources],
  );

  const filteredPreviewRows = useMemo(() => {
    const rows = preview?.preview_rows ?? [];
    const q = previewSearch.trim().toLowerCase();
    return rows.filter((r) => {
      if (previewActionFilter !== 'all' && r.action !== previewActionFilter) return false;
      if (!q) return true;
      return (
        r.external_id.toLowerCase().includes(q) ||
        r.category.toLowerCase().includes(q) ||
        r.text.toLowerCase().includes(q) ||
        r.assignments.some(
          (a) =>
            a.character_name.toLowerCase().includes(q) ||
            (a.caption ?? '').toLowerCase().includes(q),
        )
      );
    });
  }, [preview, previewActionFilter, previewSearch]);

  const selectedPreset = presets.find((p) => p.id === selectedPresetId) ?? null;

  return {
    step,
    setStep,
    sourceTab,
    setSourceTab,
    csvFileInputRef,
    csvFileName,
    csvEncoding,
    setCsvEncoding,
    csvDragOver,
    setCsvDragOver,
    tsvText,
    setTsvText,
    sheetsStatus,
    sheetsUrl,
    setSheetsUrl,
    sheetsInspect,
    selectedSheetName,
    setSelectedSheetName,
    cellRange,
    setCellRange,
    inspectingSheet,
    fetchingSheet,
    importSources,
    presets,
    selectedPresetId,
    selectedPreset,
    formatType,
    headerRowIndex,
    columnMappings,
    duplicatePolicy,
    unknownCharActions,
    defaultCharIds,
    zeroPadNumericIds,
    sourceMatchMode,
    matchImportSourceId,
    newPresetName,
    setNewPresetName,
    savingPreset,
    mappingJsonInputRef,
    preview,
    loadingPreview,
    committing,
    previewError,
    previewActionFilter,
    setPreviewActionFilter,
    previewSearch,
    setPreviewSearch,
    availableCharacterSlugs,
    hasWideCharColumns,
    sheetsHistory,
    filteredPreviewRows,
    handleCsvInputChange,
    handleCsvDrop,
    handleInspectSheet,
    handleProceedFromStep1,
    handleLoadFromHistory,
    handleApplyPreset,
    handleChangeFormat,
    handleChangeHeaderRow,
    handleUpdateColumnMapping,
    handleChangeDuplicatePolicy,
    handleChangeZeroPadNumericIds,
    handleChangeSourceMatchMode,
    handleChangeMatchImportSourceId,
    handleChangeUnknownCharAction,
    handleToggleDefaultChar,
    handleSavePreset,
    handleDeletePreset,
    handleExportMappingJson,
    applyImportedMappingJson,
    handleImportMappingJson,
    handleCommit,
  };
}
