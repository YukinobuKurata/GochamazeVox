import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Check, Mic, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import type { DictionaryImpactReport } from '../../types/api';
import { ModalDialog } from './ModalDialog';

interface DictionaryImpactModalProps {
  open: boolean;
  projectId?: string | null;
  onClose: () => void;
  onChanged?: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function DictionaryImpactModal({
  open,
  projectId = null,
  onClose,
  onChanged,
  onNotify,
}: DictionaryImpactModalProps) {
  const [report, setReport] = useState<DictionaryImpactReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [showAcknowledged, setShowAcknowledged] = useState(false);

  const loadScan = async () => {
    setLoading(true);
    try {
      const res = await api.scanDictionaryImpact({
        project_id: projectId,
        sync_flags: true,
        include_acknowledged: true,
      });
      setReport(res);
      setSelectedIds(
        new Set(res.items.filter((i) => !i.acknowledged).map((i) => i.dialogue_character_id)),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      void loadScan();
    }
  }, [open, projectId]);

  const visibleItems = useMemo(() => {
    if (!report) return [];
    return showAcknowledged ? report.items : report.items.filter((i) => !i.acknowledged);
  }, [report, showAcknowledged]);

  const handleEnqueueSelected = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    setBusy(true);
    try {
      const res = await api.enqueueJobs(ids, 1, true);
      if (onChanged) await onChanged();
      onNotify(
        `辞書変更の影響を受けた ${res.enqueued.length} 件を再生成キューへ登録しました（スキップ ${res.skipped.length} 件）。`,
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
        await api.acknowledgeStaleness(dcId, 'dictionary_changed');
      }
      await loadScan();
      if (onChanged) await onChanged();
      onNotify(`${ids.length} 件を「警告確認済み（既存の音声を採用維持）」にしました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title="辞書変更の影響範囲レポート（実テキスト差分のみ検出）"
      onClose={onClose}
      maxWidth={860}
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
            <Mic size={12} /> 影響を受けた選択音声を再生成 ({selectedIds.size}件)
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="row-wrap" style={{ justifyContent: 'space-between', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 6 }}>
            <span className="badge badge-info">
              スキャン対象: {report?.scanned_count ?? 0} 件（生成済み音声）
            </span>
            <span
              className={`badge ${(report?.affected_count ?? 0) > 0 ? 'badge-warn' : 'badge-ok'}`}
            >
              <AlertTriangle size={11} /> 未確認の影響: {report?.affected_count ?? 0} 件
            </span>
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

        {report && report.affected_characters.length > 0 && (
          <div className="row-wrap" style={{ gap: 6 }}>
            <span className="muted" style={{ fontSize: 11.5 }}>影響キャラクター:</span>
            {report.affected_characters.map((c) => (
              <span key={c.character_id} className="char-count-chip">
                <span>{c.character_name}</span>
                <strong className="mono">{c.count}件</strong>
              </span>
            ))}
          </div>
        )}

        <div className="muted" style={{ fontSize: 11.5 }}>
          ※ 実際の読み上げ用テキスト（resolved_tts_text）が変化した音声のみを抽出しています。メモ変更や未使用単語の編集では再生成対象になりません。
        </div>

        {loading ? (
          <div className="muted" style={{ padding: 24, textAlign: 'center' }}>
            影響範囲をスキャン中...
          </div>
        ) : visibleItems.length === 0 ? (
          <div className="card-subtle muted" style={{ padding: 20, textAlign: 'center' }}>
            辞書変更によって読み上げ文が変化した生成済み音声はありません。
          </div>
        ) : (
          <div style={{ maxHeight: 400, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 8 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 30 }}>
                    <input
                      type="checkbox"
                      aria-label="すべて選択"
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
                  <th style={{ width: 130 }}>プロジェクト / キャラ</th>
                  <th>変更前 → 変更後の読み上げ文</th>
                  <th style={{ width: 150 }}>原因辞書項目</th>
                  <th style={{ width: 85 }}>状態</th>
                </tr>
              </thead>
              <tbody>
                {visibleItems.map((it) => {
                  const checked = selectedIds.has(it.dialogue_character_id);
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
                        <div style={{ fontWeight: 600, fontSize: 11.5 }}>{it.project_name}</div>
                        <div className="muted" style={{ fontSize: 11 }}>
                          #{it.order_index} ({it.external_id || '-'}) ・ {it.character_name}
                        </div>
                      </td>
                      <td style={{ fontSize: 11.5 }}>
                        <div className="muted" style={{ textDecoration: 'line-through' }}>
                          {it.before_resolved_tts_text}
                        </div>
                        <div style={{ fontWeight: 600, color: 'var(--accent)', marginTop: 2 }}>
                          → {it.after_resolved_tts_text}
                        </div>
                      </td>
                      <td style={{ fontSize: 11 }}>
                        {it.causing_entries.map((c, idx) => (
                          <div key={idx}>
                            <strong>{c.surface}</strong>:{' '}
                            <span className="mono">
                              {c.before_reading || '(元表記)'} → {c.after_reading || '(解除)'}
                            </span>
                            <div className="muted" style={{ fontSize: 10 }}>
                              {c.dictionary_name}
                            </div>
                          </div>
                        ))}
                      </td>
                      <td>
                        <div style={{ display: 'grid', gap: 3 }}>
                          <span className="mono muted" style={{ fontSize: 10.5 }}>
                            {it.take_count} Take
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
