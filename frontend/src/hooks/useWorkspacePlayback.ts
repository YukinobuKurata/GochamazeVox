import { useCallback, useEffect, useState } from 'react';
import { getRowPlayableRef, type FlatRow } from '../components/workspace/types';
import type { AudioTake, AudioVariant, PlayableAudioRef } from '../types/api';

interface UseWorkspacePlaybackArgs {
  activeDcId: string | null;
  setActiveDcId: (id: string | null) => void;
  setInspectorTab: (tab: 'takes' | 'settings') => void;
  flatRows: FlatRow[];
  filteredRows: FlatRow[];
  activeRow: FlatRow | null;
  activeFilteredIdx: number;
  takes: AudioTake[];
  variants: AudioVariant[];
  flushPendingSave: () => void;
}

export function useWorkspacePlayback({
  activeDcId,
  setActiveDcId,
  setInspectorTab,
  flatRows,
  filteredRows,
  activeRow,
  activeFilteredIdx,
  takes,
  variants,
  flushPendingSave,
}: UseWorkspacePlaybackArgs) {
  const [playingAudio, setPlayingAudio] = useState<PlayableAudioRef | null>(null);
  const [isAudioPlaying, setIsAudioPlaying] = useState(false);
  const [playCommand, setPlayCommand] = useState<{
    audioType: 'take' | 'variant' | 'reuse';
    audioId: string;
    seq: number;
  } | null>(null);
  const [toggleCommandSeq, setToggleCommandSeq] = useState(0);
  const [continuousPlay, setContinuousPlay] = useState(false);
  const [playbackRate, setPlaybackRate] = useState<number>(1.0);

  const selectRow = useCallback(
    (dcId: string, opts?: { autoPlayRef?: PlayableAudioRef | null }) => {
      if (dcId !== activeDcId) {
        flushPendingSave();
      }
      setActiveDcId(dcId);
      const target = flatRows.find((r) => r.assignment.id === dcId);
      if (target) {
        setInspectorTab(
          target.assignment.take_count > 0 || target.assignment.selected_audio_type === 'reuse'
            ? 'takes'
            : 'settings',
        );
        const nextRef = opts?.autoPlayRef ?? getRowPlayableRef(target.assignment);
        setPlayingAudio(nextRef);
        if (opts?.autoPlayRef) {
          setPlayCommand({ ...opts.autoPlayRef, seq: Date.now() });
        }
      }
    },
    [activeDcId, flatRows, flushPendingSave, setActiveDcId, setInspectorTab],
  );

  // Keep playingAudio synced when newly generated takes arrive for active row
  useEffect(() => {
    if (activeRow && !playingAudio) {
      const ref = getRowPlayableRef(activeRow.assignment);
      if (ref) setPlayingAudio(ref);
    }
  }, [activeRow, playingAudio]);

  const handleRowPlayClick = (row: FlatRow) => {
    const ref = getRowPlayableRef(row.assignment);
    if (!ref) return;
    if (
      playingAudio?.audioType === ref.audioType &&
      playingAudio?.audioId === ref.audioId &&
      activeDcId === row.assignment.id
    ) {
      setToggleCommandSeq((s) => s + 1);
    } else {
      selectRow(row.assignment.id, { autoPlayRef: ref });
    }
  };

  const stepRow = useCallback(
    (delta: number, autoPlayIfReady = false) => {
      if (filteredRows.length === 0) return;
      const startIdx =
        activeFilteredIdx === -1 ? (delta > 0 ? -1 : filteredRows.length) : activeFilteredIdx;
      const nextIdx = Math.min(filteredRows.length - 1, Math.max(0, startIdx + delta));
      const target = filteredRows[nextIdx];
      if (!target) return;
      selectRow(target.assignment.id, {
        autoPlayRef: autoPlayIfReady ? getRowPlayableRef(target.assignment) : undefined,
      });
    },
    [activeFilteredIdx, filteredRows, selectRow],
  );

  const advanceContinuousPlay = useCallback(() => {
    if (filteredRows.length === 0) return;
    for (let i = activeFilteredIdx + 1; i < filteredRows.length; i++) {
      const candidate = filteredRows[i];
      const ref = getRowPlayableRef(candidate.assignment);
      if (ref) {
        selectRow(candidate.assignment.id, { autoPlayRef: ref });
        return;
      }
    }
  }, [activeFilteredIdx, filteredRows, selectRow]);

  const effectiveTransportAudio =
    playingAudio ?? (activeRow ? getRowPlayableRef(activeRow.assignment) : null);
  const transportTakeObj =
    effectiveTransportAudio?.audioType === 'take'
      ? takes.find((t) => t.id === effectiveTransportAudio.audioId) ?? null
      : null;
  const transportVariantObj =
    effectiveTransportAudio?.audioType === 'variant'
      ? variants.find((v) => v.id === effectiveTransportAudio.audioId) ?? null
      : null;
  const transportFilePath =
    transportVariantObj?.file_path ??
    transportTakeObj?.file_path ??
    activeRow?.assignment.playable_file_path ??
    null;
  const transportIsAdopted = Boolean(
    activeRow &&
      effectiveTransportAudio &&
      activeRow.assignment.selected_audio_id === effectiveTransportAudio.audioId &&
      (activeRow.assignment.selected_audio_type ?? 'take') === effectiveTransportAudio.audioType,
  );

  return {
    playingAudio,
    setPlayingAudio,
    isAudioPlaying,
    setIsAudioPlaying,
    playCommand,
    setPlayCommand,
    toggleCommandSeq,
    setToggleCommandSeq,
    continuousPlay,
    setContinuousPlay,
    playbackRate,
    setPlaybackRate,
    selectRow,
    handleRowPlayClick,
    stepRow,
    advanceContinuousPlay,
    effectiveTransportAudio,
    transportTakeObj,
    transportVariantObj,
    transportFilePath,
    transportIsAdopted,
  };
}
