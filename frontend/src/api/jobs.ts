import type { GenerationJob, OrderStrategy, QueueSummary } from '../types/api';
import { requestJson } from './http';

export const jobsApi = {
  listJobs: () => requestJson<{ summary: QueueSummary; jobs: GenerationJob[] }>('/api/v1/jobs'),
  enqueueJobs: (
    dialogue_character_ids: string[],
    num_candidates = 1,
    skip_invalid = false,
    use_lora?: boolean,
    order_strategy: OrderStrategy = 'script_order',
  ) =>
    requestJson<{
      batch_id: string;
      order_strategy?: OrderStrategy;
      enqueued: GenerationJob[];
      skipped: unknown[];
    }>('/api/v1/jobs/enqueue', {
      method: 'POST',
      body: JSON.stringify({
        dialogue_character_ids,
        num_candidates,
        skip_invalid,
        order_strategy,
        ...(use_lora === false ? { use_lora: false } : {}),
      }),
    }),
  retake: (dcId: string, body: Record<string, unknown>) =>
    requestJson<{ batch_id: string; enqueued: GenerationJob[] }>(
      `/api/v1/dialogue-characters/${dcId}/retake`,
      { method: 'POST', body: JSON.stringify(body) },
    ),
  pauseQueue: () => requestJson<QueueSummary>('/api/v1/jobs/pause', { method: 'POST' }),
  resumeQueue: () => requestJson<QueueSummary>('/api/v1/jobs/resume', { method: 'POST' }),
  cancelJob: (jobId: string) =>
    requestJson<GenerationJob>(`/api/v1/jobs/${jobId}/cancel`, { method: 'POST' }),
  retryJob: (jobId: string) =>
    requestJson<GenerationJob>(`/api/v1/jobs/${jobId}/retry`, { method: 'POST' }),
  updateJobPriority: (jobId: string, priority: number) =>
    requestJson<GenerationJob>(`/api/v1/jobs/${jobId}`, {
      method: 'PATCH',
      body: JSON.stringify({ priority }),
    }),
  reorderJobs: (job_ids: string[]) =>
    requestJson<{ queued_count: number; jobs: GenerationJob[] }>('/api/v1/jobs/reorder', {
      method: 'POST',
      body: JSON.stringify({ job_ids }),
    }),
};
