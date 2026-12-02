import { useCallback, useRef, useState } from 'react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import type { AudioTake, Character, OrderStrategy } from '../types/api';
import type { NotifyFn } from './useToast';

interface UseWorkspaceGenerationArgs {
  selectedProjectId: string | null;
  characters: Character[];
  checkedIds: Set<string>;
  ungeneratedIds: string[];
  retakeCandidates: number;
  skipLoraOnce: boolean;
  flushPendingSave: () => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onRefreshCharacters: () => Promise<void>;
  onNotify: NotifyFn;
}

export function useWorkspaceGeneration({
  selectedProjectId,
  characters,
  checkedIds,
  ungeneratedIds,
  retakeCandidates,
  skipLoraOnce,
  flushPendingSave,
  loadDialogues,
  loadInspector,
  onRefreshCharacters,
  onNotify,
}: UseWorkspaceGenerationArgs) {
  const { t } = useI18n();
  const [batchCandidates, setBatchCandidates] = useState(1);
  const [orderStrategy, setOrderStrategy] = useState<OrderStrategy>('script_order');
  const enqueueBurstRef = useRef<{ count: number; lastAt: number }>({ count: 0, lastAt: 0 });

  const handleEnqueueSelected = async (
    ids?: string[],
    opts?: { useLora?: boolean; numCandidates?: number },
  ) => {
    flushPendingSave();
    const targets = ids ?? (checkedIds.size > 0 ? Array.from(checkedIds) : ungeneratedIds);
    if (targets.length === 0) {
      onNotify(t('workspace.gen.noTargetsError'), true);
      return;
    }
    const effectiveUseLora =
      opts?.useLora !== undefined ? opts.useLora : skipLoraOnce ? false : undefined;
    const numCandidates = opts?.numCandidates ?? (ids && ids.length === 1 ? 1 : batchCandidates);
    try {
      const res = await api.enqueueJobs(
        targets,
        numCandidates,
        false,
        effectiveUseLora,
        targets.length > 1 ? orderStrategy : 'script_order',
      );
      const now = Date.now();
      const added = res.enqueued.length;
      if (now - enqueueBurstRef.current.lastAt < 4800) {
        enqueueBurstRef.current = {
          count: enqueueBurstRef.current.count + added,
          lastAt: now,
        };
      } else {
        enqueueBurstRef.current = { count: added, lastAt: now };
      }
      const displayCount = enqueueBurstRef.current.count;
      onNotify(
        effectiveUseLora === false
          ? t('workspace.gen.enqueuedNoLoraToast', { count: displayCount })
          : t('workspace.gen.enqueuedToast', { count: displayCount }),
      );
      await loadDialogues(selectedProjectId);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleRetake = useCallback(
    async (dcId: string, seedMode: 'new' | 'same', baseTakeId?: string) => {
      flushPendingSave();
      try {
        await api.retake(dcId, {
          base_take_id: baseTakeId ?? null,
          seed_mode: seedMode,
          use_latest_preset: true,
          num_candidates: retakeCandidates,
          ...(skipLoraOnce ? { use_lora: false } : {}),
        });
        const detailParts = [
          seedMode === 'same' ? t('workspace.gen.seedSame') : t('workspace.gen.seedNew'),
          retakeCandidates === 1
            ? t('workspace.candidateSingle')
            : t('workspace.candidatePlural', { count: retakeCandidates }),
          ...(skipLoraOnce ? [t('workspace.gen.noLoraTag')] : []),
        ];
        onNotify(t('workspace.gen.retakeToast', { details: detailParts.join(' / ') }));
        await loadDialogues(selectedProjectId);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [
      flushPendingSave,
      loadDialogues,
      onNotify,
      retakeCandidates,
      selectedProjectId,
      skipLoraOnce,
      t,
    ],
  );

  const handleAdoptTake = useCallback(
    async (dcId: string, takeId: string, takeNum?: number) => {
      try {
        await api.adoptTake(dcId, takeId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify(
          takeNum
            ? t('workspace.gen.adoptedTakeToast', { take: takeNum })
            : t('workspace.gen.adoptedToast'),
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId, t],
  );

  const handleAdoptVariant = useCallback(
    async (dcId: string, variantId: string, postSpeed?: number | null) => {
      try {
        await api.adoptVariant(dcId, variantId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify(
          postSpeed
            ? t('workspace.gen.adoptedVariantSpeedToast', { speed: postSpeed.toFixed(2) })
            : t('workspace.gen.adoptedVariantToast'),
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId, t],
  );

  const handleClearReuse = useCallback(
    async (dcId: string) => {
      try {
        await api.clearAudioReuse(dcId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify(t('workspace.gen.clearedReuseToast'));
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId, t],
  );

  const handlePromoteTakeToRef = useCallback(
    async (take: AudioTake, characterId: string, presetId: string | null) => {
      const charObj = characters.find((c) => c.id === characterId);
      const targetPreset =
        (presetId ? charObj?.presets.find((p) => p.id === presetId) : null) ??
        charObj?.presets.find((p) => p.is_default) ??
        charObj?.presets[0] ??
        null;
      const attach = targetPreset
        ? window.confirm(
            t('workspace.gen.promoteTakeConfirm', {
              take: String(take.take_number).padStart(3, '0'),
              character: charObj?.name ?? '',
              preset: targetPreset.name,
            }),
          )
        : false;
      try {
        const res = await api.promoteToReferenceAsset({
          source_type: 'take',
          source_id: take.id,
          storage_mode: 'managed',
          apply_to_preset_id: attach && targetPreset ? targetPreset.id : null,
        });
        if (res.updated_preset) {
          await onRefreshCharacters();
        }
        onNotify(
          res.updated_preset
            ? t('workspace.gen.promotedAndAttachedToast', { preset: res.updated_preset.name })
            : t('workspace.gen.promotedAssetToast', { filename: res.asset.filename }),
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [characters, onNotify, onRefreshCharacters, t],
  );

  return {
    batchCandidates,
    setBatchCandidates,
    orderStrategy,
    setOrderStrategy,
    handleEnqueueSelected,
    handleRetake,
    handleAdoptTake,
    handleAdoptVariant,
    handleClearReuse,
    handlePromoteTakeToRef,
  };
}
