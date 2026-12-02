import { useEffect, useState } from 'react';
import { Check, Download, FolderOpen } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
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
  const { locale, t } = useI18n();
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
        t('modal.export.pickOutputDirTitle'),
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
        t('modal.export.exportDoneNotify', {
          count: res.exported_count,
          status: res.verified ? t('modal.export.verifyOk') : t('modal.export.verifyNeedsCheck'),
        }),
        !res.verified,
        res.output_dir
          ? {
              label: t('common.openFolder'),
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
      title={t('modal.export.title')}
      onClose={onClose}
      maxWidth={680}
      footer={
        result ? (
          <>
            <button type="button" onClick={() => setResult(null)}>
              {t('modal.export.reexportBtn')}
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => void api.openFolder(result.output_dir)}
            >
              <FolderOpen size={13} /> {t('modal.export.openOutputFolderBtn')}
            </button>
            <button type="button" onClick={onClose}>
              {t('common.close')}
            </button>
          </>
        ) : (
          <>
            <button type="button" disabled={exporting} onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={exporting || !preview || preview.export_count === 0}
              onClick={() => void handleRunExport()}
            >
              <Download size={13} />{' '}
              {exporting
                ? t('modal.export.exporting')
                : t('modal.export.runExportBtn', { count: preview?.export_count ?? 0 })}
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
                  <Check size={14} style={{ verticalAlign: 'middle' }} />{' '}
                  {t('modal.export.verifyComplete', { count: result.exported_count })}
                </>
              ) : (
                t('modal.export.verifyError', { errors: result.verify_errors.join(' / ') })
              )}
            </div>
            <div className="mono muted" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
              {t('modal.export.outputDirResult', { dir: result.output_dir })}
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
              {t('modal.export.skippedResult', { count: result.skipped_count })}
              {result.manifest_csv_path ? t('modal.export.manifestCsvWritten') : ''}
              {result.manifest_json_path ? t('modal.export.manifestJsonWritten') : ''}
            </div>
          </div>
          <div style={{ maxHeight: 220, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 44 }}>#</th>
                  <th style={{ width: 96 }}>{t('modal.export.colCharacter')}</th>
                  <th>{t('modal.export.colOutputFilename')}</th>
                  <th style={{ width: 70 }}>{t('modal.export.colDuration')}</th>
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
                    <td className="mono muted">{formatDurationMs(it.duration_ms, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="form-grid">
            <span className="form-label">{t('modal.export.targetAudioLabel')}</span>
            <div style={{ display: 'grid', gap: 5 }}>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="radio"
                  name="export-sel-mode"
                  checked={selectionMode === 'adopted_only'}
                  onChange={() => setSelectionMode('adopted_only')}
                />
                <span>
                  <strong>{t('modal.export.adoptedOnlyStrong')}</strong>
                  {t('modal.export.adoptedOnlyDesc')}
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="radio"
                  name="export-sel-mode"
                  checked={selectionMode === 'adopted_or_latest'}
                  onChange={() => setSelectionMode('adopted_or_latest')}
                />
                <span>{t('modal.export.adoptedOrLatest')}</span>
              </label>
              {checkedDcIds.length > 0 && (
                <label className="row" style={{ cursor: 'pointer', marginTop: 2 }}>
                  <input
                    type="checkbox"
                    checked={onlyChecked}
                    onChange={(e) => setOnlyChecked(e.target.checked)}
                  />
                  <span>{t('modal.export.onlyChecked', { count: checkedDcIds.length })}</span>
                </label>
              )}
            </div>

            <span className="form-label">{t('modal.export.characterFilterLabel')}</span>
            <div className="row-wrap">
              <button
                type="button"
                className={`small ${selectedCharIds.length === 0 ? 'primary' : ''}`}
                onClick={() => setSelectedCharIds([])}
              >
                {t('modal.export.allCharacters')}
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

            <span className="form-label">{t('modal.export.filenameTemplateLabel')}</span>
            <input
              type="text"
              className="mono"
              value={filenameTemplate}
              onChange={(e) => setFilenameTemplate(e.target.value)}
              placeholder="{order}_{character}.wav"
            />

            <span className="form-label">{t('modal.export.outputDirLabel')}</span>
            <div className="row">
              <input
                type="text"
                style={{ flex: 1 }}
                value={outputDir}
                onChange={(e) => setOutputDir(e.target.value)}
                placeholder={t('modal.export.outputDirPlaceholder')}
              />
              <button type="button" className="small" onClick={() => void handlePickOutputDir()}>
                <FolderOpen size={12} /> {t('modal.export.browseBtn')}
              </button>
            </div>

            <span className="form-label">{t('modal.export.manifestLabel')}</span>
            <div className="row-wrap">
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeCsv}
                  onChange={(e) => setIncludeCsv(e.target.checked)}
                />
                <span>{t('modal.export.manifestCsvOption')}</span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeJson}
                  onChange={(e) => setIncludeJson(e.target.checked)}
                />
                <span>{t('modal.export.manifestJsonOption')}</span>
              </label>
              {includeCsv && (
                <label
                  className="row"
                  style={{ cursor: 'pointer', width: '100%', fontSize: 11.5 }}
                  title={t('modal.export.escapeCsvTitle')}
                >
                  <input
                    type="checkbox"
                    checked={escapeCsvFormulas}
                    onChange={(e) => setEscapeCsvFormulas(e.target.checked)}
                  />
                  <span className="muted">
                    {t('modal.export.escapeCsvPrefix')}
                    <code className="mono">=+-@</code>
                    {t('modal.export.escapeCsvSuffix')}
                  </span>
                </label>
              )}
            </div>
          </div>

          {/* Live Preview */}
          <div className="card-subtle" style={{ padding: '8px 10px' }}>
            <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
              <strong style={{ fontSize: 12 }}>
                {t('modal.export.previewHeader', {
                  exportCount: preview?.export_count ?? 0,
                  skippedCount: preview?.skipped_count ?? 0,
                })}
              </strong>
              {loadingPreview && (
                <span className="muted" style={{ fontSize: 11 }}>
                  {t('modal.export.updatingPreview')}
                </span>
              )}
            </div>
            {preview && preview.items.length > 0 ? (
              <div style={{ maxHeight: 170, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 40 }}>#</th>
                      <th style={{ width: 92 }}>{t('modal.export.colCharacter')}</th>
                      <th>{t('modal.export.colPlannedFilename')}</th>
                      <th style={{ width: 72 }}>{t('modal.export.colType')}</th>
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
                            {it.is_adopted ? t('modal.export.adoptedBadge') : `Take${it.take_number}`}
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
                  ? t('modal.export.emptyAdoptedOnly')
                  : t('modal.export.emptyAny')}
              </div>
            )}
          </div>
        </div>
      )}
    </ModalDialog>
  );
}
