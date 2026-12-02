import { useCallback, useEffect, useState } from 'react';
import {
  Archive,
  FolderOpen,
  HardDriveDownload,
  RotateCcw,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { api } from '../../api/client';
import { useI18n, type TranslationKey } from '../../i18n';
import type { BackupEntry, BackupInspectResponse, BackupListResponse } from '../../types/api';
import { ModalDialog } from './ModalDialog';

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function backupKindMeta(
  entry: BackupEntry,
  t: (key: TranslationKey) => string,
): { label: string; cls: string } {
  if (entry.backup_kind === 'auto_daily') {
    return { label: t('settings.backup.kind.autoDaily'), cls: 'badge-info' };
  }
  if (entry.backup_type === 'project') {
    return {
      label: entry.include_audio
        ? t('settings.backup.kind.projectWithAudio')
        : t('settings.backup.kind.project'),
      cls: 'badge-ok',
    };
  }
  if (entry.backup_type === 'full') {
    return {
      label: entry.include_audio
        ? t('settings.backup.kind.fullWithAudio')
        : t('settings.backup.kind.fullDbOnly'),
      cls: 'badge-ok',
    };
  }
  if (entry.backup_type === 'pre_restore') {
    return { label: t('settings.backup.kind.preRestore'), cls: 'badge-warn' };
  }
  if (entry.backup_kind === 'pre_migrate') {
    return { label: t('settings.backup.kind.preMigrate'), cls: 'badge-muted' };
  }
  return { label: entry.backup_type, cls: 'badge-muted' };
}

interface BackupRestoreCardProps {
  activeJobsCount?: number;
  onDataRestored?: (newProjectId?: string) => Promise<void> | void;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function BackupRestoreCard({
  activeJobsCount = 0,
  onDataRestored,
  onNotify,
}: BackupRestoreCardProps) {
  const { t } = useI18n();
  const [data, setData] = useState<BackupListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [includeAudio, setIncludeAudio] = useState(false);
  const [note, setNote] = useState('');
  const [creating, setCreating] = useState(false);
  const [autoEnabled, setAutoEnabled] = useState(true);
  const [autoRetention, setAutoRetention] = useState(10);
  const [savingAuto, setSavingAuto] = useState(false);

  const [inspectResult, setInspectResult] = useState<BackupInspectResponse | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [confirmFullRestore, setConfirmFullRestore] = useState(false);
  const [projectNameOverride, setProjectNameOverride] = useState('');
  const [restoring, setRestoring] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listBackups();
      setData(res);
      setAutoEnabled(res.auto_backup_enabled);
      setAutoRetention(res.auto_backup_retention);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const handleCreateFullBackup = async () => {
    setCreating(true);
    try {
      const res = await api.createFullBackup({ include_audio: includeAudio, note });
      setNote('');
      await refresh();
      onNotify(
        t('settings.backup.notifyCreated', {
          filename: res.filename,
          size: formatBytes(res.file_size),
        }),
        false,
        {
          label: t('common.openFolder'),
          onClick: () => {
            void api.openFolder(res.path).catch((e) => {
              onNotify(e instanceof Error ? e.message : String(e), true);
            });
          },
        },
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setCreating(false);
    }
  };

  const handleSaveAutoPolicy = async () => {
    setSavingAuto(true);
    try {
      const clamped = Math.max(1, Math.min(50, Number(autoRetention) || 10));
      setAutoRetention(clamped);
      await api.updateSettings({
        auto_backup_enabled: autoEnabled,
        auto_backup_retention: clamped,
      });
      await refresh();
      onNotify(t('settings.backup.notifyAutoSaved'));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSavingAuto(false);
    }
  };

  const handleInspectZip = async (zipPath?: string) => {
    setInspecting(true);
    try {
      const res = await api.inspectBackup(
        zipPath ? { zip_path: zipPath } : { use_native_dialog: true },
      );
      if (res.cancelled) return;
      setConfirmFullRestore(false);
      setProjectNameOverride(
        res.project_name
          ? t('settings.backup.restoredProjectName', { name: res.project_name })
          : '',
      );
      setInspectResult(res);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setInspecting(false);
    }
  };

  const handleExecuteRestore = async () => {
    if (!inspectResult) return;
    setRestoring(true);
    try {
      if (inspectResult.backup_type === 'full') {
        const res = await api.restoreFullBackup(inspectResult.path, true);
        setInspectResult(null);
        await refresh();
        if (onDataRestored) await onDataRestored();
        onNotify(
          t('settings.backup.notifyFullRestored', { dir: res.pre_restore_backup_dir }),
        );
        window.setTimeout(() => window.location.reload(), 900);
      } else {
        const res = await api.restoreProjectBackup(
          inspectResult.path,
          projectNameOverride.trim() || null,
        );
        setInspectResult(null);
        await refresh();
        if (onDataRestored) await onDataRestored(res.project.id);
        onNotify(
          t('settings.backup.notifyProjectRestored', {
            name: res.project.name,
            dialogues: res.imported_dialogues,
            takes: res.restored_takes,
          }),
        );
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRestoring(false);
    }
  };

  const handleDelete = async (entry: BackupEntry) => {
    if (!window.confirm(t('settings.backup.confirmDelete', { filename: entry.filename }))) {
      return;
    }
    try {
      await api.deleteBackup(entry.filename);
      await refresh();
      onNotify(t('settings.backup.notifyDeleted', { filename: entry.filename }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  return (
    <div className="card">
      <div className="card-title">
        <span className="row" style={{ gap: 6 }}>
          <Archive size={14} /> {t('settings.backup.title')}
        </span>
        <div className="row" style={{ gap: 6 }}>
          <button
            type="button"
            className="small"
            disabled={inspecting}
            onClick={() => void handleInspectZip()}
          >
            <RotateCcw size={12} />{' '}
            {inspecting ? t('settings.backup.inspecting') : t('settings.backup.restoreFromZipButton')}
          </button>
          {data?.backups_dir && (
            <button
              type="button"
              className="small"
              onClick={() => {
                void api.openFolder(data.backups_dir).catch((e) => {
                  onNotify(e instanceof Error ? e.message : String(e), true);
                });
              }}
            >
              <FolderOpen size={12} /> {t('common.openFolder')}
            </button>
          )}
        </div>
      </div>

      <div className="form-grid">
        <span className="form-label">{t('settings.backup.manualLabel')}</span>
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 10 }}>
            <label className="row" style={{ cursor: 'pointer', fontSize: 12.5 }}>
              <input
                type="checkbox"
                checked={includeAudio}
                onChange={(e) => setIncludeAudio(e.target.checked)}
              />
              <span>
                {t('settings.backup.includeAudio')}
                {data?.estimate && (
                  <span className="muted mono" style={{ marginLeft: 6, fontSize: 11.5 }}>
                    {t('settings.backup.estimateSummary', {
                      dbOnly: formatBytes(data.estimate.db_only_estimate_bytes),
                      withAudio: formatBytes(data.estimate.with_audio_estimate_bytes),
                      files: data.estimate.takes_files + data.estimate.variants_files,
                    })}
                  </span>
                )}
              </span>
            </label>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <input
              style={{ flex: 1 }}
              placeholder={t('settings.backup.notePlaceholder')}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            <button
              type="button"
              className="primary small"
              disabled={creating}
              onClick={() => void handleCreateFullBackup()}
            >
              <HardDriveDownload size={12} />{' '}
              {creating
                ? t('common.creating')
                : includeAudio
                  ? t('settings.backup.createFullWithAudio')
                  : t('settings.backup.createFullDbOnly')}
            </button>
          </div>
          <div className="muted" style={{ fontSize: 11.5, lineHeight: 1.5 }}>
            <ShieldCheck size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
            {t('settings.backup.securityNoticeBefore')}
            <code className="mono">config/google_oauth/</code>
            {t('settings.backup.securityNoticeAfter')}
          </div>
        </div>

        <span className="form-label">{t('settings.backup.autoLabel')}</span>
        <div className="row-wrap" style={{ gap: 10, alignItems: 'center' }}>
          <label className="row" style={{ cursor: 'pointer', fontSize: 12.5 }}>
            <input
              type="checkbox"
              checked={autoEnabled}
              onChange={(e) => setAutoEnabled(e.target.checked)}
            />
            <span>{t('settings.backup.autoEnabledLabel')}</span>
          </label>
          <label className="row" style={{ gap: 4, fontSize: 12 }}>
            <span className="muted">{t('settings.backup.retentionLabel')}</span>
            <input
              type="number"
              min={1}
              max={50}
              style={{ width: 64 }}
              value={autoRetention}
              onChange={(e) => setAutoRetention(Number(e.target.value))}
            />
          </label>
          <button
            type="button"
            className="small"
            disabled={savingAuto}
            onClick={() => void handleSaveAutoPolicy()}
          >
            {savingAuto ? t('common.saving') : t('settings.backup.saveAutoButton')}
          </button>
          <span className="muted" style={{ fontSize: 11 }}>
            {t('settings.backup.autoHint')}
          </span>
        </div>

        <span className="form-label">{t('settings.backup.savedListLabel')}</span>
        <div>
          {loading && !data ? (
            <div className="muted" style={{ fontSize: 12 }}>
              {t('common.loading')}
            </div>
          ) : !data || data.backups.length === 0 ? (
            <div className="muted" style={{ fontSize: 12 }}>
              {t('settings.backup.empty')}
            </div>
          ) : (
            <div style={{ maxHeight: 240, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
              <table className="data-table" style={{ margin: 0 }}>
                <thead>
                  <tr>
                    <th style={{ width: 125 }}>{t('settings.backup.colKind')}</th>
                    <th>{t('settings.backup.colFileNote')}</th>
                    <th style={{ width: 90 }}>{t('settings.backup.colSize')}</th>
                    <th style={{ width: 145 }}>{t('settings.backup.colDate')}</th>
                    <th style={{ width: 160 }}>{t('settings.backup.colActions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.backups.map((b) => {
                    const badge = backupKindMeta(b, t);
                    const canRestore =
                      b.format === 'zip' && (b.backup_type === 'full' || b.backup_type === 'project');
                    return (
                      <tr key={b.filename}>
                        <td>
                          <span className={`badge ${badge.cls}`}>{badge.label}</span>
                        </td>
                        <td>
                          <div className="mono" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
                            {b.filename}
                          </div>
                          {(b.note || b.project_name) && (
                            <div className="muted" style={{ fontSize: 11 }}>
                              {b.project_name
                                ? t('settings.backup.targetPrefix', { name: b.project_name })
                                : ''}
                              {b.project_name && b.note ? ' / ' : ''}
                              {b.note}
                            </div>
                          )}
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          {formatBytes(b.file_size)}
                        </td>
                        <td className="mono muted" style={{ fontSize: 11 }}>
                          {b.modified_at.replace('T', ' ').slice(0, 19)}
                        </td>
                        <td>
                          <div className="row" style={{ gap: 4 }}>
                            {canRestore && (
                              <button
                                type="button"
                                className="small"
                                disabled={inspecting}
                                onClick={() => void handleInspectZip(b.path)}
                              >
                                <RotateCcw size={11} /> {t('settings.backup.verifyRestoreButton')}
                              </button>
                            )}
                            <button
                              type="button"
                              className="small icon-btn"
                              title={t('settings.backup.revealInExplorer')}
                              aria-label={t('settings.backup.revealInExplorer')}
                              onClick={() => {
                                void api.openFolder(b.path).catch((e) => {
                                  onNotify(e instanceof Error ? e.message : String(e), true);
                                });
                              }}
                            >
                              <FolderOpen size={11} />
                            </button>
                            <button
                              type="button"
                              className="small icon-btn"
                              title={t('common.delete')}
                              aria-label={t('common.delete')}
                              onClick={() => void handleDelete(b)}
                            >
                              <Trash2 size={11} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <ModalDialog
        open={Boolean(inspectResult)}
        title={
          inspectResult?.backup_type === 'project'
            ? t('settings.backup.modal.titleProject')
            : t('settings.backup.modal.titleFull')
        }
        onClose={() => {
          if (!restoring) setInspectResult(null);
        }}
        maxWidth={560}
        footer={
          <>
            <button type="button" disabled={restoring} onClick={() => setInspectResult(null)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={
                restoring ||
                !inspectResult?.valid ||
                (inspectResult?.backup_type === 'full' && (!confirmFullRestore || activeJobsCount > 0))
              }
              onClick={() => void handleExecuteRestore()}
            >
              <RotateCcw size={12} />{' '}
              {restoring
                ? t('settings.backup.modal.restoring')
                : inspectResult?.backup_type === 'project'
                  ? t('settings.backup.modal.confirmProject')
                  : t('settings.backup.modal.confirmFull')}
            </button>
          </>
        }
      >
        {inspectResult && (
          <div style={{ display: 'grid', gap: 10, fontSize: 12.5 }}>
            <div className="card-subtle" style={{ padding: '10px 12px', display: 'grid', gap: 4 }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <span className={`badge ${inspectResult.valid ? 'badge-ok' : 'badge-danger'}`}>
                  {inspectResult.valid
                    ? t('settings.backup.modal.validBadge')
                    : t('settings.backup.modal.invalidBadge')}
                </span>
                <span className="badge badge-info">
                  {inspectResult.backup_type === 'project'
                    ? t('settings.backup.modal.typeProject')
                    : t('settings.backup.modal.typeFull')}
                </span>
                <span className="badge badge-muted">
                  {t('settings.backup.modal.schemaBadge', {
                    schema: inspectResult.db_schema_version,
                    app: inspectResult.app_version || '?',
                  })}
                </span>
              </div>
              <div className="mono" style={{ fontSize: 11.5, marginTop: 4, wordBreak: 'break-all' }}>
                {t('settings.backup.modal.fileSummary', {
                  filename: inspectResult.filename,
                  size: formatBytes(inspectResult.file_size),
                  files: inspectResult.verified_files,
                })}
              </div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                {inspectResult.include_audio
                  ? t('settings.backup.modal.createdWithAudio', {
                      date: inspectResult.created_at,
                      count: inspectResult.audio_file_count,
                    })
                  : t('settings.backup.modal.createdDbOnly', {
                      date: inspectResult.created_at,
                    })}
              </div>
              <div className="row-wrap" style={{ gap: 8, marginTop: 4, fontSize: 11.5 }}>
                {Object.entries(inspectResult.counts).map(([k, v]) => (
                  <span key={k} className="mono">
                    {k}: <strong>{v}</strong>
                  </span>
                ))}
              </div>
            </div>

            {inspectResult.errors.length > 0 && (
              <div className="callout-danger" role="alert">
                {inspectResult.errors.map((err, i) => (
                  <div key={i}>• {err}</div>
                ))}
              </div>
            )}

            {inspectResult.warnings.length > 0 && (
              <div className="callout-info">
                {inspectResult.warnings.map((w, i) => (
                  <div key={i}>• {w}</div>
                ))}
              </div>
            )}

            {inspectResult.valid && inspectResult.backup_type === 'project' && (
              <div style={{ display: 'grid', gap: 6 }}>
                <span className="form-label">{t('settings.backup.modal.newProjectNameLabel')}</span>
                <input
                  value={projectNameOverride}
                  onChange={(e) => setProjectNameOverride(e.target.value)}
                  placeholder={t('settings.backup.modal.newProjectNamePlaceholder')}
                />
              </div>
            )}

            {inspectResult.valid && inspectResult.backup_type === 'full' && (
              <>
                {activeJobsCount > 0 && (
                  <div className="callout-danger" role="alert">
                    {t('settings.backup.modal.activeJobsWarning', { count: activeJobsCount })}
                  </div>
                )}
                <div className="callout-info">
                  {t('settings.backup.modal.preRestoreNoticeBefore')}
                  <code className="mono">{t('settings.backup.modal.preRestorePath')}</code>
                  {t('settings.backup.modal.preRestoreNoticeAfter')}
                </div>
                <label className="row" style={{ cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={confirmFullRestore}
                    onChange={(e) => setConfirmFullRestore(e.target.checked)}
                  />
                  <span>{t('settings.backup.modal.confirmCheckbox')}</span>
                </label>
              </>
            )}
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
