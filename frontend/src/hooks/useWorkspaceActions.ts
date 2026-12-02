import { useState, type MutableRefObject } from 'react';
import { api } from '../api/client';
import type { InspectorBuffer } from '../components/workspace/types';
import type { Character } from '../types/api';
import type { NotifyFn } from './useToast';

interface UseWorkspaceActionsArgs {
  selectedProjectId: string | null;
  characters: Character[];
  activeDcId: string | null;
  setActiveDcId: (id: string | null) => void;
  setInspectorTab: (tab: 'takes' | 'settings') => void;
  availableCategories: string[];
  categoryFilter: string;
  setCategoryFilter: (cat: string) => void;
  isDirtyRef: MutableRefObject<boolean>;
  bufferRef: MutableRefObject<InspectorBuffer | null>;
  editCategory: string;
  setEditCategory: (val: string) => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function useWorkspaceActions({
  selectedProjectId,
  characters,
  activeDcId,
  setActiveDcId,
  setInspectorTab,
  availableCategories,
  categoryFilter,
  setCategoryFilter,
  isDirtyRef,
  bufferRef,
  editCategory,
  setEditCategory,
  loadDialogues,
  onNotify,
}: UseWorkspaceActionsArgs) {
  const [showCategoryRenameModal, setShowCategoryRenameModal] = useState(false);
  const [renameCatOld, setRenameCatOld] = useState('');
  const [renameCatNew, setRenameCatNew] = useState('');
  const [renamingCategory, setRenamingCategory] = useState(false);

  const handleExportCsv = async (formatType: 'wide' | 'long') => {
    if (!selectedProjectId) return;
    try {
      const res = await api.exportProjectCsv(selectedProjectId, {
        format_type: formatType,
        use_native_dialog: true,
      });
      if (res.cancelled) return;
      const savedPath = res.saved_path;
      onNotify(
        `台本 CSV（${formatType === 'wide' ? '横持ち A〜P互換' : '縦持ち Long'} / ${res.row_count}行）を保存しました: ${savedPath}`,
        false,
        savedPath
          ? {
              label: 'フォルダを開く',
              onClick: () => {
                void api.openFolder(savedPath).catch((err) => {
                  onNotify(err instanceof Error ? err.message : String(err), true);
                });
              },
            }
          : undefined,
      );
    } catch {
      try {
        const res = await api.exportProjectCsv(selectedProjectId, {
          format_type: formatType,
          use_native_dialog: false,
        });
        if (res.csv_content) {
          const blob = new Blob([res.csv_content], { type: 'text/csv;charset=utf-8' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = res.filename || `script_${formatType}.csv`;
          a.click();
          URL.revokeObjectURL(url);
          onNotify(`台本 CSV（${res.row_count}行）をダウンロードしました。`);
        }
      } catch (err) {
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    }
  };

  const openCategoryRenameModal = () => {
    if (availableCategories.length === 0) return;
    const initial =
      categoryFilter !== 'all' && availableCategories.includes(categoryFilter)
        ? categoryFilter
        : availableCategories[0];
    setRenameCatOld(initial);
    setRenameCatNew(initial);
    setShowCategoryRenameModal(true);
  };

  const handleRenameCategory = async () => {
    if (!selectedProjectId || !renameCatOld) return;
    const nextName = renameCatNew.trim();
    if (nextName === renameCatOld) return;
    setRenamingCategory(true);
    try {
      const res = await api.renameProjectCategory(selectedProjectId, renameCatOld, nextName);
      await loadDialogues(selectedProjectId);
      if (categoryFilter === renameCatOld) {
        setCategoryFilter(nextName || 'all');
      }
      if (!isDirtyRef.current && editCategory.trim() === renameCatOld) {
        setEditCategory(nextName);
        if (bufferRef.current) {
          bufferRef.current = {
            ...bufferRef.current,
            editCategory: nextName,
            originalCategory: nextName,
          };
        }
      }
      setShowCategoryRenameModal(false);
      if (nextName) {
        onNotify(
          `カテゴリー「${res.old_category}」を「${res.new_category}」へ一括変更しました（${res.updated_count}件）。`,
        );
      } else {
        onNotify(`カテゴリー「${res.old_category}」を解除しました（${res.updated_count}件）。`);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRenamingCategory(false);
    }
  };

  const handleAssignCell = async (dialogueId: string, characterId: string) => {
    if (!selectedProjectId) return;
    try {
      const created = await api.assignCharacter(dialogueId, characterId);
      await loadDialogues(selectedProjectId);
      setActiveDcId(created.id);
      setInspectorTab('settings');
      const cname = characters.find((c) => c.id === characterId)?.name ?? 'キャラクター';
      onNotify(`${cname} をこのセリフへ割り当てました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleBulkAssignColumn = async (characterId: string, dialogueIds: string[]) => {
    if (!selectedProjectId || dialogueIds.length === 0) return;
    try {
      const res = await api.bulkAssignCharacters(selectedProjectId, dialogueIds, [characterId]);
      await loadDialogues(selectedProjectId);
      const cname = characters.find((c) => c.id === characterId)?.name ?? 'キャラクター';
      onNotify(`${cname} を未割当セリフ ${res.created_count} 件へ一括割当しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleNormalizeDialogueIds = async () => {
    if (!selectedProjectId) return;
    try {
      const res = await api.normalizeDialogueIds(selectedProjectId, 4);
      await loadDialogues(selectedProjectId);
      if (res.updated_count > 0) {
        onNotify(
          `数値の台本ID ${res.updated_count} 件を 4 桁ゼロ埋め形式（0001〜）へ統一しました。`,
        );
      } else {
        onNotify('4 桁未満の数値IDはありませんでした。');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleOpenFolder = async (filePath: string | null | undefined) => {
    if (!filePath) return;
    try {
      const res = await api.openFolder(filePath);
      if (res.fallback_to_parent) {
        onNotify('音声ファイルが見つからなかったため、保存先フォルダを開きました。');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleDeleteAssignment = async (dcId: string) => {
    if (!confirm('このセリフ×キャラクター割当を削除しますか？')) return;
    await api.deleteAssignment(dcId);
    if (activeDcId === dcId) setActiveDcId(null);
    await loadDialogues(selectedProjectId);
  };

  return {
    showCategoryRenameModal,
    setShowCategoryRenameModal,
    renameCatOld,
    setRenameCatOld,
    renameCatNew,
    setRenameCatNew,
    renamingCategory,
    handleExportCsv,
    openCategoryRenameModal,
    handleRenameCategory,
    handleAssignCell,
    handleBulkAssignColumn,
    handleNormalizeDialogueIds,
    handleOpenFolder,
    handleDeleteAssignment,
  };
}
