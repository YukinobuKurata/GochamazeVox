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
import type { BackupEntry, BackupInspectResponse, BackupListResponse } from '../../types/api';
import { ModalDialog } from './ModalDialog';

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function backupKindLabel(entry: BackupEntry): { label: string; cls: string } {
  if (entry.backup_kind === 'auto_daily') {
    return { label: '自動日次', cls: 'badge-info' };
  }
  if (entry.backup_type === 'project') {
    return { label: entry.include_audio ? 'プロジェクト (WAV込)' : 'プロジェクト', cls: 'badge-ok' };
  }
  if (entry.backup_type === 'full') {
    return { label: entry.include_audio ? '全体 (WAV込)' : '全体 (DBのみ)', cls: 'badge-ok' };
  }
  if (entry.backup_type === 'pre_restore') {
    return { label: '復元前退避', cls: 'badge-warn' };
  }
  if (entry.backup_kind === 'pre_migrate') {
    return { label: '移行前DB', cls: 'badge-muted' };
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
        `バックアップを作成しました（${res.filename} / ${formatBytes(res.file_size)}）。`,
        false,
        {
          label: 'フォルダを開く',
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
      onNotify('自動バックアップ設定を保存しました。');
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
      setProjectNameOverride(res.project_name ? `${res.project_name} (復元)` : '');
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
          `全体バックアップを復元しました（退避先: ${res.pre_restore_backup_dir}）。画面を再読み込みして最新データを反映します。`,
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
          `プロジェクト「${res.project.name}」を新規プロジェクトとして復元しました（セリフ ${res.imported_dialogues} 件 / Take ${res.restored_takes} 件）。`,
        );
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRestoring(false);
    }
  };

  const handleDelete = async (entry: BackupEntry) => {
    if (!window.confirm(`バックアップ「${entry.filename}」を削除しますか？（元に戻せません）`)) {
      return;
    }
    try {
      await api.deleteBackup(entry.filename);
      await refresh();
      onNotify(`バックアップを削除しました（${entry.filename}）。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  return (
    <div className="card">
      <div className="card-title">
        <span className="row" style={{ gap: 6 }}>
          <Archive size={14} /> バックアップ ＆ 復元（SQLite オンラインバックアップ）
        </span>
        <div className="row" style={{ gap: 6 }}>
          <button
            type="button"
            className="small"
            disabled={inspecting}
            onClick={() => void handleInspectZip()}
          >
            <RotateCcw size={12} /> {inspecting ? '検証中...' : 'ZIP を選んで復元...'}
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
              <FolderOpen size={12} /> フォルダを開く
            </button>
          )}
        </div>
      </div>

      <div className="form-grid">
        <span className="form-label">手動バックアップ</span>
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 10 }}>
            <label className="row" style={{ cursor: 'pointer', fontSize: 12.5 }}>
              <input
                type="checkbox"
                checked={includeAudio}
                onChange={(e) => setIncludeAudio(e.target.checked)}
              />
              <span>
                生成済み音声（WAV）も ZIP に含める
                {data?.estimate && (
                  <span className="muted mono" style={{ marginLeft: 6, fontSize: 11.5 }}>
                    （目安: DBのみ {formatBytes(data.estimate.db_only_estimate_bytes)} / WAV込{' '}
                    {formatBytes(data.estimate.with_audio_estimate_bytes)}・
                    {data.estimate.takes_files + data.estimate.variants_files} ファイル）
                  </span>
                )}
              </span>
            </label>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <input
              style={{ flex: 1 }}
              placeholder="任意のメモ（例：動画第5話 生成完了時点）"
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
              {creating ? '作成中...' : includeAudio ? '全体バックアップ作成 (WAV込)' : '全体バックアップ作成 (DBのみ)'}
            </button>
          </div>
          <div className="muted" style={{ fontSize: 11.5, lineHeight: 1.5 }}>
            <ShieldCheck size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
            Google OAuth 認証情報（<code className="mono">config/google_oauth/</code>）・ログ・キャッシュ・外部モデル／LoRA はセキュリティと容量保護のため常に除外されます。
          </div>
        </div>

        <span className="form-label">自動バックアップ</span>
        <div className="row-wrap" style={{ gap: 10, alignItems: 'center' }}>
          <label className="row" style={{ cursor: 'pointer', fontSize: 12.5 }}>
            <input
              type="checkbox"
              checked={autoEnabled}
              onChange={(e) => setAutoEnabled(e.target.checked)}
            />
            <span>アプリ起動時に 1 日 1 回・軽量 DB バックアップを自動作成</span>
          </label>
          <label className="row" style={{ gap: 4, fontSize: 12 }}>
            <span className="muted">保持世代数:</span>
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
            {savingAuto ? '保存中...' : '自動設定を保存'}
          </button>
          <span className="muted" style={{ fontSize: 11 }}>
            ※ DB マイグレーション直前・全体復元直前にも自動退避されます。手動バックアップは自動削除されません。
          </span>
        </div>

        <span className="form-label">保存済み一覧</span>
        <div>
          {loading && !data ? (
            <div className="muted" style={{ fontSize: 12 }}>読み込み中...</div>
          ) : !data || data.backups.length === 0 ? (
            <div className="muted" style={{ fontSize: 12 }}>まだバックアップはありません。</div>
          ) : (
            <div style={{ maxHeight: 240, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
              <table className="data-table" style={{ margin: 0 }}>
                <thead>
                  <tr>
                    <th style={{ width: 125 }}>種別</th>
                    <th>ファイル名 / メモ</th>
                    <th style={{ width: 90 }}>サイズ</th>
                    <th style={{ width: 145 }}>日時</th>
                    <th style={{ width: 160 }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.backups.map((b) => {
                    const badge = backupKindLabel(b);
                    const canRestore = b.format === 'zip' && (b.backup_type === 'full' || b.backup_type === 'project');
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
                              {b.project_name ? `対象: ${b.project_name}` : ''}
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
                                <RotateCcw size={11} /> 検証・復元
                              </button>
                            )}
                            <button
                              type="button"
                              className="small icon-btn"
                              title="エクスプローラーで表示"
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
                              title="削除"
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
            ? 'プロジェクトバックアップの復元確認'
            : '全体バックアップの復元確認（ドライラン検証）'
        }
        onClose={() => {
          if (!restoring) setInspectResult(null);
        }}
        maxWidth={560}
        footer={
          <>
            <button type="button" disabled={restoring} onClick={() => setInspectResult(null)}>
              キャンセル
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
                ? '復元中...'
                : inspectResult?.backup_type === 'project'
                  ? '新規プロジェクトとして復元'
                  : '退避して全体復元を実行'}
            </button>
          </>
        }
      >
        {inspectResult && (
          <div style={{ display: 'grid', gap: 10, fontSize: 12.5 }}>
            <div className="card-subtle" style={{ padding: '10px 12px', display: 'grid', gap: 4 }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <span className={`badge ${inspectResult.valid ? 'badge-ok' : 'badge-danger'}`}>
                  {inspectResult.valid ? '✓ 検証合格（SHA-256 一致）' : '✕ 検証エラー'}
                </span>
                <span className="badge badge-info">
                  種別: {inspectResult.backup_type === 'project' ? 'プロジェクト単位' : 'アプリ全体'}
                </span>
                <span className="badge badge-muted">
                  スキーマ v{inspectResult.db_schema_version} / アプリ v{inspectResult.app_version || '?'}
                </span>
              </div>
              <div className="mono" style={{ fontSize: 11.5, marginTop: 4, wordBreak: 'break-all' }}>
                {inspectResult.filename}（{formatBytes(inspectResult.file_size)} / 検証済ファイル {inspectResult.verified_files} 件）
              </div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                作成日時: {inspectResult.created_at}
                {inspectResult.include_audio
                  ? ` ・ 音声ファイル ${inspectResult.audio_file_count} 件同梱`
                  : ' ・ DB／メタデータのみ（音声ファイルなし）'}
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
                <span className="form-label">復元先の新規プロジェクト名（既存プロジェクトは上書きされません）</span>
                <input
                  value={projectNameOverride}
                  onChange={(e) => setProjectNameOverride(e.target.value)}
                  placeholder="空欄の場合は自動命名されます"
                />
              </div>
            )}

            {inspectResult.valid && inspectResult.backup_type === 'full' && (
              <>
                {activeJobsCount > 0 && (
                  <div className="callout-danger" role="alert">
                    現在 {activeJobsCount} 件の生成ジョブが進行中または待機中です。完了・停止してから実行してください。
                  </div>
                )}
                <div className="callout-info">
                  復元開始の直前に、現在のデータベースは{' '}
                  <code className="mono">user-data/backups/pre-restore_&lt;日時&gt;/</code>{' '}
                  へ自動退避されます。途中でエラーが発生した場合は自動で元の状態へ戻ります。
                </div>
                <label className="row" style={{ cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={confirmFullRestore}
                    onChange={(e) => setConfirmFullRestore(e.target.checked)}
                  />
                  <span>現在のデータベースをこのバックアップで復元することに同意します</span>
                </label>
              </>
            )}
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
