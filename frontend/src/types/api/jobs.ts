export interface GenerationJob {
  id: string;
  batch_id: string | null;
  project_id: string | null;
  dialogue_character_id: string | null;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted' | 'cancelled';
  priority: number;
  num_candidates: number;
  snapshot: Record<string, unknown>;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface QueueSummary {
  paused: boolean;
  total: number;
  queued: number;
  running: number;
  completed: number;
  failed: number;
  interrupted: number;
  cancelled: number;
  current_job: GenerationJob | null;
  current_elapsed_sec: number;
  estimated_remaining_sec: number | null;
  engine: {
    adapter: string;
    is_mock: boolean;
    configured: boolean;
    worker_running: boolean;
    loaded_model: string | null;
    vram?: {
      cuda_available?: boolean;
      device_name?: string;
      allocated_mib?: number;
      free_mib?: number;
      total_mib?: number;
    };
  };
}
