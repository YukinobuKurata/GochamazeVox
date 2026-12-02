import { Pause, Play } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { QueueSummary } from '../../types/api';

interface SelectionSummaryData {
  total: number;
  hiddenCount: number;
  perCharacter: Array<{ characterId: string; name: string; count: number }>;
}

interface WorkspaceStatusStripsProps {
  selectionSummary: SelectionSummaryData;
  onUncheckCharacter: (characterId: string) => void;
  onClearSelection: () => void;
  queueSummary: QueueSummary | null;
}

export function WorkspaceStatusStrips({
  selectionSummary,
  onUncheckCharacter,
  onClearSelection,
  queueSummary,
}: WorkspaceStatusStripsProps) {
  const { t } = useI18n();
  const activeQueueCount = (queueSummary?.queued ?? 0) + (queueSummary?.running ?? 0);
  const batchTotal = Math.max(
    1,
    activeQueueCount + (queueSummary?.completed ?? 0) + (queueSummary?.failed ?? 0),
  );
  const progressPct = Math.min(
    100,
    Math.round((((queueSummary?.completed ?? 0) + (queueSummary?.failed ?? 0)) / batchTotal) * 100),
  );

  return (
    <>
      {selectionSummary.total > 0 && (
        <div className="selection-summary-strip" role="status" aria-live="polite">
          <span className="badge badge-info">
            {t('workspace.statusStrip.selectedTotal', { count: selectionSummary.total })}
          </span>
          {selectionSummary.hiddenCount > 0 && (
            <span
              className="badge badge-warn"
              title={t('workspace.statusStrip.hiddenTooltip')}
            >
              {t('workspace.statusStrip.hiddenCount', { count: selectionSummary.hiddenCount })}
            </span>
          )}
          <div className="row-wrap" style={{ gap: 4, flex: 1 }}>
            {selectionSummary.perCharacter.map((item) => (
              <span key={item.characterId} className="char-count-chip">
                <span>{item.name}</span>
                <strong className="mono">
                  {t('workspace.countItemsCompact', { count: item.count })}
                </strong>
                <button
                  type="button"
                  className="char-count-chip-clear"
                  title={t('workspace.statusStrip.uncheckCharacter', { character: item.name })}
                  aria-label={t('workspace.statusStrip.uncheckCharacter', { character: item.name })}
                  onClick={() => onUncheckCharacter(item.characterId)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <button type="button" className="small ghost" onClick={onClearSelection}>
            {t('common.deselectAll')}
          </button>
        </div>
      )}

      {activeQueueCount > 0 && queueSummary && (
        <div className="progress-strip" role="status" aria-live="polite">
          <span className="badge badge-running">
            {t('workspace.statusStrip.queueRunning', {
              running: queueSummary.running,
              queued: queueSummary.queued,
            })}
          </span>
          <div className="progress-track" aria-hidden="true">
            <div className="progress-fill" style={{ width: `${Math.max(8, progressPct)}%` }} />
          </div>
          <span
            style={{
              flex: 1,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {queueSummary.current_job
              ? `${String(queueSummary.current_job.snapshot?.character_name ?? '')}: ${String(
                  queueSummary.current_job.snapshot?.resolved_tts_text ?? '',
                )}`
              : t('workspace.statusStrip.queueProcessing')}
          </span>
          {queueSummary.estimated_remaining_sec != null && (
            <span className="mono muted">
              {t('workspace.statusStrip.etaSeconds', {
                seconds: queueSummary.estimated_remaining_sec,
              })}
            </span>
          )}
          <button
            type="button"
            className="small"
            onClick={async () => {
              if (queueSummary.paused) await api.resumeQueue();
              else await api.pauseQueue();
            }}
          >
            {queueSummary.paused ? (
              <>
                <Play size={11} /> {t('workspace.statusStrip.resume')}
              </>
            ) : (
              <>
                <Pause size={11} /> {t('audio.pause')}
              </>
            )}
          </button>
        </div>
      )}
    </>
  );
}
