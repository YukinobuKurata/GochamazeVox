import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { Download, FileSpreadsheet, Upload } from 'lucide-react';
import { api } from '../../api/client';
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

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const s = String(reader.result || '');
      const idx = s.indexOf(',');
      resolve(idx >= 0 ? s.slice(idx + 1) : s);
    };
    reader.onerror = () => reject(reader.error ?? new Error('ファイル読込失敗'));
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
        if (!csvBase64) throw new Error('CSV / TSV ファイルを選択してください。');
        payload.file_content_base64 = csvBase64;
      } else if (sourceTab === 'tsv') {
        if (!rawPaste.trim()) throw new Error('貼り付けデータを入力してください。');
        payload.raw_text = rawPaste;
      } else if (sourceTab === 'sheets') {
        if (!sheetRows || sheetRows.length === 0) {
          throw new Error('先に Google スプレッドシートのデータを読み込んでください。');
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
        throw new Error('Irodori 辞書形式の JSON ファイルではありません。');
      }
      const rawDicts = parsed.dictionaries as Array<Record<string, unknown>>;
      setJsonPayload(parsed);
      setJsonSummary({
        dictNames: rawDicts.map((d) => String(d.name ?? '辞書')),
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
      const res = await api.openJsonDialog('dictionaries', 'インポートする辞書 JSON を選択');
      if (res.cancelled || !res.payload) return;
      const parsed = res.payload;
      if (parsed.export_type !== 'irodori_dictionary' || !Array.isArray(parsed.dictionaries)) {
        throw new Error('Irodori 辞書形式の JSON ファイルではありません。');
      }
      const rawDicts = parsed.dictionaries as Array<Record<string, unknown>>;
      setJsonPayload(parsed);
      setJsonSummary({
        dictNames: rawDicts.map((d) => String(d.name ?? '辞書')),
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
          `辞書 JSON をインポートしました（追加 ${res.added_entries} / 更新 ${res.updated_entries} / スキップ ${res.skipped_entries}）。`,
        );
        onClose();
        return;
      }

      const payload: Record<string, unknown> = {
        encoding,
        header_row_index: hasHeader ? 0 : null,
        column_mappings: colMappings,
        target_dictionary_id: mode === 'create_new' ? null : targetDictId || null,
        new_dictionary_name: newDictName.trim() || csvFilename.replace(/\.(csv|tsv|txt)$/i, '') || 'インポート辞書',
        new_dictionary_scope: newDictScope,
        mode,
      };
      if (sourceTab === 'csv') payload.file_content_base64 = csvBase64;
      else if (sourceTab === 'tsv') payload.raw_text = rawPaste;
      else if (sourceTab === 'sheets') payload.rows = sheetRows;

      const res = await api.commitDictionaryTabularImport(payload);
      await onImported(res.dictionary_id, res.impact_summary?.affected_count ?? 0);
      onNotify(
        `辞書をインポートしました（追加 ${res.added_entries}件 / 更新 ${res.updated_entries}件 / スキップ ${res.skipped_entries}件）。`,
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
      title="読み上げ辞書インポート（CSV / TSV / Google Sheets / JSON）"
      onClose={onClose}
      maxWidth={820}
      footer={
        <>
          <button type="button" disabled={busy} onClick={onClose}>
            キャンセル
          </button>
          {step === 2 && sourceTab !== 'json' && (
            <button type="button" disabled={busy} onClick={() => setStep(1)}>
              ← 入力へ戻る
            </button>
          )}
          {sourceTab === 'json' ? (
            <button
              type="button"
              className="primary"
              disabled={busy || !jsonPayload}
              onClick={() => void handleCommit()}
            >
              <Upload size={12} /> {busy ? 'インポート中...' : 'JSON をインポート'}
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
              次へ：列マッピング＆プレビュー →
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
                ? 'インポート中...'
                : `確定（追加 ${preview?.new_count ?? 0} / 更新 ${preview?.update_count ?? 0}）`}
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
            setCsvBase64(await fileToBase64(f));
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
                ['csv', 'CSV / TSV ファイル'],
                ['tsv', 'コピペ (TSV / CSV)'],
                ['sheets', 'Google Sheets (読取専用)'],
                ['json', 'Irodori 辞書 JSON'],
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
            <Download size={12} /> テンプレート CSV
          </a>
        </div>

        {/* Target dictionary & merge policy */}
        <div className="card-subtle" style={{ padding: '8px 10px' }}>
          <div className="form-grid">
            <span className="form-label">取り込み方式</span>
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
              <option value="merge_skip">既存辞書へ追加（重複はスキップ・推奨）</option>
              <option value="merge_overwrite">既存辞書へ追加（同一表記は読みを上書き更新）</option>
              <option value="create_new">新しい辞書として作成</option>
            </select>

            {mode !== 'create_new' ? (
              <>
                <span className="form-label">取り込み先辞書</span>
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
                      {d.name} ({d.scope} / {d.entry_count}項目)
                    </option>
                  ))}
                </select>
              </>
            ) : (
              sourceTab !== 'json' && (
                <>
                  <span className="form-label">新規辞書名・種別</span>
                  <div className="row" style={{ gap: 6 }}>
                    <input
                      type="text"
                      style={{ flex: 1 }}
                      placeholder="例：能楽辞書・歴史人物辞書"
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
                      <option value="domain">分野別 (domain)</option>
                      <option value="project">プロジェクト専用 (project)</option>
                      <option value="character">キャラ専用 (character)</option>
                      <option value="global">共通辞書 (global)</option>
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
                <Upload size={12} /> 辞書 JSON ファイルを選択...
              </button>
              <span className="muted" style={{ fontSize: 11.5 }}>
                既定フォルダ: user-data/exports/dictionaries/
              </span>
            </div>
            {jsonSummary && (
              <div className="badge badge-ok" style={{ padding: 8 }}>
                読込済み：{jsonSummary.dictNames.join(' / ')}（合計 {jsonSummary.entryCount} 項目）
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
                    <FileSpreadsheet size={12} /> CSV / TSV ファイルを選択
                  </button>
                  <span className="mono" style={{ fontSize: 12 }}>
                    {csvFilename || '未選択'}
                  </span>
                  <select
                    value={encoding}
                    onChange={(e) =>
                      setEncoding(e.target.value as 'auto' | 'utf-8' | 'utf-8-sig' | 'cp932')
                    }
                  >
                    <option value="auto">文字コード自動判定 (UTF-8 / BOM / CP932)</option>
                    <option value="utf-8-sig">UTF-8 (BOM付き)</option>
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
                placeholder={`Excel / Google スプレッドシートからコピーした表をそのまま貼り付け...\n例:\nsurface\treading\tcategory\tnotes\n役小角\tえんのおづぬ\t歴史\t修験道`}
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
                    placeholder="Google スプレッドシートの URL または ID"
                    value={sheetUrl}
                    onChange={(e) => setSheetUrl(e.target.value)}
                  />
                  <button
                    type="button"
                    className="small"
                    disabled={busy || !sheetUrl.trim()}
                    onClick={() => void handleInspectSheet()}
                  >
                    シート一覧を取得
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
                      placeholder="範囲 (任意: A1:J500)"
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
              1行目をヘッダー行として扱う
            </label>
          </div>
        ) : (
          preview && (
            <div style={{ display: 'grid', gap: 10 }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <span className="badge badge-muted">
                  判定: {preview.detected_encoding} / {preview.detected_delimiter.toUpperCase()}
                </span>
                <span className="badge badge-ok">新規追加 {preview.new_count}件</span>
                <span className="badge badge-info">上書き更新 {preview.update_count}件</span>
                <span className="badge badge-muted">スキップ {preview.skip_count}件</span>
                {preview.error_count > 0 && (
                  <span className="badge badge-danger">エラー {preview.error_count}件</span>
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
                    <div className="muted">{cm.header || `列${cm.column_index + 1}`}</div>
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
                      <option value="ignore">（無視）</option>
                      {Object.entries(preview.field_labels).map(([k, lbl]) => (
                        <option key={k} value={k}>
                          {lbl}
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
                      <th style={{ width: 45 }}>行</th>
                      <th style={{ width: 72 }}>処理</th>
                      <th>表記</th>
                      <th>読み上げ用表記</th>
                      <th>カテゴリー</th>
                      <th>一致方式</th>
                      <th>備考 / エラー</th>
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
                              ? '新規'
                              : it.action === 'update'
                                ? '更新'
                                : it.action === 'error'
                                  ? 'エラー'
                                  : 'スキップ'}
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
