import { Archive, Copy, Trash2, Upload } from 'lucide-react';
import type { useProjectModals } from '../../hooks/useProjectModals';
import { useI18n } from '../../i18n';
import type { Project } from '../../types/api';
import { ModalDialog } from '../ui/ModalDialog';

interface ProjectModalsProps {
  selectedProject: Project | null;
  modals: ReturnType<typeof useProjectModals>;
}

export function ProjectModals({ selectedProject, modals }: ProjectModalsProps) {
  const { t } = useI18n();
  return (
    <>
      <input
        ref={modals.projectImportInputRef}
        type="file"
        accept=".json,application/json"
        className="visually-hidden"
        onChange={(e) => void modals.handleProjectFilePicked(e)}
      />

      {/* Global Modal: New Project */}
      <ModalDialog
        open={modals.showNewProjModal}
        title={t('project.modal.newTitle')}
        onClose={() => modals.setShowNewProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button type="button" onClick={() => modals.setShowNewProjModal(false)}>
              {t('common.cancel')}
            </button>
            <button type="button" className="primary" onClick={() => void modals.handleCreateProject()}>
              {t('common.create')}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">{t('project.modal.nameLabel')}</span>
          <input
            autoFocus
            type="text"
            placeholder={t('project.modal.namePlaceholder')}
            value={modals.newProjName}
            onChange={(e) => modals.setNewProjName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void modals.handleCreateProject();
            }}
          />
          <span className="form-label">{t('project.modal.modeLabel')}</span>
          <select
            value={modals.newProjType}
            onChange={(e) => modals.setNewProjType(e.target.value as 'video_script' | 'voice_library')}
          >
            <option value="video_script">{t('project.modal.modeVideoScript')}</option>
            <option value="voice_library">{t('project.modal.modeVoiceLibrary')}</option>
          </select>
        </div>
      </ModalDialog>

      {/* Global Modal: Edit / Rename Project */}
      <ModalDialog
        open={modals.showEditProjModal}
        title={t('project.modal.editTitle')}
        onClose={() => modals.setShowEditProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button type="button" onClick={() => modals.setShowEditProjModal(false)}>
              {t('common.cancel')}
            </button>
            <button type="button" className="primary" onClick={() => void modals.handleSaveProjectEdit()}>
              {t('common.save')}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">{t('project.modal.nameRequiredLabel')}</span>
          <input
            autoFocus
            type="text"
            value={modals.editProjName}
            onChange={(e) => modals.setEditProjName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void modals.handleSaveProjectEdit();
            }}
          />
          <span className="form-label">{t('project.modal.modeLabel')}</span>
          <select
            value={modals.editProjType}
            onChange={(e) => modals.setEditProjType(e.target.value as 'video_script' | 'voice_library')}
          >
            <option value="video_script">{t('project.modal.modeVideoScript')}</option>
            <option value="voice_library">{t('project.modal.modeVoiceLibrary')}</option>
          </select>
          <span className="form-label">{t('project.modal.descLabel')}</span>
          <textarea
            rows={2}
            value={modals.editProjDesc}
            onChange={(e) => modals.setEditProjDesc(e.target.value)}
          />
          <span className="form-label">{t('project.modal.dictsLabel')}</span>
          <div style={{ display: 'grid', gap: 4 }}>
            <div className="muted" style={{ fontSize: 11 }}>
              {t('project.modal.dictsHint')}
            </div>
            {modals.allDictionaries.filter((d) => d.scope === 'domain' || d.scope === 'project').length === 0 ? (
              <span className="muted" style={{ fontSize: 11.5 }}>
                {t('project.modal.dictsEmpty')}
              </span>
            ) : (
              modals.allDictionaries
                .filter((d) => d.scope === 'domain' || d.scope === 'project')
                .map((d) => {
                  const checked = modals.editProjDictIds.includes(d.id);
                  return (
                    <label key={d.id} className="row" style={{ cursor: 'pointer', fontSize: 12 }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) =>
                          modals.setEditProjDictIds((prev) =>
                            e.target.checked ? [...prev, d.id] : prev.filter((id) => id !== d.id),
                          )
                        }
                      />
                      <span>{d.name}</span>
                      <span className="badge badge-muted" style={{ fontSize: 10 }}>
                        {t('project.modal.dictEntryCount', {
                          scope:
                            d.scope === 'project'
                              ? t('project.modal.dictScopeProject')
                              : t('project.modal.dictScopeDomain'),
                          count: d.entry_count,
                        })}
                      </span>
                    </label>
                  );
                })
            )}
          </div>
        </div>
      </ModalDialog>

      {/* Global Modal: Import Project Preview */}
      <ModalDialog
        open={Boolean(modals.importProjData)}
        title={t('project.modal.importTitle')}
        onClose={() => modals.setImportProjData(null)}
        maxWidth={500}
        footer={
          <>
            <button
              type="button"
              disabled={modals.importingProject}
              onClick={() => modals.setImportProjData(null)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.importingProject || !modals.importProjData?.name.trim()}
              onClick={() => void modals.handleConfirmImportProject()}
            >
              <Upload size={13} />{' '}
              {modals.importingProject
                ? t('project.modal.importing')
                : t('project.modal.importConfirm')}
            </button>
          </>
        }
      >
        {modals.importProjData && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="dict-preview-box">
              <div>
                {t('project.modal.importDialogueCount')}
                <strong>{modals.importProjData.dialogueCount}</strong>
              </div>
              {modals.importProjData.characterNames.length > 0 && (
                <div className="muted" style={{ fontSize: 12, marginTop: 3 }}>
                  {t('project.modal.importCharacters', {
                    names: modals.importProjData.characterNames.join(' / '),
                  })}
                </div>
              )}
              <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
                {t('project.modal.importNonDestructiveNote')}
              </div>
            </div>
            <div className="form-grid">
              <span className="form-label">{t('project.modal.importNameLabel')}</span>
              <input
                autoFocus
                type="text"
                value={modals.importProjData.name}
                onChange={(e) =>
                  modals.setImportProjData((prev) =>
                    prev ? { ...prev, name: e.target.value } : null,
                  )
                }
                onKeyDown={(e) => {
                  if (e.key === 'Enter') void modals.handleConfirmImportProject();
                }}
              />
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Global Modal: Duplicate Project */}
      <ModalDialog
        open={modals.showDupProjModal}
        title={t('project.modal.duplicateTitle')}
        onClose={() => modals.setShowDupProjModal(false)}
        maxWidth={460}
        footer={
          <>
            <button
              type="button"
              disabled={modals.duplicatingProject}
              onClick={() => modals.setShowDupProjModal(false)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.duplicatingProject || !modals.dupProjName.trim()}
              onClick={() => void modals.handleDuplicateProject()}
            >
              <Copy size={12} />{' '}
              {modals.duplicatingProject ? t('common.duplicating') : t('project.modal.duplicateConfirm')}
            </button>
          </>
        }
      >
        <div style={{ display: 'grid', gap: 10 }}>
          <div className="muted" style={{ fontSize: 12 }}>
            {t('project.modal.duplicateDesc')}
          </div>
          <div className="form-grid">
            <span className="form-label">{t('project.modal.duplicateNameLabel')}</span>
            <input
              autoFocus
              type="text"
              value={modals.dupProjName}
              onChange={(e) => modals.setDupProjName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing && modals.dupProjName.trim()) {
                  void modals.handleDuplicateProject();
                }
              }}
            />
          </div>
        </div>
      </ModalDialog>

      {/* Global Modal: Delete Project (Option A: DB only, WAV files preserved) */}
      <ModalDialog
        open={modals.showDeleteProjModal}
        title={t('project.modal.deleteTitle')}
        onClose={() => !modals.deletingProject && modals.setShowDeleteProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button
              type="button"
              disabled={modals.deletingProject}
              onClick={() => modals.setShowDeleteProjModal(false)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="danger"
              disabled={modals.deletingProject || !selectedProject}
              onClick={() => void modals.handleDeleteProject()}
            >
              <Trash2 size={12} />{' '}
              {modals.deletingProject ? t('common.deleting') : t('project.modal.deleteConfirm')}
            </button>
          </>
        }
      >
        {selectedProject && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div>{t('project.modal.deleteQuestion', { name: selectedProject.name })}</div>
            <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12, display: 'grid', gap: 4 }}>
              <div>
                {t('project.modal.deleteStats', {
                  dialogues: selectedProject.dialogue_count ?? 0,
                  pairs: selectedProject.pair_count ?? 0,
                })}
              </div>
              <div className="muted">{t('project.modal.deleteDbOnlyNote')}</div>
              <div className="muted">
                {t('project.modal.deleteWavPreservedPrefix')}
                <code className="mono">user-data/outputs/takes/</code>
                {t('project.modal.deleteWavPreservedSuffix')}
              </div>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Global Modal: Project ZIP Backup (Phase 5A) */}
      <ModalDialog
        open={modals.showBackupProjModal}
        title={t('project.modal.backupTitle')}
        onClose={() => !modals.backingUpProject && modals.setShowBackupProjModal(false)}
        maxWidth={500}
        footer={
          <>
            <button
              type="button"
              disabled={modals.backingUpProject}
              onClick={() => modals.setShowBackupProjModal(false)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.backingUpProject || !selectedProject}
              onClick={() => void modals.handleCreateProjectBackup()}
            >
              <Archive size={12} />{' '}
              {modals.backingUpProject ? t('common.creating') : t('project.modal.backupConfirm')}
            </button>
          </>
        }
      >
        {selectedProject && (
          <div style={{ display: 'grid', gap: 10, fontSize: 12.5 }}>
            <div>
              {t('project.modal.backupTargetLabel')}
              <strong>{selectedProject.name}</strong>
            </div>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={modals.backupProjIncludeAudio}
                onChange={(e) => modals.setBackupProjIncludeAudio(e.target.checked)}
              />
              <span>{t('project.modal.backupIncludeAudio')}</span>
            </label>
            <div className="form-grid">
              <span className="form-label">{t('project.modal.backupNoteLabel')}</span>
              <input
                value={modals.backupProjNote}
                onChange={(e) => modals.setBackupProjNote(e.target.value)}
                placeholder={t('project.modal.backupNotePlaceholder')}
              />
            </div>
            <div className="muted" style={{ fontSize: 11.5, lineHeight: 1.5 }}>
              {t('project.modal.backupHintPrefix')}
              <code className="mono">user-data/backups/</code>
              {t('project.modal.backupHintSuffix')}
            </div>
          </div>
        )}
      </ModalDialog>
    </>
  );
}
