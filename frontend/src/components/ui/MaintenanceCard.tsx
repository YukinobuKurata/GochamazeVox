import { useCallback, useEffect, useState } from 'react';
import {
  ChevronRight,
  FileDown,
  HardDrive,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Terminal,
} from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { SystemIntegrityResponse, SystemLogsResponse } from '../../types/api';

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

interface MaintenanceCardProps {
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function MaintenanceCard({ onNotify }: MaintenanceCardProps) {
  const { t, td } = useI18n();
  const [integrity, setIntegrity] = useState<SystemIntegrityResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [cleaning, setCleaning] = useState(false);
  const [exportingDiag, setExportingDiag] = useState(false);

  const [logs, setLogs] = useState<SystemLogsResponse | null>(null);
  const [logLevel, setLogLevel] = useState<string>('');
  const [loadingLogs, setLoadingLogs] = useState(false);

  const runCheck = useCallback(
    async (syncIncomplete = false, notifyResult = false) => {
      setChecking(true);
      try {
        const res = await api.getSystemIntegrity(syncIncomplete);
        setIntegrity(res);
        if (notifyResult) {
          const totalIssues =
            res.audio_check.missing_takes +
            res.audio_check.incomplete_takes +
            res.audio_check.missing_variants +
            res.audio_check.incomplete_variants;
          if (res.db_ok && res.foreign_key_ok && totalIssues === 0) {
            onNotify(t('settings.maint.notifyCheckOk'));
          } else {
            onNotify(
              t('settings.maint.notifyCheckIssues', {
                dbStatus: res.db_ok
                  ? t('settings.maint.dbStatusOk')
                  : t('settings.maint.dbStatusCheck'),
                issues: totalIssues,
              }),
              !res.db_ok || totalIssues > 0,
            );
          }
        }
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      } finally {
        setChecking(false);
      }
    },
    [onNotify, t],
  );

  useEffect(() => {
    void runCheck(false, false);
  }, [runCheck]);

  const handleCleanupCache = async () => {
    setCleaning(true);
    try {
      const res = await api.cleanupCache({ previews: true, waveforms: true, orphan_tmp: true });
      await runCheck(false, false);
      onNotify(
        t('settings.maint.notifyCacheCleaned', {
          files: res.deleted_files,
          size: formatBytes(res.freed_bytes),
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setCleaning(false);
    }
  };

  const handleLoadLogs = async (nextLevel = logLevel) => {
    setLoadingLogs(true);
    try {
      const res = await api.getSystemLogs(150, nextLevel || undefined);
      setLogs(res);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setLoadingLogs(false);
    }
  };

  const handleExportDiagnostics = async () => {
    setExportingDiag(true);
    try {
      const res = await api.exportDiagnosticsBundle();
      onNotify(
        t('settings.maint.notifyDiagExported', { filename: res.filename }),
        false,
        {
          label: t('common.openFolder'),
          onClick: () => {
            void api.openFolder(res.saved_path).catch((e) => {
              onNotify(e instanceof Error ? e.message : String(e), true);
            });
          },
        },
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setExportingDiag(false);
    }
  };

  const cacheBytes =
    (integrity?.storage.cache_previews?.bytes ?? 0) +
    (integrity?.storage.cache_waveforms?.bytes ?? 0) +
    (integrity?.orphan_tmp_files.bytes ?? 0);

  const audioIssueTotal = integrity
    ? integrity.audio_check.missing_takes +
      integrity.audio_check.incomplete_takes +
      integrity.audio_check.missing_variants +
      integrity.audio_check.incomplete_variants
    : 0;

  return (
    <div className="card">
      <div className="card-title">
        <span className="row" style={{ gap: 6 }}>
          <HardDrive size={14} /> {t('settings.maint.title')}
        </span>
        <div className="row" style={{ gap: 6 }}>
          <button
            type="button"
            className="small"
            disabled={checking}
            onClick={() => void runCheck(true, true)}
          >
            <RefreshCw size={12} />{' '}
            {checking ? t('settings.maint.checking') : t('settings.maint.runCheckButton')}
          </button>
          <button
            type="button"
            className="small"
            disabled={cleaning}
            title={t('settings.maint.cleanCacheTitle')}
            onClick={() => void handleCleanupCache()}
          >
            <Sparkles size={12} />{' '}
            {cleaning
              ? t('settings.maint.cleaning')
              : t('settings.maint.cleanCacheButton', { size: formatBytes(cacheBytes) })}
          </button>
          <button
            type="button"
            className="small"
            disabled={exportingDiag}
            onClick={() => void handleExportDiagnostics()}
          >
            <FileDown size={12} />{' '}
            {exportingDiag
              ? t('settings.maint.exportingDiag')
              : t('settings.maint.exportDiagButton')}
          </button>
        </div>
      </div>

      {integrity && (
        <div className="form-grid">
          <span className="form-label">{t('settings.maint.integrityStatus')}</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            <span className={`badge ${integrity.db_ok ? 'badge-ok' : 'badge-danger'}`}>
              {integrity.db_ok ? t('settings.maint.dbOk') : t('settings.maint.dbError')}
            </span>
            <span className={`badge ${integrity.foreign_key_ok ? 'badge-ok' : 'badge-warn'}`}>
              {integrity.foreign_key_ok
                ? t('settings.maint.fkOk')
                : t('settings.maint.fkError', { count: integrity.foreign_key_violations })}
            </span>
            <span className={`badge ${audioIssueTotal === 0 ? 'badge-ok' : 'badge-warn'}`}>
              {audioIssueTotal === 0
                ? t('settings.maint.audioOk', {
                    takes: integrity.audio_check.total_takes,
                    variants: integrity.audio_check.total_variants,
                  })
                : t('settings.maint.audioIssues', { count: audioIssueTotal })}
            </span>
            <span className={`badge ${integrity.disk.low_space_warning ? 'badge-danger' : 'badge-info'}`}>
              {t('settings.maint.diskFree', {
                free: formatBytes(integrity.disk.free_bytes),
                total: formatBytes(integrity.disk.total_bytes),
              })}
            </span>
          </div>

          <span className="form-label">{t('settings.maint.folderUsage')}</span>
          <div className="row-wrap" style={{ gap: 8, fontSize: 11.5 }}>
            {Object.entries(integrity.storage).map(([k, v]) => (
              <span
                key={k}
                className="card-subtle mono"
                style={{ padding: '3px 7px', borderRadius: 5 }}
              >
                {td(`settings.maint.storage.${k}`, k)}: <strong>{formatBytes(v.bytes)}</strong> (
                {v.files})
              </span>
            ))}
            {integrity.orphan_tmp_files.count > 0 && (
              <span className="badge badge-warn">
                {t('settings.maint.orphanTmp', {
                  count: integrity.orphan_tmp_files.count,
                  size: formatBytes(integrity.orphan_tmp_files.bytes),
                })}
              </span>
            )}
          </div>

          {integrity.audio_check.issues.length > 0 && (
            <>
              <span className="form-label">{t('settings.maint.detectedAudioIssues')}</span>
              <div className="callout-danger" style={{ fontSize: 11.5, maxHeight: 150, overflow: 'auto' }}>
                <div style={{ marginBottom: 4 }}>
                  <ShieldAlert size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                  {t('settings.maint.missingIncompleteNotice')}
                </div>
                {integrity.audio_check.issues.slice(0, 20).map((it) => (
                  <div key={`${it.kind}-${it.id}`} className="mono">
                    [{it.kind}] {it.reason} — {it.file_path}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      <details
        className="studio-details subtle"
        style={{ marginTop: 10, marginBottom: 0 }}
        onToggle={(e) => {
          if ((e.currentTarget as HTMLDetailsElement).open && !logs) {
            void handleLoadLogs();
          }
        }}
      >
        <summary>
          <span className="row" style={{ gap: 6 }}>
            <Terminal size={13} /> {t('settings.maint.logsSummary')}
          </span>
          <span className="details-chevron" aria-hidden="true">
            <ChevronRight size={14} />
          </span>
        </summary>
        <div className="studio-details-body" style={{ padding: '8px 12px', display: 'grid', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 6 }}>
            <select
              value={logLevel}
              onChange={(e) => {
                setLogLevel(e.target.value);
                void handleLoadLogs(e.target.value);
              }}
            >
              <option value="">{t('settings.maint.logLevelAll')}</option>
              <option value="WARNING">{t('settings.maint.logLevelWarning')}</option>
              <option value="ERROR">{t('settings.maint.logLevelError')}</option>
            </select>
            <button
              type="button"
              className="small"
              disabled={loadingLogs}
              onClick={() => void handleLoadLogs()}
            >
              <RefreshCw size={11} />{' '}
              {loadingLogs
                ? t('settings.maint.loadingLogs')
                : t('settings.maint.refreshLogsButton')}
            </button>
            {logs && (
              <span className="mono muted" style={{ fontSize: 11 }}>
                {t('settings.maint.logLinesInfo', {
                  path: logs.log_path,
                  returned: logs.returned_lines,
                  total: logs.total_lines,
                })}
              </span>
            )}
          </div>
          <pre
            className="mono"
            style={{
              margin: 0,
              padding: 8,
              maxHeight: 220,
              overflow: 'auto',
              background: 'var(--inset)',
              border: '1px solid var(--border)',
              borderRadius: 6,
              fontSize: 11,
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-all',
            }}
          >
            {logs && logs.lines.length > 0 ? logs.lines.join('\n') : t('settings.maint.noLogEntries')}
          </pre>
        </div>
      </details>
    </div>
  );
}
