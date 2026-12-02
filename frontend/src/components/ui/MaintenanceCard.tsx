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
import type { SystemIntegrityResponse, SystemLogsResponse } from '../../types/api';

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

const STORAGE_LABELS: Record<string, string> = {
  database: 'SQLite DB',
  outputs_takes: '生成音声 (Takes)',
  outputs_variants: '加工音声 (Variants)',
  assets: '管理下音声素材',
  exports: 'エクスポート出力',
  backups: 'バックアップ',
  cache_previews: '試し読みキャッシュ',
  cache_waveforms: '波形キャッシュ',
  logs: 'ログ',
};

interface MaintenanceCardProps {
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function MaintenanceCard({ onNotify }: MaintenanceCardProps) {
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
            onNotify('DB・音声ファイルの整合性チェックに問題はありませんでした。');
          } else {
            onNotify(
              `整合性チェック完了：DB=${res.db_ok ? 'OK' : '要確認'} / 音声問題=${totalIssues} 件`,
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
    [onNotify],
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
        `キャッシュと一時ファイルを整理しました（${res.deleted_files} ファイル / ${formatBytes(res.freed_bytes)} 解放）。生成済み音声・DB は保護されています。`,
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
        `診断情報 JSON を出力しました（${res.filename}）。OAuth 認証情報・台本本文は含まれません。`,
        false,
        {
          label: 'フォルダを開く',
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
          <HardDrive size={14} /> ストレージ・DB／音声整合性診断・キャッシュ整理・ログ
        </span>
        <div className="row" style={{ gap: 6 }}>
          <button
            type="button"
            className="small"
            disabled={checking}
            onClick={() => void runCheck(true, true)}
          >
            <RefreshCw size={12} /> {checking ? 'チェック中...' : '整合性チェックを実行'}
          </button>
          <button
            type="button"
            className="small"
            disabled={cleaning}
            title="試し読みキャッシュ・波形キャッシュ・孤立 .tmp ファイルのみ削除します（生成済み Take/Variant や DB は削除しません）"
            onClick={() => void handleCleanupCache()}
          >
            <Sparkles size={12} /> {cleaning ? '整理中...' : `キャッシュ整理 (${formatBytes(cacheBytes)})`}
          </button>
          <button
            type="button"
            className="small"
            disabled={exportingDiag}
            onClick={() => void handleExportDiagnostics()}
          >
            <FileDown size={12} /> {exportingDiag ? '出力中...' : '診断情報を出力'}
          </button>
        </div>
      </div>

      {integrity && (
        <div className="form-grid">
          <span className="form-label">整合性ステータス</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            <span className={`badge ${integrity.db_ok ? 'badge-ok' : 'badge-danger'}`}>
              {integrity.db_ok ? '✓ SQLite DB 正常' : '✕ DB 異常あり'}
            </span>
            <span className={`badge ${integrity.foreign_key_ok ? 'badge-ok' : 'badge-warn'}`}>
              {integrity.foreign_key_ok
                ? '✓ 外部キー整合 OK'
                : `! 外部キー不整合 (${integrity.foreign_key_violations})`}
            </span>
            <span className={`badge ${audioIssueTotal === 0 ? 'badge-ok' : 'badge-warn'}`}>
              {audioIssueTotal === 0
                ? `✓ 生成音声正常 (Take ${integrity.audio_check.total_takes} / 派生 ${integrity.audio_check.total_variants})`
                : `! 音声欠損/破損 ${audioIssueTotal} 件`}
            </span>
            <span className={`badge ${integrity.disk.low_space_warning ? 'badge-danger' : 'badge-info'}`}>
              空き容量: {formatBytes(integrity.disk.free_bytes)} / {formatBytes(integrity.disk.total_bytes)}
            </span>
          </div>

          <span className="form-label">フォルダ使用量</span>
          <div className="row-wrap" style={{ gap: 8, fontSize: 11.5 }}>
            {Object.entries(integrity.storage).map(([k, v]) => (
              <span
                key={k}
                className="card-subtle mono"
                style={{ padding: '3px 7px', borderRadius: 5 }}
              >
                {STORAGE_LABELS[k] ?? k}: <strong>{formatBytes(v.bytes)}</strong> ({v.files})
              </span>
            ))}
            {integrity.orphan_tmp_files.count > 0 && (
              <span className="badge badge-warn">
                孤立一時ファイル: {integrity.orphan_tmp_files.count} 件 (
                {formatBytes(integrity.orphan_tmp_files.bytes)})
              </span>
            )}
          </div>

          {integrity.audio_check.issues.length > 0 && (
            <>
              <span className="form-label">検出された音声問題</span>
              <div className="callout-danger" style={{ fontSize: 11.5, maxHeight: 150, overflow: 'auto' }}>
                <div style={{ marginBottom: 4 }}>
                  <ShieldAlert size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                  欠損・不完全ファイル（自動削除は行っていません）：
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
            <Terminal size={13} /> バックエンド直近ログ（秘密情報自動マスク済み）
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
              <option value="">すべてのレベル</option>
              <option value="WARNING">WARNING のみ</option>
              <option value="ERROR">ERROR のみ</option>
            </select>
            <button
              type="button"
              className="small"
              disabled={loadingLogs}
              onClick={() => void handleLoadLogs()}
            >
              <RefreshCw size={11} /> {loadingLogs ? '読込中...' : 'ログを更新'}
            </button>
            {logs && (
              <span className="mono muted" style={{ fontSize: 11 }}>
                {logs.log_path}（{logs.returned_lines} / {logs.total_lines} 行）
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
            {logs && logs.lines.length > 0 ? logs.lines.join('\n') : 'ログエントリがありません。'}
          </pre>
        </div>
      </details>
    </div>
  );
}
