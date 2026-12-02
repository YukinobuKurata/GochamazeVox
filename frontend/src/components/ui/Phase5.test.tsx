import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../api/client';
import { BackupRestoreCard } from './BackupRestoreCard';
import { MaintenanceCard } from './MaintenanceCard';

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => {
    root.unmount();
  });
  container.remove();
  vi.restoreAllMocks();
});

async function flushPromises(): Promise<void> {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

describe('Phase 5A/5B UI: BackupRestoreCard & MaintenanceCard', () => {
  it('renders BackupRestoreCard and triggers full backup creation', async () => {
    vi.spyOn(api, 'listBackups').mockResolvedValue({
      backups_dir: 'C:/GochamazeVox/user-data/backups',
      auto_backup_enabled: true,
      auto_backup_retention: 10,
      estimate: {
        db_bytes: 2_500_000,
        takes_bytes: 40_000_000,
        takes_files: 100,
        variants_bytes: 5_000_000,
        variants_files: 10,
        assets_bytes: 0,
        assets_files: 0,
        db_only_estimate_bytes: 2_504_096,
        with_audio_estimate_bytes: 47_508_192,
        excluded_notice: 'OAuth excluded',
      },
      backups: [
        {
          filename: 'irodori_backup_db_only_261201_120000.zip',
          path: 'C:/GochamazeVox/user-data/backups/irodori_backup_db_only_261201_120000.zip',
          format: 'zip',
          file_size: 1_200_000,
          modified_at: '2026-12-01T12:00:00+09:00',
          backup_type: 'full',
          backup_kind: 'manual_full',
          include_audio: false,
          counts: { projects: 2 },
          note: 'テストメモ',
        },
      ],
    });
    const createSpy = vi.spyOn(api, 'createFullBackup').mockResolvedValue({
      filename: 'irodori_backup_db_only_261201_120500.zip',
      path: 'C:/GochamazeVox/user-data/backups/irodori_backup_db_only_261201_120500.zip',
      file_size: 1_250_000,
      include_audio: false,
      audio_file_count: 0,
      counts: { projects: 2 },
    });
    const onNotify = vi.fn();

    await act(async () => {
      root.render(<BackupRestoreCard onNotify={onNotify} />);
    });
    await flushPromises();

    expect(container.textContent).toContain('irodori_backup_db_only_261201_120000.zip');

    const btn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('全体バックアップ作成'),
    );
    expect(btn).toBeTruthy();
    await act(async () => {
      btn!.click();
    });
    await flushPromises();

    expect(createSpy).toHaveBeenCalledWith({ include_audio: false, note: '' });
    expect(onNotify).toHaveBeenCalled();
  });

  it('renders MaintenanceCard integrity status and runs cache cleanup', async () => {
    vi.spyOn(api, 'getSystemIntegrity').mockResolvedValue({
      db_ok: true,
      db_messages: ['ok'],
      foreign_key_ok: true,
      foreign_key_violations: 0,
      disk: {
        total_bytes: 1_000_000_000_000,
        used_bytes: 200_000_000_000,
        free_bytes: 800_000_000_000,
        min_free_bytes: 500_000_000,
        low_space_warning: false,
      },
      storage: {
        database: { files: 1, bytes: 2_500_000 },
        cache_previews: { files: 3, bytes: 500_000 },
        cache_waveforms: { files: 5, bytes: 20_000 },
      },
      audio_check: {
        total_takes: 10,
        missing_takes: 0,
        incomplete_takes: 0,
        total_variants: 2,
        missing_variants: 0,
        incomplete_variants: 0,
        issues: [],
      },
      orphan_tmp_files: { count: 1, bytes: 1024 },
    });
    const cleanSpy = vi.spyOn(api, 'cleanupCache').mockResolvedValue({
      deleted_files: 9,
      freed_bytes: 521_024,
      details: { previews: 3, waveforms: 5, orphan_tmp: 1 },
    });
    const onNotify = vi.fn();

    await act(async () => {
      root.render(<MaintenanceCard onNotify={onNotify} />);
    });
    await flushPromises();

    expect(container.textContent).toContain('✓ SQLite DB 正常');

    const btn = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('キャッシュ整理'),
    );
    expect(btn).toBeTruthy();
    await act(async () => {
      btn!.click();
    });
    await flushPromises();

    expect(cleanSpy).toHaveBeenCalledWith({ previews: true, waveforms: true, orphan_tmp: true });
    expect(onNotify).toHaveBeenCalled();
  });
});
