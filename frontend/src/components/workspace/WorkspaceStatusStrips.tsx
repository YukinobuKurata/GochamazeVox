import { Pause, Play } from 'lucide-react';
import { api } from '../../api/client';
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
            生成対象: 合計 {selectionSummary.total} 件
          </span>
          {selectionSummary.hiddenCount > 0 && (
            <span
              className="badge badge-warn"
              title="現在の絞り込み条件で非表示になっている選択項目が含まれます"
            >
              うち表示外 {selectionSummary.hiddenCount} 件
            </span>
          )}
          <div className="row-wrap" style={{ gap: 4, flex: 1 }}>
            {selectionSummary.perCharacter.map((item) => (
              <span key={item.characterId} className="char-count-chip">
                <span>{item.name}</span>
                <strong className="mono">{item.count}件</strong>
                <button
                  type="button"
                  className="char-count-chip-clear"
                  title={`${item.name} の選択を解除`}
                  aria-label={`${item.name} の選択を解除`}
                  onClick={() => onUncheckCharacter(item.characterId)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <button type="button" className="small ghost" onClick={onClearSelection}>
            選択解除
          </button>
        </div>
      )}

      {activeQueueCount > 0 && queueSummary && (
        <div className="progress-strip" role="status" aria-live="polite">
          <span className="badge badge-running">
            ▶ 生成中 {queueSummary.running} / 待機 {queueSummary.queued}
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
              : 'キュー処理中...'}
          </span>
          {queueSummary.estimated_remaining_sec != null && (
            <span className="mono muted">残り約 {queueSummary.estimated_remaining_sec}s</span>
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
                <Play size={11} /> 再開
              </>
            ) : (
              <>
                <Pause size={11} /> 一時停止
              </>
            )}
          </button>
        </div>
      )}
    </>
  );
}
