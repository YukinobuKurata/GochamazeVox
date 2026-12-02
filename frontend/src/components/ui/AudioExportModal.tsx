import { useEffect, useState } from 'react';
import { Check, Download, FolderOpen } from 'lucide-react';
import { api } from '../../api/client';
import type { Character } from '../../types/api';
import { formatDurationMs } from '../../utils/format';
import { ModalDialog } from './ModalDialog';

interface AudioExportModalProps {
  open: boolean;
  projectId: string | null;
  characters: Character[];
  checkedDcIds: string[];
  onClose: () => void;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

type ExportPreview = Awaited<ReturnType<typeof api.previewAudioExport>>;
type ExportResult = Awaited<ReturnType<typeof api.executeAudioExport>>;

export function AudioExportModal({
  open,
  projectId,
  characters,
  checkedDcIds,
  onClose,
  onNotify,
}: AudioExportModalProps) {
  const [selectionMode, setSelectionMode] = useState<'adopted_only' | 'adopted_or_latest'>(
    'adopted_only',
  );
  const [onlyChecked, setOnlyChecked] = useState(false);
  const [selectedCharIds, setSelectedCharIds] = useState<string[]>([]);
  const [filenameTemplate, setFilenameTemplate] = useState('');
  const [outputDir, setOutputDir] = useState('');
  const [includeJson, setIncludeJson] = useState(true);
  const [includeCsv, setIncludeCsv] = useState(true);
  const [escapeCsvFormulas, setEscapeCsvFormulas] = useState(false);

  const [preview, setPreview] = useState<ExportPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [result, setResult] = useState<ExportResult | null>(null);

  // Initialize template from saved settings when opened
  useEffect(() => {
    if (!open) return;
    setResult(null);
    setOnlyChecked(checkedDcIds.length > 0);
    setSelectedCharIds([]);
    setOutputDir('');
    void api
      .getSettings()
      .then((s) => {
        setFilenameTemplate(String(s.export_filename_template ?? '{order}_{character}.wav'));
      })
      .catch(() => {
        setFilenameTemplate('{order}_{character}.wav');
      });
  }, [open, projectId]);

  // Refresh live preview when options change
  useEffect(() => {
    if (!open || !projectId) return;
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoadingPreview(true);
      try {
        const res = await api.previewAudioExport(projectId, {
          selection_mode: selectionMode,
          character_ids: selectedCharIds.length > 0 ? selectedCharIds : null,
          dialogue_character_ids: onlyChecked && checkedDcIds.length > 0 ? checkedDcIds : null,
          filename_template: filenameTemplate.trim() || null,
          output_dir: outputDir.trim() || null,
          include_json_manifest: includeJson,
          include_csv_manifest: includeCsv,
        });
        if (!cancelled) setPreview(res);
      } catch (err) {
        if (!cancelled) {
          onNotify(err instanceof Error ? err.message : String(err), true);
        }
      } finally {
        if (!cancelled) setLoadingPreview(false);
      }
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [
    open,
    projectId,
    selectionMode,
    onlyChecked,
    checkedDcIds,
    selectedCharIds,
    filenameTemplate,
    outputDir,
    includeJson,
    includeCsv,
  ]);

  const handlePickOutputDir = async () => {
    try {
      const res = await api.nativePick(
        'directory',
        outputDir.trim() || null,
        '採用音声の出力先フォルダを選択',
      );
      if (!res.cancelled && res.path) {
        setOutputDir(res.path);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleRunExport = async () => {
    if (!projectId) return;
    setExporting(true);
    try {
      const res = await api.executeAudioExport(projectId, {
        selection_mode: selectionMode,
        character_ids: selectedCharIds.length > 0 ? selectedCharIds : null,
        dialogue_character_ids: onlyChecked && checkedDcIds.length > 0 ? checkedDcIds : null,
        filename_template: filenameTemplate.trim() || null,
        output_dir: outputDir.trim() || null,
        include_json_manifest: includeJson,
        include_csv_manifest: includeCsv,
        escape_csv_formulas: escapeCsvFormulas,
      });
      setResult(res);
      onNotify(
        `採用音声 ${res.exported_count} 件を書き出しました（整合性チェック: ${res.verified ? 'OK' : '要確認'}）。`,
        !res.verified,
        res.output_dir
          ? {
              label: 'フォルダを開く',
              onClick: () => {
                void api.openFolder(res.output_dir).catch((err) => {
                  onNotify(err instanceof Error ? err.message : String(err), true);
                });
              },
            }
          : undefined,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setExporting(false);
    }
  };

  const toggleChar = (cid: string) => {
    setSelectedCharIds((prev) =>
      prev.includes(cid) ? prev.filter((x) => x !== cid) : [...prev, cid],
    );
  };

  return (
    <ModalDialog
      open={open}
      title="採用音声の一括書き出し（WAV ＋ CSV/JSON マニフェスト）"
      onClose={onClose}
      maxWidth={680}
      footer={
        result ? (
          <>
            <button type="button" onClick={() => setResult(null)}>
              条件を変更して再書き出し
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => void api.openFolder(result.output_dir)}
            >
              <FolderOpen size={13} /> 出力フォルダをエクスプローラーで開く
            </button>
            <button type="button" onClick={onClose}>
              閉じる
            </button>
          </>
        ) : (
          <>
            <button type="button" disabled={exporting} onClick={onClose}>
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={exporting || !preview || preview.export_count === 0}
              onClick={() => void handleRunExport()}
            >
              <Download size={13} />{' '}
              {exporting
                ? '書き出し中...'
                : `書き出しを実行 (${preview?.export_count ?? 0}件)`}
            </button>
          </>
        )
      }
    >
      {result ? (
        <div style={{ display: 'grid', gap: 10 }}>
          <div className={result.verified ? 'card-subtle' : 'callout-danger'} style={{ padding: 12 }}>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>
              {result.verified ? (
                <>
                  <Check size={14} style={{ verticalAlign: 'middle' }} /> 書き出し＆整合性チェック完了（
                  {result.exported_count} 件）
                </>
              ) : (
                `整合性エラーあり: ${result.verify_errors.join(' / ')}`
              )}
            </div>
            <div className="mono muted" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
              出力先: {result.output_dir}
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
              スキップ: {result.skipped_count} 件
              {result.manifest_csv_path ? ' ・ manifest.csv 出力済' : ''}
              {result.manifest_json_path ? ' ・ manifest.json 出力済' : ''}
            </div>
          </div>
          <div style={{ maxHeight: 220, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 44 }}>#</th>
                  <th style={{ width: 96 }}>キャラ</th>
                  <th>出力ファイル名</th>
                  <th style={{ width: 70 }}>長さ</th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((it, idx) => (
                  <tr key={`${it.relative_audio_path}-${idx}`}>
                    <td className="mono">{it.order_index}</td>
                    <td>{it.character_name}</td>
                    <td className="mono" style={{ fontSize: 11.5 }}>
                      {it.relative_audio_path}
                    </td>
                    <td className="mono muted">{formatDurationMs(it.duration_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="form-grid">
            <span className="form-label">対象音声</span>
            <div style={{ display: 'grid', gap: 5 }}>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="radio"
                  name="export-sel-mode"
                  checked={selectionMode === 'adopted_only'}
                  onChange={() => setSelectionMode('adopted_only')}
                />
                <span>
                  <strong>★ 採用済み音声のみ</strong>（おすすめ・確定した Take だけを書き出し）
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="radio"
                  name="export-sel-mode"
                  checked={selectionMode === 'adopted_or_latest'}
                  onChange={() => setSelectionMode('adopted_or_latest')}
                />
                <span>採用優先（未採用のセリフは最新 Take を書き出し）</span>
              </label>
              {checkedDcIds.length > 0 && (
                <label className="row" style={{ cursor: 'pointer', marginTop: 2 }}>
                  <input
                    type="checkbox"
                    checked={onlyChecked}
                    onChange={(e) => setOnlyChecked(e.target.checked)}
                  />
                  <span>一覧でチェック中の行のみに絞る（{checkedDcIds.length}件）</span>
                </label>
              )}
            </div>

            <span className="form-label">キャラ絞り込み</span>
            <div className="row-wrap">
              <button
                type="button"
                className={`small ${selectedCharIds.length === 0 ? 'primary' : ''}`}
                onClick={() => setSelectedCharIds([])}
              >
                全キャラ
              </button>
              {characters.map((c) => {
                const active = selectedCharIds.includes(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`small ${active ? 'primary' : ''}`}
                    onClick={() => toggleChar(c.id)}
                  >
                    {c.name}
                  </button>
                );
              })}
            </div>

            <span className="form-label">ファイル命名規則</span>
            <input
              type="text"
              className="mono"
              value={filenameTemplate}
              onChange={(e) => setFilenameTemplate(e.target.value)}
              placeholder="{order}_{character}.wav"
            />

            <span className="form-label">出力先フォルダ</span>
            <div className="row">
              <input
                type="text"
                style={{ flex: 1 }}
                value={outputDir}
                onChange={(e) => setOutputDir(e.target.value)}
                placeholder="空欄時は user-data/exports/audio/<日時_プロジェクト名>/ を自動作成"
              />
              <button type="button" className="small" onClick={() => void handlePickOutputDir()}>
                <FolderOpen size={12} /> 選択...
              </button>
            </div>

            <span className="form-label">マニフェスト</span>
            <div className="row-wrap">
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeCsv}
                  onChange={(e) => setIncludeCsv(e.target.checked)}
                />
                <span>manifest.csv（UTF-8 BOM / Excel 互換）</span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeJson}
                  onChange={(e) => setIncludeJson(e.target.checked)}
                />
                <span>manifest.json（外部ツール・AI 連携用）</span>
              </label>
              {includeCsv && (
                <label
                  className="row"
                  style={{ cursor: 'pointer', width: '100%', fontSize: 11.5 }}
                  title="先頭が = + - @ のセルに ' を付与し、Excel での数式誤認識を防止します（既定 OFF = 元データ厳密保持）"
                >
                  <input
                    type="checkbox"
                    checked={escapeCsvFormulas}
                    onChange={(e) => setEscapeCsvFormulas(e.target.checked)}
                  />
                  <span className="muted">
                    Excel 安全エスケープ（先頭 <code className="mono">=+-@</code> の数式誤実行を防止・既定OFF）
                  </span>
                </label>
              )}
            </div>
          </div>

          {/* Live Preview */}
          <div className="card-subtle" style={{ padding: '8px 10px' }}>
            <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
              <strong style={{ fontSize: 12 }}>
                書き出しプレビュー：対象 {preview?.export_count ?? 0} 件 ／ スキップ{' '}
                {preview?.skipped_count ?? 0} 件
              </strong>
              {loadingPreview && <span className="muted" style={{ fontSize: 11 }}>更新中...</span>}
            </div>
            {preview && preview.items.length > 0 ? (
              <div style={{ maxHeight: 170, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 40 }}>#</th>
                      <th style={{ width: 92 }}>キャラ</th>
                      <th>出力予定ファイル名</th>
                      <th style={{ width: 72 }}>種別</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.items.map((it, idx) => (
                      <tr key={`${it.output_filename}-${idx}`}>
                        <td className="mono">{it.order_index}</td>
                        <td>{it.character_name}</td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          {it.output_filename}
                        </td>
                        <td>
                          <span className={`badge ${it.is_adopted ? 'badge-adopted' : 'badge-info'}`}>
                            {it.is_adopted ? '★採用' : `Take${it.take_number}`}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="muted" style={{ fontSize: 12 }}>
                {selectionMode === 'adopted_only'
                  ? '★採用済みの音声がありません。セリフ試聴で「採用」するか、「採用優先（未採用は最新 Take）」を選択してください。'
                  : '書き出し可能な生成済み音声がありません。'}
              </div>
            )}
          </div>
        </div>
      )}
    </ModalDialog>
  );
}
