import { useEffect, type Dispatch, type SetStateAction } from 'react';
import { api } from '../api/client';
import { getRowPlayableRef, type FlatRow } from '../components/workspace/types';
import { useI18n } from '../i18n';
import type { AudioTake, AudioVariant, PlayableAudioRef } from '../types/api';
import { getReviewStatusMeta } from '../utils/format';
import type { NotifyFn } from './useToast';

interface UseWorkspaceShortcutsArgs {
  selectedProjectId: string | null;
  activeRow: FlatRow | null;
  playingAudio: PlayableAudioRef | null;
  isAudioPlaying: boolean;
  takes: AudioTake[];
  variants: AudioVariant[];
  setPlayingAudio: (ref: PlayableAudioRef | null) => void;
  setPlayCommand: (cmd: { audioType: 'take' | 'variant' | 'reuse'; audioId: string; seq: number } | null) => void;
  setToggleCommandSeq: Dispatch<SetStateAction<number>>;
  setShowCompareModal: (open: boolean) => void;
  setShowShortcutHelpModal: Dispatch<SetStateAction<boolean>>;
  stepRow: (delta: number, autoPlayIfReady?: boolean) => void;
  handleAdoptTake: (dcId: string, takeId: string, takeNum?: number) => Promise<void>;
  handleAdoptVariant: (dcId: string, variantId: string, postSpeed?: number | null) => Promise<void>;
  handleRetake: (dcId: string, seedMode: 'new' | 'same', baseTakeId?: string) => Promise<void>;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function useWorkspaceShortcuts({
  selectedProjectId,
  activeRow,
  playingAudio,
  isAudioPlaying,
  takes,
  variants,
  setPlayingAudio,
  setPlayCommand,
  setToggleCommandSeq,
  setShowCompareModal,
  setShowShortcutHelpModal,
  stepRow,
  handleAdoptTake,
  handleAdoptVariant,
  handleRetake,
  loadDialogues,
  loadInspector,
  onNotify,
}: UseWorkspaceShortcutsArgs) {
  const { locale, t } = useI18n();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (document.querySelector('dialog[open]')) return;
      const el = document.activeElement as HTMLElement | null;
      if (
        el &&
        (el.tagName === 'INPUT' ||
          el.tagName === 'TEXTAREA' ||
          el.tagName === 'SELECT' ||
          el.isContentEditable)
      ) {
        return;
      }

      if (e.code === 'Space') {
        if (!activeRow) return;
        const ref = playingAudio ?? getRowPlayableRef(activeRow.assignment);
        if (!ref) return;
        e.preventDefault();
        if (playingAudio?.audioType !== ref.audioType || playingAudio?.audioId !== ref.audioId) {
          setPlayingAudio(ref);
          setPlayCommand({ ...ref, seq: Date.now() });
        } else {
          setToggleCommandSeq((s) => s + 1);
        }
      } else if (e.key === 'ArrowDown' || e.key === 'j' || e.key === 'J') {
        e.preventDefault();
        stepRow(1, isAudioPlaying);
      } else if (e.key === 'ArrowUp' || e.key === 'k' || e.key === 'K') {
        e.preventDefault();
        stepRow(-1, isAudioPlaying);
      } else if (e.key === 'a' || e.key === 'A') {
        if (!activeRow) return;
        const ref = playingAudio ?? getRowPlayableRef(activeRow.assignment);
        if (!ref) return;
        const curType = activeRow.assignment.selected_audio_type ?? 'take';
        if (
          activeRow.assignment.selected_audio_id === ref.audioId &&
          curType === ref.audioType
        ) {
          return;
        }
        e.preventDefault();
        if (ref.audioType === 'variant') {
          const foundV = variants.find((x) => x.id === ref.audioId);
          void handleAdoptVariant(activeRow.assignment.id, ref.audioId, foundV?.post_speed);
        } else {
          const found = takes.find((x) => x.id === ref.audioId);
          void handleAdoptTake(activeRow.assignment.id, ref.audioId, found?.take_number);
        }
      } else if (e.key === 'r' || e.key === 'R') {
        if (!activeRow) return;
        e.preventDefault();
        void handleRetake(activeRow.assignment.id, 'new');
      } else if (e.key === 'c' || e.key === 'C') {
        if (!activeRow || takes.length === 0) return;
        e.preventDefault();
        setShowCompareModal(true);
      } else if (e.key === '[' || e.key === ']') {
        if (!activeRow || takes.length <= 1) return;
        e.preventDefault();
        const curIdx = takes.findIndex(
          (t) => playingAudio?.audioType === 'take' && playingAudio?.audioId === t.id,
        );
        const dir = e.key === ']' ? 1 : -1;
        const nextIdx = curIdx < 0 ? 0 : (curIdx + dir + takes.length) % takes.length;
        const nextTake = takes[nextIdx];
        if (nextTake) {
          const ref: PlayableAudioRef = { audioType: 'take', audioId: nextTake.id };
          setPlayingAudio(ref);
          setPlayCommand({ ...ref, seq: Date.now() });
        }
      } else if (e.key === '1' || e.key === '2' || e.key === '3' || e.key === '4') {
        if (!activeRow) return;
        const ref = playingAudio ?? getRowPlayableRef(activeRow.assignment);
        if (!ref || ref.audioType === 'reuse') return;
        e.preventDefault();
        const statusMap: Record<string, 'adopted' | 'hold' | 'needs_retake' | 'rejected'> = {
          '1': 'adopted',
          '2': 'hold',
          '3': 'needs_retake',
          '4': 'rejected',
        };
        const targetStatus = statusMap[e.key];
        if (targetStatus === 'adopted') {
          if (ref.audioType === 'variant') {
            const foundV = variants.find((x) => x.id === ref.audioId);
            void handleAdoptVariant(activeRow.assignment.id, ref.audioId, foundV?.post_speed);
          } else {
            const found = takes.find((x) => x.id === ref.audioId);
            void handleAdoptTake(activeRow.assignment.id, ref.audioId, found?.take_number);
          }
        } else if (ref.audioType === 'variant') {
          void api
            .updateVariantReview(ref.audioId, { review_status: targetStatus })
            .then(async () => {
              await loadDialogues(selectedProjectId);
              await loadInspector(activeRow.assignment.id);
              onNotify(
                t('workspace.shortcuts.variantReviewChangedToast', {
                  status: getReviewStatusMeta(targetStatus, locale).label,
                }),
              );
            })
            .catch((err) => onNotify(err instanceof Error ? err.message : String(err), true));
        } else {
          void api
            .updateTakeReview(ref.audioId, { review_status: targetStatus })
            .then(async () => {
              await loadDialogues(selectedProjectId);
              await loadInspector(activeRow.assignment.id);
              onNotify(
                t('workspace.shortcuts.takeReviewChangedToast', {
                  status: getReviewStatusMeta(targetStatus, locale).label,
                }),
              );
            })
            .catch((err) => onNotify(err instanceof Error ? err.message : String(err), true));
        }
      } else if (e.key === '?') {
        e.preventDefault();
        setShowShortcutHelpModal((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [
    selectedProjectId,
    activeRow,
    playingAudio,
    isAudioPlaying,
    takes,
    variants,
    setPlayingAudio,
    setPlayCommand,
    setToggleCommandSeq,
    setShowCompareModal,
    setShowShortcutHelpModal,
    stepRow,
    handleAdoptTake,
    handleAdoptVariant,
    handleRetake,
    loadDialogues,
    loadInspector,
    onNotify,
    locale,
    t,
  ]);
}
