import { Archive, Copy, Trash2, Upload } from 'lucide-react';
import type { useProjectModals } from '../../hooks/useProjectModals';
import type { Project } from '../../types/api';
import { ModalDialog } from '../ui/ModalDialog';

interface ProjectModalsProps {
  selectedProject: Project | null;
  modals: ReturnType<typeof useProjectModals>;
}

export function ProjectModals({ selectedProject, modals }: ProjectModalsProps) {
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
        title="新規プロジェクト作成"
        onClose={() => modals.setShowNewProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button type="button" onClick={() => modals.setShowNewProjModal(false)}>
              キャンセル
            </button>
            <button type="button" className="primary" onClick={() => void modals.handleCreateProject()}>
              作成
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">プロジェクト名</span>
          <input
            autoFocus
            type="text"
            placeholder="例：能舞台の建築解説 #01"
            value={modals.newProjName}
            onChange={(e) => modals.setNewProjName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void modals.handleCreateProject();
            }}
          />
          <span className="form-label">利用モード</span>
          <select
            value={modals.newProjType}
            onChange={(e) => modals.setNewProjType(e.target.value as 'video_script' | 'voice_library')}
          >
            <option value="video_script">動画台本モード</option>
            <option value="voice_library">セリフ素材・音声素材ライブラリモード</option>
          </select>
        </div>
      </ModalDialog>

      {/* Global Modal: Edit / Rename Project */}
      <ModalDialog
        open={modals.showEditProjModal}
        title="プロジェクト名・情報の変更"
        onClose={() => modals.setShowEditProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button type="button" onClick={() => modals.setShowEditProjModal(false)}>
              キャンセル
            </button>
            <button type="button" className="primary" onClick={() => void modals.handleSaveProjectEdit()}>
              保存
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">プロジェクト名 *</span>
          <input
            autoFocus
            type="text"
            value={modals.editProjName}
            onChange={(e) => modals.setEditProjName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void modals.handleSaveProjectEdit();
            }}
          />
          <span className="form-label">利用モード</span>
          <select
            value={modals.editProjType}
            onChange={(e) => modals.setEditProjType(e.target.value as 'video_script' | 'voice_library')}
          >
            <option value="video_script">動画台本モード</option>
            <option value="voice_library">セリフ素材・音声素材ライブラリモード</option>
          </select>
          <span className="form-label">説明・メモ</span>
          <textarea
            rows={2}
            value={modals.editProjDesc}
            onChange={(e) => modals.setEditProjDesc(e.target.value)}
          />
          <span className="form-label">使用する辞書</span>
          <div style={{ display: 'grid', gap: 4 }}>
            <div className="muted" style={{ fontSize: 11 }}>
              ※ 共通辞書（global）は常に有効です。分野別・プロジェクト専用辞書はチェックした辞書のみ適用されます。
            </div>
            {modals.allDictionaries.filter((d) => d.scope === 'domain' || d.scope === 'project').length === 0 ? (
              <span className="muted" style={{ fontSize: 11.5 }}>
                割当可能な分野別・プロジェクト専用辞書はまだありません（「読み上げ辞書」タブから作成できます）。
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
                        {d.scope === 'project' ? 'PJ専用' : '分野別'} / {d.entry_count}項目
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
        title="プロジェクトをインポート"
        onClose={() => modals.setImportProjData(null)}
        maxWidth={500}
        footer={
          <>
            <button
              type="button"
              disabled={modals.importingProject}
              onClick={() => modals.setImportProjData(null)}
            >
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.importingProject || !modals.importProjData?.name.trim()}
              onClick={() => void modals.handleConfirmImportProject()}
            >
              <Upload size={13} />{' '}
              {modals.importingProject ? 'インポート中...' : '新規プロジェクトとして取り込む'}
            </button>
          </>
        }
      >
        {modals.importProjData && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="dict-preview-box">
              <div>
                セリフ数：<strong>{modals.importProjData.dialogueCount}</strong> 件
              </div>
              {modals.importProjData.characterNames.length > 0 && (
                <div className="muted" style={{ fontSize: 12, marginTop: 3 }}>
                  使用キャラ：{modals.importProjData.characterNames.join(' / ')}
                </div>
              )}
              <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
                ※ 既存プロジェクトは上書きされず、常に新しいプロジェクトとして追加されます。
              </div>
            </div>
            <div className="form-grid">
              <span className="form-label">取込後のプロジェクト名</span>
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
        title="プロジェクトを複製"
        onClose={() => modals.setShowDupProjModal(false)}
        maxWidth={460}
        footer={
          <>
            <button
              type="button"
              disabled={modals.duplicatingProject}
              onClick={() => modals.setShowDupProjModal(false)}
            >
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.duplicatingProject || !modals.dupProjName.trim()}
              onClick={() => void modals.handleDuplicateProject()}
            >
              <Copy size={12} /> {modals.duplicatingProject ? '複製中...' : '複製する'}
            </button>
          </>
        }
      >
        <div style={{ display: 'grid', gap: 10 }}>
          <div className="muted" style={{ fontSize: 12 }}>
            セリフ一覧（並び順・ルビ）・キャラクター割当・プリセット／詳細設定・個別読み上書きをすべて複製します（過去の生成済み Take 音声は複製されず、新規プロジェクトとして開始します）。
          </div>
          <div className="form-grid">
            <span className="form-label">複製後の名前 *</span>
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
        title="プロジェクトを削除"
        onClose={() => !modals.deletingProject && modals.setShowDeleteProjModal(false)}
        maxWidth={480}
        footer={
          <>
            <button
              type="button"
              disabled={modals.deletingProject}
              onClick={() => modals.setShowDeleteProjModal(false)}
            >
              キャンセル
            </button>
            <button
              type="button"
              className="danger"
              disabled={modals.deletingProject || !selectedProject}
              onClick={() => void modals.handleDeleteProject()}
            >
              <Trash2 size={12} /> {modals.deletingProject ? '削除中...' : 'このプロジェクトを削除'}
            </button>
          </>
        }
      >
        {selectedProject && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div>
              プロジェクト <strong>「{selectedProject.name}」</strong> を削除しますか？
            </div>
            <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12, display: 'grid', gap: 4 }}>
              <div>
                登録セリフ数：<strong>{selectedProject.dialogue_count ?? 0} 件</strong>（キャラ割当：
                {selectedProject.pair_count ?? 0} 件）
              </div>
              <div className="muted">
                ※ プロジェクトと DB 上のセリフ・設定データのみを削除します（この操作は元に戻せません）。
              </div>
              <div className="muted">
                ※ 過去に生成済みの音声ファイル（<code className="mono">user-data/outputs/takes/</code> 内）は安全のため削除されずそのまま残ります。
              </div>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Global Modal: Project ZIP Backup (Phase 5A) */}
      <ModalDialog
        open={modals.showBackupProjModal}
        title="プロジェクトを ZIP バックアップ"
        onClose={() => !modals.backingUpProject && modals.setShowBackupProjModal(false)}
        maxWidth={500}
        footer={
          <>
            <button
              type="button"
              disabled={modals.backingUpProject}
              onClick={() => modals.setShowBackupProjModal(false)}
            >
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={modals.backingUpProject || !selectedProject}
              onClick={() => void modals.handleCreateProjectBackup()}
            >
              <Archive size={12} />{' '}
              {modals.backingUpProject ? '作成中...' : 'ZIP バックアップを作成'}
            </button>
          </>
        }
      >
        {selectedProject && (
          <div style={{ display: 'grid', gap: 10, fontSize: 12.5 }}>
            <div>
              対象プロジェクト：<strong>{selectedProject.name}</strong>
            </div>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={modals.backupProjIncludeAudio}
                onChange={(e) => modals.setBackupProjIncludeAudio(e.target.checked)}
              />
              <span>このプロジェクトの生成済み音声（Take / 派生音声 WAV）も ZIP に含める</span>
            </label>
            <div className="form-grid">
              <span className="form-label">メモ（任意）</span>
              <input
                value={modals.backupProjNote}
                onChange={(e) => modals.setBackupProjNote(e.target.value)}
                placeholder="例：初稿完了バックアップ"
              />
            </div>
            <div className="muted" style={{ fontSize: 11.5, lineHeight: 1.5 }}>
              保存先：<code className="mono">user-data/backups/</code>（Google OAuth 認証情報・外部大容量モデルは含まれません）。
              「設定・診断」タブの「バックアップ ＆ 復元」からいつでも新規プロジェクトとして非破壊復元できます。
            </div>
          </div>
        )}
      </ModalDialog>
    </>
  );
}
