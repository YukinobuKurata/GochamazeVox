import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Check, Mic, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import type { ProjectStalenessReport } from '../../types/api';
import { STALENESS_FLAG_META } from '../../utils/format';
import { ModalDialog } from './ModalDialog';

interface StalenessReportModalProps {
  open: boolean;
  projectId: string | null;
  onClose: () => void;
  onChanged?: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function StalenessReportModal({
  open,
  projectId,
  onClose,
  onChanged,
  onNotify,
}: StalenessReportModalProps) {
  const [report, setReport] = useState<ProjectStalenessReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [flagFilter, setFlagFilter] = useState<string>('all');
  const [showAcknowledged, setShowAcknowledged] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  const loadScan = async () => {
    if (!projectId) return;
    setLoading(true);
    try {
      const res = await api.scanProjectStaleness(projectId, {
        sync_flags: true,
        include_acknowledged: true,
      });
      setReport(res);
      setSelectedIds(
        new Set(
          res.items
            .filter((it) => !it.acknowledged && it.needs_regeneration)
            .map((it) => it.dialogue_character_id),
        ),
      );
      if (onChanged) {
        await onChanged();
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && projectId) {
      void loadScan();
    }
  }, [open, projectId]);

  const visibleItems = useMemo(() => {
    if (!report) return [];
    return report.items.filter((it) => {
      if (!showAcknowledged && it.acknowledged) return false;
      if (flagFilter !== 'all') {
        const list = it.acknowledged ? it.detected_flags : it.flags;
        if (!list.includes(flagFilter)) return false;
      }
      return true;
    });
  }, [report, showAcknowledged, flagFilter]);

  const handleEnqueueSelected = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    setBusy(true);
    try {
      const res = await api.enqueueJobs(ids, 1, true);
      if (onChanged) await onChanged();
      onNotify(
        `変更差分のある ${res.enqueued.length} 件を再生成キューへ登録しました（スキップ ${res.skipped.length} 件）。`,
      );
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleAcknowledgeSelected = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    setBusy(true);
    try {
      for (const dcId of ids) {
        await api.acknowledgeStaleness(dcId, 'all');
      }
      await loadScan();
      if (onChanged) await onChanged();
      onNotify(`${ids.length} 件の差分警告を確認済みにし、現在の採用音声を維持しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title="台本・設定・辞書・参照素材の差分レポート（正規化ハッシュ検出）"
      onClose={onClose}
      maxWidth={920}
      footer={
        <>
          <button type="button" onClick={onClose} disabled={busy}>
            閉じる
          </button>
          <button
            type="button"
            disabled={busy || selectedIds.size === 0}
            title="既存音声のまま採用を維持し、再生成推奨マークを外します"
            onClick={() => void handleAcknowledgeSelected()}
          >
            <Check size={12} /> 選択を「確認済み・現採用維持」({selectedIds.size}件)
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || selectedIds.size === 0}
            onClick={() => void handleEnqueueSelected()}
          >
            <Mic size={12} /> 選択した音声を再生成 ({selectedIds.size}件)
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="row-wrap" style={{ justifyContent: 'space-between', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 6 }}>
            <span className="badge badge-info">
              スキャン対象: {report?.scanned_count ?? 0} 件（生成済み）
            </span>
            <span
              className={`badge ${(report?.regen_recommended_count ?? 0) > 0 ? 'badge-warn' : 'badge-ok'}`}
            >
              <AlertTriangle size={11} /> 再生成推奨: {report?.regen_recommended_count ?? 0} 件
            </span>
            {(report?.reprocess_recommended_count ?? 0) > 0 && (
              <span className="badge badge-info">
                再加工推奨: {report?.reprocess_recommended_count ?? 0} 件
              </span>
            )}
            {(report?.acknowledged_count ?? 0) > 0 && (
              <span className="badge badge-muted">
                確認済み維持: {report?.acknowledged_count ?? 0} 件
              </span>
            )}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <label className="row" style={{ cursor: 'pointer', fontSize: 12 }}>
              <input
                type="checkbox"
                checked={showAcknowledged}
                onChange={(e) => setShowAcknowledged(e.target.checked)}
              />
              確認済みも表示
            </label>
            <button
              type="button"
              className="small"
              disabled={loading}
              onClick={() => void loadScan()}
            >
              <RefreshCw size={11} /> 再スキャン
            </button>
          </div>
        </div>

        {/* Flag category filter pills */}
        <div className="row-wrap" style={{ gap: 5 }}>
          <button
            type="button"
            className={`small ${flagFilter === 'all' ? 'primary' : ''}`}
            onClick={() => setFlagFilter('all')}
          >
            すべて ({report?.stale_count ?? 0})
          </button>
          {Object.entries(STALENESS_FLAG_META).map(([key, meta]) => {
            const cnt = report?.counts_by_flag?.[key] ?? 0;
            return (
              <button
                key={key}
                type="button"
                className={`small ${flagFilter === key ? 'primary' : ''}`}
                onClick={() => setFlagFilter(key)}
              >
                {meta.shortLabel} ({cnt})
              </button>
            );
          })}
        </div>

        <div className="muted" style={{ fontSize: 11.5 }}>
          ※ 実際の生成条件（読み上げ文・Caption・話速/目標秒数・モデル・参照素材・LoRA）の正規化ハッシュ差分のみを検出します。字幕のみ修正（手動読み指定時）・メモ・並び順・サムネイル・別キャラ変更では誤検知しません。
        </div>

        {loading ? (
          <div className="muted" style={{ padding: 24, textAlign: 'center' }}>
            生成済み音声との差分をスキャン中...
          </div>
        ) : visibleItems.length === 0 ? (
          <div className="card-subtle muted" style={{ padding: 20, textAlign: 'center' }}>
            該当する設定・台本・辞書・素材の不整合はありません。
          </div>
        ) : (
          <div
            style={{
              maxHeight: 410,
              overflow: 'auto',
              border: '1px solid var(--border)',
              borderRadius: 8,
            }}
          >
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 30 }}>
                    <input
                      type="checkbox"
                      aria-label="表示中をすべて選択"
                      checked={
                        visibleItems.length > 0 &&
                        visibleItems.every((i) => selectedIds.has(i.dialogue_character_id))
                      }
                      onChange={(e) => {
                        if (e.target.checked) {
                          setSelectedIds(new Set(visibleItems.map((i) => i.dialogue_character_id)));
                        } else {
                          setSelectedIds(new Set());
                        }
                      }}
                    />
                  </th>
                  <th style={{ width: 130 }}>セリフ / キャラ</th>
                  <th style={{ width: 135 }}>検出された変更種別</th>
                  <th>変更前（基準 Take） → 現在設定</th>
                  <th style={{ width: 85 }}>状態</th>
                </tr>
              </thead>
              <tbody>
                {visibleItems.map((it) => {
                  const checked = selectedIds.has(it.dialogue_character_id);
                  const shownFlags = it.acknowledged ? it.detected_flags : it.flags;
                  return (
                    <tr key={it.dialogue_character_id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            setSelectedIds((prev) => {
                              const next = new Set(prev);
                              if (e.target.checked) next.add(it.dialogue_character_id);
                              else next.delete(it.dialogue_character_id);
                              return next;
                            });
                          }}
                        />
                      </td>
                      <td>
                        <div style={{ fontWeight: 600, fontSize: 11.5 }}>
                          #{it.order_index}{' '}
                          <span className="mono muted">({it.external_id || '-'})</span>
                        </div>
                        <div style={{ fontSize: 11.5 }}>{it.character_name}</div>
                        <div className="muted truncate" style={{ fontSize: 10.5, maxWidth: 120 }}>
                          {it.text}
                        </div>
                      </td>
                      <td>
                        <div className="row-wrap" style={{ gap: 3 }}>
                          {shownFlags.map((f) => {
                            const meta = STALENESS_FLAG_META[f];
                            return (
                              <span
                                key={f}
                                className={`badge ${meta?.badgeClass ?? 'badge-warn'}`}
                                style={{ fontSize: 10.5 }}
                              >
                                {meta?.shortLabel ?? f}
                              </span>
                            );
                          })}
                        </div>
                      </td>
                      <td style={{ fontSize: 11.5 }}>
                        {it.diffs.map((d, idx) => (
                          <div key={idx} style={{ marginBottom: idx < it.diffs.length - 1 ? 5 : 0 }}>
                            <span className="muted" style={{ fontSize: 10.5 }}>
                              [{d.label}]
                            </span>{' '}
                            <span className="muted" style={{ textDecoration: 'line-through' }}>
                              {d.before.slice(0, 60)}
                              {d.before.length > 60 ? '…' : ''}
                            </span>{' '}
                            <span style={{ color: 'var(--accent)', fontWeight: 600 }}>
                              → {d.after.slice(0, 60)}
                              {d.after.length > 60 ? '…' : ''}
                            </span>
                          </div>
                        ))}
                      </td>
                      <td>
                        <div style={{ display: 'grid', gap: 3 }}>
                          <span className="mono muted" style={{ fontSize: 10.5 }}>
                            基準 Take {it.baseline_take_number}
                          </span>
                          {it.has_adopted && (
                            <span className="badge badge-adopted" style={{ fontSize: 10 }}>
                              ★ 採用あり
                            </span>
                          )}
                          {it.acknowledged && (
                            <span className="badge badge-muted" style={{ fontSize: 10 }}>
                              確認済
                            </span>
                          )}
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
    </ModalDialog>
  );
}
