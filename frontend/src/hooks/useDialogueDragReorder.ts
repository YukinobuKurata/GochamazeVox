import { useState, type DragEvent as ReactDragEvent } from 'react';
import { api } from '../api/client';
import type { DropTargetState } from '../components/workspace/types';
import type { Dialogue } from '../types/api';
import type { NotifyFn } from './useToast';

interface UseDialogueDragReorderArgs {
  selectedProjectId: string | null;
  dialogues: Dialogue[];
  setDialogues: (items: Dialogue[]) => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function useDialogueDragReorder({
  selectedProjectId,
  dialogues,
  setDialogues,
  loadDialogues,
  onNotify,
}: UseDialogueDragReorderArgs) {
  const [dragDialogueId, setDragDialogueId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<DropTargetState | null>(null);

  const handleRowDragStart = (e: ReactDragEvent<HTMLTableRowElement>, dialogueId: string) => {
    setDragDialogueId(dialogueId);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', dialogueId);
  };

  const handleRowDragOver = (e: ReactDragEvent<HTMLTableRowElement>, targetDialogueId: string) => {
    if (!dragDialogueId || dragDialogueId === targetDialogueId) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    const rect = e.currentTarget.getBoundingClientRect();
    const position: 'above' | 'below' = e.clientY < rect.top + rect.height / 2 ? 'above' : 'below';
    setDropTarget((cur) =>
      cur && cur.dialogueId === targetDialogueId && cur.position === position
        ? cur
        : { dialogueId: targetDialogueId, position },
    );
  };

  const handleRowDrop = async (e: ReactDragEvent<HTMLTableRowElement>, targetDialogueId: string) => {
    e.preventDefault();
    const sourceId = dragDialogueId || e.dataTransfer.getData('text/plain');
    const pos = dropTarget?.dialogueId === targetDialogueId ? dropTarget.position : 'above';
    setDragDialogueId(null);
    setDropTarget(null);
    if (!selectedProjectId || !sourceId || sourceId === targetDialogueId) return;

    const currentIds = dialogues.map((d) => d.id);
    const fromIdx = currentIds.indexOf(sourceId);
    const targetIdxRaw = currentIds.indexOf(targetDialogueId);
    if (fromIdx === -1 || targetIdxRaw === -1) return;

    const withoutSource = currentIds.filter((id) => id !== sourceId);
    let insertIdx = withoutSource.indexOf(targetDialogueId);
    if (pos === 'below') insertIdx += 1;
    const nextIds = [
      ...withoutSource.slice(0, insertIdx),
      sourceId,
      ...withoutSource.slice(insertIdx),
    ];

    if (nextIds.every((id, i) => id === currentIds[i])) return;

    // Optimistic reorder for instant feedback (with updated sequential order_index)
    const byId = new Map(dialogues.map((d) => [d.id, d]));
    const optimistic: Dialogue[] = [];
    nextIds.forEach((id, idx) => {
      const item = byId.get(id);
      if (item) optimistic.push({ ...item, order_index: idx + 1 });
    });
    setDialogues(optimistic);
    try {
      const updated = await api.reorderDialogues(selectedProjectId, nextIds);
      setDialogues(updated);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
      await loadDialogues(selectedProjectId);
    }
  };

  const clearDropTargetFor = (dialogueId: string) => {
    setDropTarget((cur) => (cur?.dialogueId === dialogueId ? null : cur));
  };

  const resetDrag = () => {
    setDragDialogueId(null);
    setDropTarget(null);
  };

  return {
    dragDialogueId,
    dropTarget,
    handleRowDragStart,
    handleRowDragOver,
    handleRowDrop,
    clearDropTargetFor,
    resetDrag,
  };
}
