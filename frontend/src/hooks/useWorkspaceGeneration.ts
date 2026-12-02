import { useCallback, useRef, useState } from 'react';
import { api } from '../api/client';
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
      onNotify('生成対象のセリフがありません。', true);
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
        `${displayCount} 件の音声生成ジョブをキューへ登録しました${effectiveUseLora === false ? '（今回のみ LoRA なし）' : ''}。`,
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
        onNotify(
          `リテイクをキューへ登録しました（${seedMode === 'same' ? '同一Seed' : '新しいSeed'} / ${retakeCandidates}候補${skipLoraOnce ? ' / LoRAなし' : ''}）。`,
        );
        await loadDialogues(selectedProjectId);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [flushPendingSave, loadDialogues, onNotify, retakeCandidates, selectedProjectId, skipLoraOnce],
  );

  const handleAdoptTake = useCallback(
    async (dcId: string, takeId: string, takeNum?: number) => {
      try {
        await api.adoptTake(dcId, takeId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify(
          takeNum ? `Take ${takeNum} を採用音声に確定しました。` : '採用音声を確定しました。',
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId],
  );

  const handleAdoptVariant = useCallback(
    async (dcId: string, variantId: string, postSpeed?: number | null) => {
      try {
        await api.adoptVariant(dcId, variantId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify(
          postSpeed
            ? `話速加工音声（${postSpeed.toFixed(2)}x）を採用音声に確定しました。`
            : '派生音声を採用音声に確定しました。',
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId],
  );

  const handleClearReuse = useCallback(
    async (dcId: string) => {
      try {
        await api.clearAudioReuse(dcId);
        await loadDialogues(selectedProjectId);
        await loadInspector(dcId);
        onNotify('再利用音声の採用リンクを解除しました。');
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId],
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
            `Take ${String(take.take_number).padStart(3, '0')} を参照音声アセットとして登録します。\n\nOK: 「${charObj?.name ?? ''} / ${targetPreset.name}」の参照音声にも追加する\nキャンセル: 台帳へ登録のみ行う`,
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
            ? `参照音声として登録し、プリセット「${res.updated_preset.name}」へ追加しました。`
            : `参照音声アセット「${res.asset.filename}」として台帳へ登録しました。`,
        );
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [characters, onNotify, onRefreshCharacters],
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
