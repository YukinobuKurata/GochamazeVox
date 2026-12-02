import { useRef, useState, type ChangeEvent } from 'react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import type { DictionaryInfo, Project } from '../types/api';
import { buildTimestampedExportFilename, downloadJsonFile } from '../utils/format';
import type { NotifyFn } from './useToast';

export interface ImportProjectPreview {
  payload: Record<string, unknown>;
  name: string;
  dialogueCount: number;
  characterNames: string[];
}

interface UseProjectModalsArgs {
  selectedProject: Project | null;
  setProjects: (list: Project[]) => void;
  setSelectedProjectId: (id: string | null) => void;
  refreshProjects: () => Promise<void>;
  refreshCharacters: () => Promise<void>;
  onSelectWorkspaceTab: () => void;
  notify: NotifyFn;
}

export function useProjectModals({
  selectedProject,
  setProjects,
  setSelectedProjectId,
  refreshProjects,
  refreshCharacters,
  onSelectWorkspaceTab,
  notify,
}: UseProjectModalsArgs) {
  const { t } = useI18n();
  // New Project
  const [showNewProjModal, setShowNewProjModal] = useState(false);
  const [newProjName, setNewProjName] = useState('');
  const [newProjType, setNewProjType] = useState<'video_script' | 'voice_library'>('video_script');

  // Edit / Rename Project & Project Dictionaries
  const [showEditProjModal, setShowEditProjModal] = useState(false);
  const [editProjName, setEditProjName] = useState('');
  const [editProjDesc, setEditProjDesc] = useState('');
  const [editProjType, setEditProjType] = useState<'video_script' | 'voice_library'>('video_script');
  const [allDictionaries, setAllDictionaries] = useState<DictionaryInfo[]>([]);
  const [editProjDictIds, setEditProjDictIds] = useState<string[]>([]);

  // Duplicate Project
  const [showDupProjModal, setShowDupProjModal] = useState(false);
  const [dupProjName, setDupProjName] = useState('');
  const [duplicatingProject, setDuplicatingProject] = useState(false);

  // Delete Project
  const [showDeleteProjModal, setShowDeleteProjModal] = useState(false);
  const [deletingProject, setDeletingProject] = useState(false);

  // Project ZIP Backup (Phase 5A)
  const [showBackupProjModal, setShowBackupProjModal] = useState(false);
  const [backupProjIncludeAudio, setBackupProjIncludeAudio] = useState(false);
  const [backupProjNote, setBackupProjNote] = useState('');
  const [backingUpProject, setBackingUpProject] = useState(false);

  // Import Project JSON
  const projectImportInputRef = useRef<HTMLInputElement | null>(null);
  const [importProjData, setImportProjData] = useState<ImportProjectPreview | null>(null);
  const [importingProject, setImportingProject] = useState(false);

  const handleCreateProject = async () => {
    if (!newProjName.trim()) return;
    try {
      const created = await api.createProject({
        name: newProjName.trim(),
        project_type: newProjType,
      });
      await refreshProjects();
      setSelectedProjectId(created.id);
      setNewProjName('');
      setShowNewProjModal(false);
      onSelectWorkspaceTab();
      notify(t('project.toast.created', { name: created.name }));
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const openEditProjectModal = () => {
    if (!selectedProject) return;
    setEditProjName(selectedProject.name);
    setEditProjDesc(selectedProject.description ?? '');
    setEditProjType(selectedProject.project_type);
    setShowEditProjModal(true);
    void Promise.all([
      api.listDictionaries(),
      api.listProjectDictionaries(selectedProject.id),
    ])
      .then(([dicts, assigns]) => {
        setAllDictionaries(dicts);
        setEditProjDictIds(assigns.filter((a) => a.enabled).map((a) => a.dictionary_id));
      })
      .catch(() => {});
  };

  const handleSaveProjectEdit = async () => {
    if (!selectedProject || !editProjName.trim()) {
      notify(t('project.toast.enterName'), true);
      return;
    }
    try {
      const updated = await api.updateProject(selectedProject.id, {
        name: editProjName.trim(),
        description: editProjDesc,
        project_type: editProjType,
      });
      await api.updateProjectDictionaries(
        selectedProject.id,
        editProjDictIds.map((did, idx) => ({
          dictionary_id: did,
          priority: (idx + 1) * 10,
          enabled: true,
        })),
      );
      await refreshProjects();
      setShowEditProjModal(false);
      notify(t('project.toast.updated', { name: updated.name }));
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleExportProject = async () => {
    if (!selectedProject) return;
    try {
      const data = await api.exportProject(selectedProject.id);
      const projPrefix = selectedProject.id.slice(0, 8);
      const filename = buildTimestampedExportFilename(
        `${projPrefix}_${selectedProject.name}`,
        '.irodori-project.json',
        `${projPrefix}_project`,
      );
      try {
        const res = await api.saveJsonDialog(
          'projects',
          filename,
          data,
          t('project.dialog.saveJson'),
        );
        if (res.cancelled) return;
        notify(
          t('project.toast.savedJson', {
            name: selectedProject.name,
            path: res.saved_path ?? '',
          }),
          false,
          res.saved_path
            ? {
                label: t('common.openFolder'),
                onClick: () => {
                  void api.openFolder(res.saved_path!).catch((err) => {
                    notify(err instanceof Error ? err.message : String(err), true);
                  });
                },
              }
            : undefined,
        );
      } catch {
        downloadJsonFile(data, filename);
        notify(t('project.toast.exportedJson', { name: selectedProject.name, filename }));
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const openDuplicateProjectModal = () => {
    if (!selectedProject) return;
    setDupProjName(`${selectedProject.name}${t('project.duplicateDefaultSuffix')}`);
    setShowDupProjModal(true);
  };

  const handleDuplicateProject = async () => {
    if (!selectedProject || !dupProjName.trim()) {
      notify(t('project.toast.enterDuplicateName'), true);
      return;
    }
    setDuplicatingProject(true);
    try {
      const res = await api.duplicateProject(selectedProject.id, dupProjName.trim());
      await refreshProjects();
      setSelectedProjectId(res.project.id);
      setShowDupProjModal(false);
      onSelectWorkspaceTab();
      notify(
        t('project.toast.duplicated', {
          name: res.project.name,
          count: res.imported_dialogues,
        }),
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setDuplicatingProject(false);
    }
  };

  const handleDeleteProject = async () => {
    if (!selectedProject) return;
    const targetId = selectedProject.id;
    const targetName = selectedProject.name;
    setDeletingProject(true);
    try {
      await api.deleteProject(targetId);
      const remaining = await api.listProjects();
      setProjects(remaining);
      setSelectedProjectId(remaining[0]?.id ?? null);
      setShowDeleteProjModal(false);
      notify(t('project.toast.deleted', { name: targetName }));
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setDeletingProject(false);
    }
  };

  const openBackupProjectModal = () => {
    setBackupProjIncludeAudio(false);
    setBackupProjNote('');
    setShowBackupProjModal(true);
  };

  const handleCreateProjectBackup = async () => {
    if (!selectedProject) return;
    setBackingUpProject(true);
    try {
      const res = await api.createProjectBackup(selectedProject.id, {
        include_audio: backupProjIncludeAudio,
        note: backupProjNote,
      });
      setShowBackupProjModal(false);
      notify(
        t('project.toast.backedUp', { name: res.project_name, filename: res.filename }),
        false,
        {
          label: t('common.openFolder'),
          onClick: () => {
            void api.openFolder(res.path).catch((err) => {
              notify(err instanceof Error ? err.message : String(err), true);
            });
          },
        },
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBackingUpProject(false);
    }
  };

  const prepareProjectImportPreview = (parsed: Record<string, unknown>, fallbackName: string) => {
    if (
      parsed.export_type !== 'irodori_project' ||
      typeof parsed.project !== 'object' ||
      !parsed.project
    ) {
      notify(t('project.toast.invalidJsonFormat'), true);
      return;
    }
    const projObj = parsed.project as Record<string, unknown>;
    const dlgs = Array.isArray(parsed.dialogues) ? parsed.dialogues : [];
    const chars = Array.isArray(parsed.characters)
      ? (parsed.characters as Array<Record<string, unknown>>).map((c) =>
          String(c.name ?? c.slug ?? ''),
        )
      : [];
    setImportProjData({
      payload: parsed,
      name: String(projObj.name ?? fallbackName),
      dialogueCount: dlgs.length,
      characterNames: chars.filter(Boolean),
    });
  };

  const handleOpenImportProjectDialog = async () => {
    try {
      const res = await api.openJsonDialog('projects', t('project.dialog.openJson'));
      if (res.cancelled || !res.payload) return;
      prepareProjectImportPreview(
        res.payload,
        (res.filename ?? 'project').replace(/\.json$/i, ''),
      );
    } catch {
      projectImportInputRef.current?.click();
    }
  };

  const handleOpenProjectOutputFolder = async () => {
    if (!selectedProject) return;
    try {
      const res = await api.openProjectOutputFolder(selectedProject.id);
      if (res.is_empty) {
        notify(t('project.toast.outputFolderEmpty'));
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleProjectFilePicked = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Record<string, unknown>;
      prepareProjectImportPreview(parsed, file.name.replace(/\.json$/i, ''));
    } catch (err) {
      notify(
        t('project.toast.jsonReadError', {
          message: err instanceof Error ? err.message : String(err),
        }),
        true,
      );
    }
  };

  const handleConfirmImportProject = async () => {
    if (!importProjData || !importProjData.name.trim()) return;
    setImportingProject(true);
    try {
      const res = await api.importProject(importProjData.payload, importProjData.name.trim());
      await Promise.all([refreshProjects(), refreshCharacters()]);
      setSelectedProjectId(res.project.id);
      setImportProjData(null);
      onSelectWorkspaceTab();
      const extra =
        res.created_characters.length > 0
          ? t('project.toast.importedExtraChars', {
              names: res.created_characters.join(', '),
            })
          : '';
      notify(
        t('project.toast.imported', {
          name: res.project.name,
          count: res.imported_dialogues,
          extra,
        }),
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setImportingProject(false);
    }
  };

  return {
    projectImportInputRef,
    showNewProjModal,
    setShowNewProjModal,
    newProjName,
    setNewProjName,
    newProjType,
    setNewProjType,
    handleCreateProject,
    showEditProjModal,
    setShowEditProjModal,
    editProjName,
    setEditProjName,
    editProjDesc,
    setEditProjDesc,
    editProjType,
    setEditProjType,
    allDictionaries,
    editProjDictIds,
    setEditProjDictIds,
    openEditProjectModal,
    handleSaveProjectEdit,
    showDupProjModal,
    setShowDupProjModal,
    dupProjName,
    setDupProjName,
    duplicatingProject,
    openDuplicateProjectModal,
    handleDuplicateProject,
    showDeleteProjModal,
    setShowDeleteProjModal,
    deletingProject,
    handleDeleteProject,
    showBackupProjModal,
    setShowBackupProjModal,
    backupProjIncludeAudio,
    setBackupProjIncludeAudio,
    backupProjNote,
    setBackupProjNote,
    backingUpProject,
    openBackupProjectModal,
    handleCreateProjectBackup,
    importProjData,
    setImportProjData,
    importingProject,
    handleExportProject,
    handleOpenImportProjectDialog,
    handleOpenProjectOutputFolder,
    handleProjectFilePicked,
    handleConfirmImportProject,
  };
}
