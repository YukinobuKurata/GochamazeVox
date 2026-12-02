import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { Download, FileSpreadsheet, Upload } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type {
  DictionaryInfo,
  DictionaryTabularPreviewResponse,
  GoogleSheetsInspectResponse,
} from '../../types/api';
import { ModalDialog } from './ModalDialog';

interface DictionaryImportModalProps {
  open: boolean;
  dictionaries: DictionaryInfo[];
  activeDictionaryId: string | null;
  onClose: () => void;
  onImported: (dictionaryId: string, affectedCount: number) => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

type SourceTab = 'csv' | 'tsv' | 'sheets' | 'json';

function fileToBase64(file: File, readFailedMessage: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const s = String(reader.result || '');
      const idx = s.indexOf(',');
      resolve(idx >= 0 ? s.slice(idx + 1) : s);
    };
    reader.onerror = () => reject(reader.error ?? new Error(readFailedMessage));
    reader.readAsDataURL(file);
  });
}

export function DictionaryImportModal({
  open,
  dictionaries,
  activeDictionaryId,
  onClose,
  onImported,
  onNotify,
}: DictionaryImportModalProps) {
  const { t, td } = useI18n();
  const [sourceTab, setSourceTab] = useState<SourceTab>('csv');
  const [step, setStep] = useState<1 | 2>(1);
  const [busy, setBusy] = useState(false);

  // Inputs
  const csvFileRef = useRef<HTMLInputElement | null>(null);
  const jsonFileRef = useRef<HTMLInputElement | null>(null);
  const [csvBase64, setCsvBase64] = useState<string | null>(null);
  const [csvFilename, setCsvFilename] = useState<string>('');
  const [encoding, setEncoding] = useState<'auto' | 'utf-8' | 'utf-8-sig' | 'cp932'>('auto');
  const [rawPaste, setRawPaste] = useState('');
  const [hasHeader, setHasHeader] = useState(true);

  // Google Sheets inputs
  const [sheetUrl, setSheetUrl] = useState('');
  const [sheetInspect, setSheetInspect] = useState<GoogleSheetsInspectResponse | null>(null);
  const [selectedSheetName, setSelectedSheetName] = useState('');
  const [sheetRange, setSheetRange] = useState('');
  const [sheetRows, setSheetRows] = useState<string[][] | null>(null);

  // JSON import state
  const [jsonPayload, setJsonPayload] = useState<Record<string, unknown> | null>(null);
  const [jsonSummary, setJsonSummary] = useState<{ dictNames: string[]; entryCount: number } | null>(
    null,
  );

  // Target & Mode
  const [mode, setMode] = useState<'merge_skip' | 'merge_overwrite' | 'create_new'>('merge_skip');
  const [targetDictId, setTargetDictId] = useState<string>('');
  const [newDictName, setNewDictName] = useState('');
  const [newDictScope, setNewDictScope] = useState<'global' | 'domain' | 'character' | 'project'>(
    'domain',
  );

  // Preview state
  const [preview, setPreview] = useState<DictionaryTabularPreviewResponse | null>(null);
  const [colMappings, setColMappings] = useState<
    Array<{ column_index: number; header?: string; target: string }>
  >([]);

  useEffect(() => {
    if (open) {
      setStep(1);
      setPreview(null);
      setColMappings([]);
      setCsvBase64(null);
      setCsvFilename('');
      setRawPaste('');
      setSheetRows(null);
      setSheetInspect(null);
      setJsonPayload(null);
      setJsonSummary(null);
      setMode('merge_skip');
      setTargetDictId(activeDictionaryId ?? dictionaries[0]?.id ?? '');
      setNewDictName('');
    }
  }, [open, activeDictionaryId]);

  const runTabularPreview = async (
    overrideMappings?: Array<{ column_index: number; header?: string; target: string }>,
    overrideMode?: 'merge_skip' | 'merge_overwrite' | 'create_new',
    overrideTargetId?: string,
  ) => {
    setBusy(true);
    try {
      const payload: Record<string, unknown> = {
        encoding,
        header_row_index: hasHeader ? 0 : null,
        target_dictionary_id: overrideTargetId ?? (targetDictId || null),
        mode: overrideMode ?? mode,
        column_mappings: overrideMappings ?? (colMappings.length > 0 ? colMappings : null),
      };
      if (sourceTab === 'csv') {
        if (!csvBase64) throw new Error(t('dict.import.error.selectCsv'));
        payload.file_content_base64 = csvBase64;
      } else if (sourceTab === 'tsv') {
        if (!rawPaste.trim()) throw new Error(t('dict.import.error.pasteEmpty'));
        payload.raw_text = rawPaste;
      } else if (sourceTab === 'sheets') {
        if (!sheetRows || sheetRows.length === 0) {
          throw new Error(t('dict.import.error.fetchSheetFirst'));
        }
        payload.rows = sheetRows;
      }
      const res = await api.previewDictionaryTabularImport(payload);
      setPreview(res);
      setColMappings(res.column_mappings);
      setStep(2);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleInspectSheet = async () => {
    if (!sheetUrl.trim()) return;
    setBusy(true);
    try {
      const info = await api.inspectGoogleSheet(sheetUrl.trim());
      setSheetInspect(info);
      const first = info.default_sheet_name ?? info.sheets[0]?.title ?? '';
      setSelectedSheetName(first);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleFetchSheetAndPreview = async () => {
    if (!sheetUrl.trim()) return;
    setBusy(true);
    try {
      const fetched = await api.fetchGoogleSheet({
        url_or_id: sheetUrl.trim(),
        sheet_name: selectedSheetName || null,
        cell_range: sheetRange.trim() || null,
      });
      setSheetRows(fetched.rows);
      const res = await api.previewDictionaryTabularImport({
        rows: fetched.rows,
        header_row_index: hasHeader ? 0 : null,
        target_dictionary_id: targetDictId || null,
        mode,
      });
      setPreview(res);
      setColMappings(res.column_mappings);
      setStep(2);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleJsonFilePicked = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
      if (parsed.export_type !== 'irodori_dictionary' || !Array.isArray(parsed.dictionaries)) {
        throw new Error(t('dict.import.error.invalidJson'));
      }
      const rawDicts = parsed.dictionaries as Array<Record<string, unknown>>;
      setJsonPayload(parsed);
      setJsonSummary({
        dictNames: rawDicts.map((d) => String(d.name ?? t('dict.import.defaultDictFallback'))),
        entryCount: rawDicts.reduce(
          (sum, d) => sum + (Array.isArray(d.entries) ? d.entries.length : 0),
          0,
        ),
      });
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleOpenNativeJson = async () => {
    try {
      const res = await api.openJsonDialog('dictionaries', t('dict.import.dialog.openJson'));
      if (res.cancelled || !res.payload) return;
      const parsed = res.payload;
      if (parsed.export_type !== 'irodori_dictionary' || !Array.isArray(parsed.dictionaries)) {
        throw new Error(t('dict.import.error.invalidJson'));
      }
      const rawDicts = parsed.dictionaries as Array<Record<string, unknown>>;
      setJsonPayload(parsed);
      setJsonSummary({
        dictNames: rawDicts.map((d) => String(d.name ?? t('dict.import.defaultDictFallback'))),
        entryCount: rawDicts.reduce(
          (sum, d) => sum + (Array.isArray(d.entries) ? d.entries.length : 0),
          0,
        ),
      });
    } catch {
      jsonFileRef.current?.click();
    }
  };

  const handleCommit = async () => {
    setBusy(true);
    try {
      if (sourceTab === 'json') {
        if (!jsonPayload) return;
        const res = await api.importDictionaries(jsonPayload, targetDictId || null, mode);
        const scan = await api.scanDictionaryImpact({ sync_flags: true, include_acknowledged: false });
        await onImported(res.imported_dictionary_ids[0] ?? targetDictId, scan.affected_count);
        onNotify(
          t('dict.import.toast.jsonImported', {
            added: res.added_entries,
            updated: res.updated_entries,
            skipped: res.skipped_entries,
          }),
        );
        onClose();
        return;
      }

      const payload: Record<string, unknown> = {
        encoding,
        header_row_index: hasHeader ? 0 : null,
        column_mappings: colMappings,
        target_dictionary_id: mode === 'create_new' ? null : targetDictId || null,
        new_dictionary_name:
          newDictName.trim() ||
          csvFilename.replace(/\.(csv|tsv|txt)$/i, '') ||
          t('dict.import.defaultNewName'),
        new_dictionary_scope: newDictScope,
        mode,
      };
      if (sourceTab === 'csv') payload.file_content_base64 = csvBase64;
      else if (sourceTab === 'tsv') payload.raw_text = rawPaste;
      else if (sourceTab === 'sheets') payload.rows = sheetRows;

      const res = await api.commitDictionaryTabularImport(payload);
      await onImported(res.dictionary_id, res.impact_summary?.affected_count ?? 0);
      onNotify(
        t('dict.import.toast.tabularImported', {
          added: res.added_entries,
          updated: res.updated_entries,
          skipped: res.skipped_entries,
        }),
      );
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('dict.import.title')}
      onClose={onClose}
      maxWidth={820}
      footer={
        <>
          <button type="button" disabled={busy} onClick={onClose}>
            {t('common.cancel')}
          </button>
          {step === 2 && sourceTab !== 'json' && (
            <button type="button" disabled={busy} onClick={() => setStep(1)}>
              {t('dict.import.backToInput')}
            </button>
          )}
          {sourceTab === 'json' ? (
            <button
              type="button"
              className="primary"
              disabled={busy || !jsonPayload}
              onClick={() => void handleCommit()}
            >
              <Upload size={12} /> {busy ? t('dict.import.importing') : t('dict.import.commitJson')}
            </button>
          ) : step === 1 ? (
            <button
              type="button"
              className="primary"
              disabled={busy}
              onClick={() =>
                sourceTab === 'sheets'
                  ? void handleFetchSheetAndPreview()
                  : void runTabularPreview()
              }
            >
              {t('dict.import.nextPreview')}
            </button>
          ) : (
            <button
              type="button"
              className="primary"
              disabled={busy || !preview || preview.new_count + preview.update_count === 0}
              onClick={() => void handleCommit()}
            >
              <Upload size={12} />{' '}
              {busy
                ? t('dict.import.importing')
                : t('dict.import.commitTabular', {
                    added: preview?.new_count ?? 0,
                    updated: preview?.update_count ?? 0,
                  })}
            </button>
          )}
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        <input
          ref={csvFileRef}
          type="file"
          accept=".csv,.tsv,.txt"
          className="visually-hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (!f) return;
            setCsvFilename(f.name);
            setCsvBase64(await fileToBase64(f, t('dict.import.error.fileReadFailed')));
          }}
        />
        <input
          ref={jsonFileRef}
          type="file"
          accept=".json,application/json"
          className="visually-hidden"
          onChange={(e) => void handleJsonFilePicked(e)}
        />

        {/* Source tabs */}
        <div className="row-wrap" style={{ justifyContent: 'space-between' }}>
          <div className="segmented-toggle">
            {(
              [
                ['csv', t('dict.import.tab.csv')],
                ['tsv', t('dict.import.tab.tsv')],
                ['sheets', t('dict.import.tab.sheets')],
                ['json', t('dict.import.tab.json')],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={sourceTab === key ? 'active' : ''}
                onClick={() => {
                  setSourceTab(key);
                  setStep(1);
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <a
            href="/api/v1/dictionaries/csv-template"
            download="irodori_dictionary_template.csv"
            className="small"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              fontSize: 11.5,
              textDecoration: 'none',
            }}
          >
            <Download size={12} /> {t('dict.import.templateCsv')}
          </a>
        </div>

        {/* Target dictionary & merge policy */}
        <div className="card-subtle" style={{ padding: '8px 10px' }}>
          <div className="form-grid">
            <span className="form-label">{t('dict.import.modeLabel')}</span>
            <select
              value={mode}
              onChange={(e) => {
                const next = e.target.value as 'merge_skip' | 'merge_overwrite' | 'create_new';
                setMode(next);
                if (step === 2 && sourceTab !== 'json') {
                  void runTabularPreview(colMappings, next, targetDictId);
                }
              }}
            >
              <option value="merge_skip">{t('dict.import.modeMergeSkip')}</option>
              <option value="merge_overwrite">{t('dict.import.modeMergeOverwrite')}</option>
              <option value="create_new">{t('dict.import.modeCreateNew')}</option>
            </select>

            {mode !== 'create_new' ? (
              <>
                <span className="form-label">{t('dict.import.targetDictLabel')}</span>
                <select
                  value={targetDictId}
                  onChange={(e) => {
                    setTargetDictId(e.target.value);
                    if (step === 2 && sourceTab !== 'json') {
                      void runTabularPreview(colMappings, mode, e.target.value);
                    }
                  }}
                >
                  {dictionaries.map((d) => (
                    <option key={d.id} value={d.id}>
                      {t('dict.import.targetDictOption', {
                        name: d.name,
                        scope: d.scope,
                        count: d.entry_count,
                      })}
                    </option>
                  ))}
                </select>
              </>
            ) : (
              sourceTab !== 'json' && (
                <>
                  <span className="form-label">{t('dict.import.newDictLabel')}</span>
                  <div className="row" style={{ gap: 6 }}>
                    <input
                      type="text"
                      style={{ flex: 1 }}
                      placeholder={t('dict.import.newDictPlaceholder')}
                      value={newDictName}
                      onChange={(e) => setNewDictName(e.target.value)}
                    />
                    <select
                      value={newDictScope}
                      onChange={(e) =>
                        setNewDictScope(
                          e.target.value as 'global' | 'domain' | 'character' | 'project',
                        )
                      }
                    >
                      <option value="domain">{t('dict.import.scope.domain')}</option>
                      <option value="project">{t('dict.import.scope.project')}</option>
                      <option value="character">{t('dict.import.scope.character')}</option>
                      <option value="global">{t('dict.import.scope.global')}</option>
                    </select>
                  </div>
                </>
              )
            )}
          </div>
        </div>

        {/* Step 1: Source Input */}
        {sourceTab === 'json' ? (
          <div className="card-subtle" style={{ padding: 14, display: 'grid', gap: 10 }}>
            <div className="row" style={{ gap: 8 }}>
              <button type="button" className="primary small" onClick={() => void handleOpenNativeJson()}>
                <Upload size={12} /> {t('dict.import.json.pickFile')}
              </button>
              <span className="muted" style={{ fontSize: 11.5 }}>
                {t('dict.import.json.defaultDir')}
              </span>
            </div>
            {jsonSummary && (
              <div className="badge badge-ok" style={{ padding: 8 }}>
                {t('dict.import.json.loadedSummary', {
                  names: jsonSummary.dictNames.join(' / '),
                  count: jsonSummary.entryCount,
                })}
              </div>
            )}
          </div>
        ) : step === 1 ? (
          <div className="card-subtle" style={{ padding: 12, display: 'grid', gap: 10 }}>
            {sourceTab === 'csv' && (
              <>
                <div className="row-wrap" style={{ gap: 8 }}>
                  <button
                    type="button"
                    className="primary small"
                    onClick={() => csvFileRef.current?.click()}
                  >
                    <FileSpreadsheet size={12} /> {t('dict.import.csv.pickFile')}
                  </button>
                  <span className="mono" style={{ fontSize: 12 }}>
                    {csvFilename || t('dict.import.csv.noFile')}
                  </span>
                  <select
                    value={encoding}
                    onChange={(e) =>
                      setEncoding(e.target.value as 'auto' | 'utf-8' | 'utf-8-sig' | 'cp932')
                    }
                  >
                    <option value="auto">{t('dict.import.encoding.auto')}</option>
                    <option value="utf-8-sig">{t('dict.import.encoding.utf8sig')}</option>
                    <option value="utf-8">UTF-8</option>
                    <option value="cp932">Shift_JIS / CP932</option>
                  </select>
                </div>
              </>
            )}

            {sourceTab === 'tsv' && (
              <textarea
                rows={7}
                style={{ width: '100%', fontFamily: 'var(--font-mono)', fontSize: 12 }}
                placeholder={t('dict.import.tsv.placeholder')}
                value={rawPaste}
                onChange={(e) => setRawPaste(e.target.value)}
              />
            )}

            {sourceTab === 'sheets' && (
              <div style={{ display: 'grid', gap: 8 }}>
                <div className="row" style={{ gap: 6 }}>
                  <input
                    type="text"
                    style={{ flex: 1 }}
                    placeholder={t('dict.import.sheets.urlPlaceholder')}
                    value={sheetUrl}
                    onChange={(e) => setSheetUrl(e.target.value)}
                  />
                  <button
                    type="button"
                    className="small"
                    disabled={busy || !sheetUrl.trim()}
                    onClick={() => void handleInspectSheet()}
                  >
                    {t('dict.import.sheets.fetchList')}
                  </button>
                </div>
                {sheetInspect && (
                  <div className="row-wrap" style={{ gap: 8 }}>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {sheetInspect.title}
                    </span>
                    <select
                      value={selectedSheetName}
                      onChange={(e) => setSelectedSheetName(e.target.value)}
                    >
                      {sheetInspect.sheets.map((s) => (
                        <option key={s.sheet_id} value={s.title}>
                          {s.title}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      style={{ width: 130 }}
                      placeholder={t('dict.import.sheets.rangePlaceholder')}
                      value={sheetRange}
                      onChange={(e) => setSheetRange(e.target.value)}
                    />
                  </div>
                )}
              </div>
            )}

            <label className="row" style={{ cursor: 'pointer', fontSize: 12 }}>
              <input
                type="checkbox"
                checked={hasHeader}
                onChange={(e) => setHasHeader(e.target.checked)}
              />
              {t('dict.import.hasHeader')}
            </label>
          </div>
        ) : (
          preview && (
            <div style={{ display: 'grid', gap: 10 }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <span className="badge badge-muted">
                  {t('dict.import.preview.detected', {
                    encoding: preview.detected_encoding,
                    delimiter: preview.detected_delimiter.toUpperCase(),
                  })}
                </span>
                <span className="badge badge-ok">
                  {t('dict.import.preview.newCount', { count: preview.new_count })}
                </span>
                <span className="badge badge-info">
                  {t('dict.import.preview.updateCount', { count: preview.update_count })}
                </span>
                <span className="badge badge-muted">
                  {t('dict.import.preview.skipCount', { count: preview.skip_count })}
                </span>
                {preview.error_count > 0 && (
                  <span className="badge badge-danger">
                    {t('dict.import.preview.errorCount', { count: preview.error_count })}
                  </span>
                )}
              </div>

              {/* Column mapping selector */}
              <div className="row-wrap" style={{ gap: 6 }}>
                {colMappings.map((cm, idx) => (
                  <div
                    key={cm.column_index}
                    className="card-subtle"
                    style={{ padding: '4px 8px', fontSize: 11 }}
                  >
                    <div className="muted">
                      {cm.header ||
                        t('dict.import.preview.columnFallback', { index: cm.column_index + 1 })}
                    </div>
                    <select
                      value={cm.target}
                      onChange={(e) => {
                        const next = colMappings.map((item, i) =>
                          i === idx ? { ...item, target: e.target.value } : item,
                        );
                        setColMappings(next);
                        void runTabularPreview(next);
                      }}
                    >
                      <option value="ignore">{t('dict.import.preview.ignoreColumn')}</option>
                      {Object.entries(preview.field_labels).map(([k, lbl]) => (
                        <option key={k} value={k}>
                          {td(`dict.import.field.${k}`, lbl)}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              {/* Preview table */}
              <div style={{ maxHeight: 280, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 8 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 45 }}>{t('dict.import.col.row')}</th>
                      <th style={{ width: 72 }}>{t('dict.import.col.action')}</th>
                      <th>{t('dict.col.surface')}</th>
                      <th>{t('dict.col.reading')}</th>
                      <th>{t('dict.field.category')}</th>
                      <th>{t('dict.col.matchType')}</th>
                      <th>{t('dict.import.col.notesErrors')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.items.map((it) => (
                      <tr key={it.row_number}>
                        <td className="mono muted">{it.row_number}</td>
                        <td>
                          <span
                            className={`badge ${
                              it.action === 'create'
                                ? 'badge-ok'
                                : it.action === 'update'
                                  ? 'badge-info'
                                  : it.action === 'error'
                                    ? 'badge-danger'
                                    : 'badge-muted'
                            }`}
                          >
                            {it.action === 'create'
                              ? t('dict.import.action.create')
                              : it.action === 'update'
                                ? t('dict.import.action.update')
                                : it.action === 'error'
                                  ? t('dict.import.action.error')
                                  : t('dict.import.action.skip')}
                          </span>
                        </td>
                        <td>
                          <strong>{it.surface}</strong>
                        </td>
                        <td className="mono">
                          {it.existing_reading && it.action === 'update' ? (
                            <span>
                              <span className="muted" style={{ textDecoration: 'line-through' }}>
                                {it.existing_reading}
                              </span>{' '}
                              → {it.reading}
                            </span>
                          ) : (
                            it.reading
                          )}
                        </td>
                        <td className="muted">{it.category}</td>
                        <td className="mono muted">{it.match_type}</td>
                        <td style={{ fontSize: 11 }}>
                          {it.errors.length > 0 ? (
                            <span style={{ color: 'var(--danger)' }}>{it.errors.join(' / ')}</span>
                          ) : (
                            <span className="muted">{it.notes}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )
        )}
      </div>
    </ModalDialog>
  );
}
