import { useEffect, useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Pause, Play, RefreshCw, X } from 'lucide-react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import type { GenerationJob, QueueSummary } from '../types/api';
import {
  GENERATION_STATUS_META,
  getGenerationStatusMeta,
  loraFolderName,
} from '../utils/format';

interface QueueViewProps {
  summary: QueueSummary | null;
  queueRevision: number;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function QueueView({ summary, queueRevision, onNotify }: QueueViewProps) {
  const { locale, t, td } = useI18n();
  const [jobs, setJobs] = useState<GenerationJob[]>([]);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);

  const loadJobs = async () => {
    try {
      const res = await api.listJobs();
      setJobs(res.jobs);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  useEffect(() => {
    void loadJobs();
  }, [queueRevision]);

  const queuedJobs = useMemo(() => jobs.filter((j) => j.status === 'queued'), [jobs]);

  const handleMoveQueuedJob = async (jobId: string, direction: -1 | 1) => {
    const idx = queuedJobs.findIndex((j) => j.id === jobId);
    const targetIdx = idx + direction;
    if (idx < 0 || targetIdx < 0 || targetIdx >= queuedJobs.length) return;
    const nextOrder = queuedJobs.map((j) => j.id);
    const tmp = nextOrder[idx]!;
    nextOrder[idx] = nextOrder[targetIdx]!;
    nextOrder[targetIdx] = tmp;
    setBusyJobId(jobId);
    try {
      await api.reorderJobs(nextOrder);
      await loadJobs();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusyJobId(null);
    }
  };

  const handleChangePriority = async (jobId: string, priority: number) => {
    setBusyJobId(jobId);
    try {
      await api.updateJobPriority(jobId, priority);
      await loadJobs();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusyJobId(null);
    }
  };

  return (
    <div className="pane" style={{ flex: 1 }}>
      <div className="toolbar">
        <strong>{t('queue.title')}</strong>
        {summary?.paused && <span className="badge badge-warn">{t('queue.pausedBadge')}</span>}
        <div style={{ marginLeft: 'auto' }} className="row">
          {summary?.paused ? (
            <button
              type="button"
              className="primary small"
              onClick={async () => {
                await api.resumeQueue();
                onNotify(t('queue.toast.resumed'));
              }}
            >
              <Play size={12} /> {t('queue.action.resume')}
            </button>
          ) : (
            <button
              type="button"
              className="small"
              onClick={async () => {
                await api.pauseQueue();
                onNotify(t('queue.toast.pausing'));
              }}
            >
              <Pause size={12} /> {t('queue.action.pause')}
            </button>
          )}
          <button type="button" className="small" onClick={() => void loadJobs()}>
            <RefreshCw size={12} /> {t('common.refresh')}
          </button>
        </div>
      </div>

      <div className="scroll-area">
        {summary && (
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.queued')}</div>
              <div className="kpi-value" style={{ color: 'var(--info)' }}>
                {summary.queued}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.running')}</div>
              <div className="kpi-value" style={{ color: 'var(--running)' }}>
                {summary.running}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.completed')}</div>
              <div className="kpi-value" style={{ color: 'var(--ok)' }}>
                {summary.completed}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.failed')}</div>
              <div className="kpi-value" style={{ color: 'var(--danger)' }}>
                {summary.failed}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.interrupted')}</div>
              <div className="kpi-value" style={{ color: 'var(--warn)' }}>
                {summary.interrupted}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">{t('queue.kpi.estimatedRemaining')}</div>
              <div className="kpi-value">
                {summary.estimated_remaining_sec != null
                  ? `${summary.estimated_remaining_sec}s`
                  : '-'}
              </div>
            </div>
          </div>
        )}

        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 96 }}>{t('queue.table.status')}</th>
                <th style={{ width: 88 }}>{t('queue.table.priority')}</th>
                <th style={{ width: 64 }}>{t('queue.table.id')}</th>
                <th style={{ width: 110 }}>{t('queue.table.character')}</th>
                <th>{t('queue.table.ttsText')}</th>
                <th style={{ width: 210 }}>{t('queue.table.modelLoraOrder')}</th>
                <th style={{ width: 200 }}>{t('queue.table.errorNotes')}</th>
                <th style={{ width: 150 }}>{t('queue.table.actions')}</th>
              </tr>
            </thead>
            <tbody>
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="muted" style={{ padding: 28, textAlign: 'center' }}>
                    {t('queue.table.empty')}
                  </td>
                </tr>
              ) : (
                jobs.map((j) => {
                  const statusKey = j.status in GENERATION_STATUS_META ? j.status : 'queued';
                  const meta = getGenerationStatusMeta(statusKey, locale);
                  const qIdx = j.status === 'queued' ? queuedJobs.findIndex((q) => q.id === j.id) : -1;
                  const loraPath =
                    typeof j.snapshot?.lora_adapter === 'string' ? j.snapshot.lora_adapter : null;
                  const strategy =
                    typeof j.snapshot?.order_strategy === 'string'
                      ? td(`queue.strategy.${j.snapshot.order_strategy}`, j.snapshot.order_strategy)
                      : null;
                  return (
                    <tr key={j.id}>
                      <td>
                        <span className={`badge ${meta.badgeClass}`}>
                          <span aria-hidden="true">{meta.symbol}</span> {meta.label}
                        </span>
                      </td>
                      <td>
                        {j.status === 'queued' ? (
                          <select
                            aria-label={t('queue.priority.aria')}
                            disabled={busyJobId === j.id}
                            value={j.priority <= 30 ? '10' : j.priority >= 150 ? '200' : '100'}
                            onChange={(e) => void handleChangePriority(j.id, Number(e.target.value))}
                            style={{ fontSize: 11 }}
                          >
                            <option value="10">{t('queue.priority.high')}</option>
                            <option value="100">{t('queue.priority.normal')}</option>
                            <option value="200">{t('queue.priority.low')}</option>
                          </select>
                        ) : (
                          <span className="mono muted" style={{ fontSize: 11 }}>
                            {j.priority}
                          </span>
                        )}
                      </td>
                      <td className="mono">{String(j.snapshot?.external_id ?? '-')}</td>
                      <td>{String(j.snapshot?.character_name ?? '-')}</td>
                      <td>
                        <div>{String(j.snapshot?.resolved_tts_text ?? '-')}</div>
                        {j.num_candidates > 1 && (
                          <span className="badge badge-info" style={{ marginTop: 2 }}>
                            {t('queue.candidatesBadge', { count: j.num_candidates })}
                          </span>
                        )}
                      </td>
                      <td className="mono muted" style={{ fontSize: 11 }}>
                        <div>{String(j.snapshot?.base_model ?? '-').split('/').pop()}</div>
                        {loraPath && (
                          <div style={{ fontSize: 10.5 }}>LoRA: {loraFolderName(loraPath)}</div>
                        )}
                        {strategy && (
                          <span className="badge badge-muted" style={{ fontSize: 10, marginTop: 2 }}>
                            {strategy}
                          </span>
                        )}
                      </td>
                      <td className="muted" style={{ fontSize: 11.5 }}>
                        <div>{j.error_message || '-'}</div>
                        {(j.error_code === 'LORA_MODEL_MISMATCH' ||
                          j.error_code === 'SI_MODEL_MISMATCH') && (
                          <div style={{ color: 'var(--warn)', marginTop: 3, fontSize: 11 }}>
                            {t('queue.mismatchRetryNote')}
                          </div>
                        )}
                      </td>
                      <td>
                        <div className="row" style={{ gap: 4 }}>
                          {j.status === 'queued' && (
                            <>
                              <button
                                type="button"
                                className="small icon-btn"
                                title={t('queue.action.moveUpTitle')}
                                aria-label={t('queue.action.moveUpAria')}
                                disabled={qIdx <= 0 || busyJobId === j.id}
                                onClick={() => void handleMoveQueuedJob(j.id, -1)}
                              >
                                <ArrowUp size={11} />
                              </button>
                              <button
                                type="button"
                                className="small icon-btn"
                                title={t('queue.action.moveDownTitle')}
                                aria-label={t('queue.action.moveDownAria')}
                                disabled={qIdx < 0 || qIdx >= queuedJobs.length - 1 || busyJobId === j.id}
                                onClick={() => void handleMoveQueuedJob(j.id, 1)}
                              >
                                <ArrowDown size={11} />
                              </button>
                              <button
                                type="button"
                                className="small danger"
                                disabled={busyJobId === j.id}
                                onClick={async () => {
                                  await api.cancelJob(j.id);
                                  await loadJobs();
                                }}
                              >
                                <X size={11} /> {t('queue.action.cancel')}
                              </button>
                            </>
                          )}
                          {(j.status === 'failed' ||
                            j.status === 'interrupted' ||
                            j.status === 'cancelled') && (
                            <button
                              type="button"
                              className="small primary"
                              onClick={async () => {
                                await api.retryJob(j.id);
                                await loadJobs();
                              }}
                            >
                              <RefreshCw size={11} /> {t('common.retry')}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
