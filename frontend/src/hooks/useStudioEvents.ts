import { useEffect, useRef, useState } from 'react';
import type { QueueSummary } from '../types/api';

export function useStudioEvents() {
  const [queueSummary, setQueueSummary] = useState<QueueSummary | null>(null);
  const [queueRevision, setQueueRevision] = useState(0);
  const queueSessionBaseRef = useRef<number | null>(null);

  useEffect(() => {
    const es = new EventSource('/api/v1/events');
    const handleSummary = (ev: MessageEvent) => {
      try {
        const data = JSON.parse(ev.data);
        const summary = data.summary ?? data;
        if (summary && typeof summary.queued === 'number') {
          setQueueSummary(summary as QueueSummary);
          setQueueRevision((r) => r + 1);
        }
      } catch {
        // ignore parse errors
      }
    };
    es.addEventListener('queue_state', handleSummary);
    es.addEventListener('queue_updated', handleSummary);
    es.addEventListener('job_started', handleSummary);
    es.addEventListener('job_completed', handleSummary);
    es.addEventListener('job_failed', handleSummary);
    return () => es.close();
  }, []);

  const activeJobs = (queueSummary?.queued ?? 0) + (queueSummary?.running ?? 0);
  const finishedJobs =
    (queueSummary?.completed ?? 0) +
    (queueSummary?.failed ?? 0) +
    (queueSummary?.cancelled ?? 0);

  if (activeJobs === 0) {
    queueSessionBaseRef.current = null;
  } else if (queueSessionBaseRef.current === null) {
    queueSessionBaseRef.current = finishedJobs;
  }
  const sessionDone =
    queueSessionBaseRef.current !== null ? Math.max(0, finishedJobs - queueSessionBaseRef.current) : 0;
  const sessionTotal = sessionDone + activeJobs;
  const sessionCurrent =
    activeJobs > 0
      ? Math.min(sessionTotal, sessionDone + ((queueSummary?.running ?? 0) > 0 ? 1 : 0))
      : 0;

  return {
    queueSummary,
    queueRevision,
    activeJobs,
    sessionTotal,
    sessionCurrent,
  };
}
