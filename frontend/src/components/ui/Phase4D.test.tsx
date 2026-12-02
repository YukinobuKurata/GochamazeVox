import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { computeVirtualWindow } from '../../hooks/useVirtualRows';
import { BulkEditModal } from './BulkEditModal';
import { QueueView } from '../QueueView';

const mockBulkEditProject = vi.fn().mockResolvedValue({
  project_id: 'p-1',
  updated_assignment_count: 2,
  updated_dialogue_count: 2,
  updated_dialogue_character_ids: ['dc-1', 'dc-2'],
  staleness_summary: { stale_count: 0, regen_recommended_count: 0 },
});
const mockReorderJobs = vi.fn().mockResolvedValue({ queued_count: 2, jobs: [] });
const mockUpdateJobPriority = vi.fn().mockResolvedValue({});

vi.mock('../../api/client', () => ({
  api: {
    bulkEditProject: (...args: unknown[]) => mockBulkEditProject(...args),
    listJobs: vi.fn().mockResolvedValue({
      summary: {
        paused: false,
        total: 2,
        queued: 2,
        running: 0,
        completed: 0,
        failed: 0,
        interrupted: 0,
        cancelled: 0,
        current_job: null,
        current_elapsed_sec: 0,
        estimated_remaining_sec: null,
        engine: {
          adapter: 'mock',
          is_mock: true,
          configured: true,
          worker_running: true,
          loaded_model: null,
        },
      },
      jobs: [
        {
          id: 'j-1',
          batch_id: 'b-1',
          project_id: 'p-1',
          dialogue_character_id: 'dc-1',
          status: 'queued',
          priority: 100,
          num_candidates: 2,
          snapshot: {
            external_id: '0001',
            character_name: 'キャラクターA',
            resolved_tts_text: 'テスト1',
            base_model: 'Aratako/Irodori-TTS-v4.1-Small',
            order_strategy: 'optimize_model_lora',
          },
          error_code: null,
          error_message: null,
          started_at: null,
          finished_at: null,
          created_at: '2026-12-01T00:00:00Z',
        },
        {
          id: 'j-2',
          batch_id: 'b-1',
          project_id: 'p-1',
          dialogue_character_id: 'dc-2',
          status: 'queued',
          priority: 100,
          num_candidates: 1,
          snapshot: {
            external_id: '0002',
            character_name: 'ナレーター',
            resolved_tts_text: 'テスト2',
            base_model: 'Aratako/Irodori-TTS-v4-Large',
            order_strategy: 'optimize_model_lora',
          },
          error_code: null,
          error_message: null,
          started_at: null,
          finished_at: null,
          created_at: '2026-12-01T00:00:01Z',
        },
      ],
    }),
    reorderJobs: (...args: unknown[]) => mockReorderJobs(...args),
    updateJobPriority: (...args: unknown[]) => mockUpdateJobPriority(...args),
    pauseQueue: vi.fn(),
    resumeQueue: vi.fn(),
    cancelJob: vi.fn(),
    retryJob: vi.fn(),
  },
}));

describe('Phase 4D: Virtual Scroll, BulkEditModal & QueueView', () => {
  let container: HTMLDivElement;

  beforeEach(() => {
    (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    if (typeof HTMLDialogElement !== 'undefined') {
      HTMLDialogElement.prototype.showModal = function showModal() {
        this.setAttribute('open', '');
      };
      HTMLDialogElement.prototype.close = function close() {
        this.removeAttribute('open');
      };
    }
    container = document.createElement('div');
    document.body.appendChild(container);
    mockBulkEditProject.mockClear();
    mockReorderJobs.mockClear();
    mockUpdateJobPriority.mockClear();
  });

  afterEach(() => {
    container.remove();
  });

  it('computeVirtualWindow disables virtualization below threshold and windows 500 rows cleanly', () => {
    const small = computeVirtualWindow({
      totalCount: 50,
      scrollTop: 0,
      viewportHeight: 600,
      rowHeight: 46,
      overscan: 10,
      threshold: 80,
    });
    expect(small.virtualized).toBe(false);
    expect(small.startIndex).toBe(0);
    expect(small.endIndex).toBe(50);
    expect(small.topSpacerHeight).toBe(0);
    expect(small.bottomSpacerHeight).toBe(0);

    const large = computeVirtualWindow({
      totalCount: 500,
      scrollTop: 4600,
      viewportHeight: 460,
      rowHeight: 46,
      overscan: 10,
      threshold: 80,
    });
    expect(large.virtualized).toBe(true);
    expect(large.startIndex).toBe(90);
    expect(large.endIndex).toBe(120);
    expect(large.topSpacerHeight).toBe(90 * 46);
    expect(large.bottomSpacerHeight).toBe((500 - 120) * 46);
  });

  it('BulkEditModal sends only checked fields to bulkEditProject', async () => {
    const root = createRoot(container);
    await act(async () => {
      root.render(
        <BulkEditModal
          open
          projectId="p-1"
          selectedDcIds={['dc-1', 'dc-2']}
          characters={[]}
          availableCategories={['解説']}
          onClose={vi.fn()}
          onApplied={vi.fn().mockResolvedValue(undefined)}
          onNotify={vi.fn()}
        />,
      );
    });

    // Enable Caption append via select
    const capSelect = container.querySelector('select[aria-label="Caption編集方法"]') as HTMLSelectElement;
    expect(capSelect).toBeTruthy();
    await act(async () => {
      capSelect.value = 'append';
      capSelect.dispatchEvent(new Event('change', { bubbles: true }));
    });

    const submitBtn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('2件へ一括適用'),
    );
    expect(submitBtn).toBeTruthy();
    await act(async () => {
      submitBtn!.click();
    });

    expect(mockBulkEditProject).toHaveBeenCalledTimes(1);
    expect(mockBulkEditProject.mock.calls[0]?.[1]).toMatchObject({
      dialogue_character_ids: ['dc-1', 'dc-2'],
      caption_action: 'append',
    });

    await act(async () => {
      root.unmount();
    });
  });

  it('QueueView shows grouping badge and allows moving queued jobs down', async () => {
    const root = createRoot(container);
    await act(async () => {
      root.render(<QueueView summary={null} queueRevision={1} onNotify={vi.fn()} />);
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(container.textContent).toContain('モデル/LoRA最適化');
    expect(container.textContent).toContain('2候補');

    const downBtns = container.querySelectorAll('button[aria-label="1つ下へ移動"]');
    expect(downBtns.length).toBe(2);
    await act(async () => {
      (downBtns[0] as HTMLButtonElement).click();
    });
    expect(mockReorderJobs).toHaveBeenCalledWith(['j-2', 'j-1']);

    await act(async () => {
      root.unmount();
    });
  });
});
