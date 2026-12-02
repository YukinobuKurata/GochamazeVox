import { useState, type MutableRefObject } from 'react';
import { api } from '../api/client';
import type { InspectorBuffer } from '../components/workspace/types';
import { useI18n } from '../i18n';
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
  const { t } = useI18n();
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
        t('workspace.actions.csvSavedToast', {
          format:
            formatType === 'wide'
              ? t('workspace.actions.csvFormatWide')
              : t('workspace.actions.csvFormatLong'),
          count: res.row_count,
          path: savedPath ?? '',
        }),
        false,
        savedPath
          ? {
              label: t('common.openFolder'),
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
          onNotify(t('workspace.actions.csvDownloadedToast', { count: res.row_count }));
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
          t('workspace.actions.categoryRenamedToast', {
            oldCategory: res.old_category,
            newCategory: res.new_category,
            count: res.updated_count,
          }),
        );
      } else {
        onNotify(
          t('workspace.actions.categoryClearedToast', {
            oldCategory: res.old_category,
            count: res.updated_count,
          }),
        );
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
      const cname =
        characters.find((c) => c.id === characterId)?.name ??
        t('workspace.actions.characterFallback');
      onNotify(t('workspace.actions.assignedCellToast', { character: cname }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleBulkAssignColumn = async (characterId: string, dialogueIds: string[]) => {
    if (!selectedProjectId || dialogueIds.length === 0) return;
    try {
      const res = await api.bulkAssignCharacters(selectedProjectId, dialogueIds, [characterId]);
      await loadDialogues(selectedProjectId);
      const cname =
        characters.find((c) => c.id === characterId)?.name ??
        t('workspace.actions.characterFallback');
      onNotify(
        t('workspace.actions.bulkAssignedToast', { character: cname, count: res.created_count }),
      );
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
        onNotify(t('workspace.actions.normalizedIdsToast', { count: res.updated_count }));
      } else {
        onNotify(t('workspace.actions.noShortNumericIdsToast'));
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
        onNotify(t('workspace.actions.openFolderFallbackToast'));
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleDeleteAssignment = async (dcId: string) => {
    if (!confirm(t('workspace.actions.deleteAssignmentConfirm'))) return;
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
