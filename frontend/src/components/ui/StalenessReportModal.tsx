import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Check, Mic, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { ProjectStalenessReport } from '../../types/api';
import { STALENESS_FLAG_META, getStalenessFlagMeta } from '../../utils/format';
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
  const { locale, t } = useI18n();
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
        t('modal.staleness.enqueuedNotify', {
          enqueued: res.enqueued.length,
          skipped: res.skipped.length,
        }),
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
      onNotify(t('modal.staleness.acknowledgedNotify', { count: ids.length }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('modal.staleness.title')}
      onClose={onClose}
      maxWidth={920}
      footer={
        <>
          <button type="button" onClick={onClose} disabled={busy}>
            {t('common.close')}
          </button>
          <button
            type="button"
            disabled={busy || selectedIds.size === 0}
            title={t('modal.staleness.ackBtnTitle')}
            onClick={() => void handleAcknowledgeSelected()}
          >
            <Check size={12} /> {t('modal.staleness.ackBtn', { count: selectedIds.size })}
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || selectedIds.size === 0}
            onClick={() => void handleEnqueueSelected()}
          >
            <Mic size={12} /> {t('modal.staleness.regenBtn', { count: selectedIds.size })}
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="row-wrap" style={{ justifyContent: 'space-between', gap: 8 }}>
          <div className="row-wrap" style={{ gap: 6 }}>
            <span className="badge badge-info">
              {t('modal.staleness.scannedBadge', { count: report?.scanned_count ?? 0 })}
            </span>
            <span
              className={`badge ${(report?.regen_recommended_count ?? 0) > 0 ? 'badge-warn' : 'badge-ok'}`}
            >
              <AlertTriangle size={11} />{' '}
              {t('modal.staleness.regenBadge', { count: report?.regen_recommended_count ?? 0 })}
            </span>
            {(report?.reprocess_recommended_count ?? 0) > 0 && (
              <span className="badge badge-info">
                {t('modal.staleness.reprocessBadge', {
                  count: report?.reprocess_recommended_count ?? 0,
                })}
              </span>
            )}
            {(report?.acknowledged_count ?? 0) > 0 && (
              <span className="badge badge-muted">
                {t('modal.staleness.ackedBadge', { count: report?.acknowledged_count ?? 0 })}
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
              {t('modal.staleness.showAcknowledged')}
            </label>
            <button
              type="button"
              className="small"
              disabled={loading}
              onClick={() => void loadScan()}
            >
              <RefreshCw size={11} /> {t('modal.staleness.rescanBtn')}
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
            {t('modal.staleness.filterAll', { count: report?.stale_count ?? 0 })}
          </button>
          {Object.keys(STALENESS_FLAG_META).map((key) => {
            const meta = getStalenessFlagMeta(key, locale);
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
          {t('modal.staleness.hashNote')}
        </div>

        {loading ? (
          <div className="muted" style={{ padding: 24, textAlign: 'center' }}>
            {t('modal.staleness.scanning')}
          </div>
        ) : visibleItems.length === 0 ? (
          <div className="card-subtle muted" style={{ padding: 20, textAlign: 'center' }}>
            {t('modal.staleness.empty')}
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
                      aria-label={t('modal.staleness.selectAllVisibleAria')}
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
                  <th style={{ width: 130 }}>{t('modal.staleness.colDialogueChar')}</th>
                  <th style={{ width: 135 }}>{t('modal.staleness.colFlags')}</th>
                  <th>{t('modal.staleness.colDiff')}</th>
                  <th style={{ width: 85 }}>{t('modal.staleness.colStatus')}</th>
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
                            const meta = getStalenessFlagMeta(f, locale);
                            return (
                              <span
                                key={f}
                                className={`badge ${meta.badgeClass}`}
                                style={{ fontSize: 10.5 }}
                              >
                                {meta.shortLabel}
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
                            {t('modal.staleness.baselineTake', { num: it.baseline_take_number })}
                          </span>
                          {it.has_adopted && (
                            <span className="badge badge-adopted" style={{ fontSize: 10 }}>
                              {t('modal.staleness.hasAdopted')}
                            </span>
                          )}
                          {it.acknowledged && (
                            <span className="badge badge-muted" style={{ fontSize: 10 }}>
                              {t('modal.staleness.acknowledgedTag')}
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
