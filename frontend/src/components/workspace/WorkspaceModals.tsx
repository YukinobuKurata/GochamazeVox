import type { NotifyFn } from '../../hooks/useToast';
import type {
  AudioTake,
  AudioVariant,
  Character,
  DiagnosticsResponse,
} from '../../types/api';
import { AudioCompareModal } from '../ui/AudioCompareModal';
import { AudioExportModal } from '../ui/AudioExportModal';
import { AudioReuseModal } from '../ui/AudioReuseModal';
import { BulkEditModal } from '../ui/BulkEditModal';
import { BulkScriptAddModal } from '../ui/BulkScriptAddModal';
import { DictionaryImpactModal } from '../ui/DictionaryImpactModal';
import { ModalDialog } from '../ui/ModalDialog';
import { PostSpeedModal } from '../ui/PostSpeedModal';
import { QuickDictionaryRetakeModal } from '../ui/QuickDictionaryRetakeModal';
import { ScriptImportModal } from '../ui/ScriptImportModal';
import { StalenessReportModal } from '../ui/StalenessReportModal';
import { AddDialogueModal } from './AddDialogueModal';
import { CategoryRenameModal } from './CategoryRenameModal';
import type { FlatRow, PostSpeedModalState } from './types';

interface WorkspaceModalsProps {
  selectedProjectId: string | null;
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  activeRow: FlatRow | null;
  checkedIds: Set<string>;
  takes: AudioTake[];
  variants: AudioVariant[];
  availableCategories: string[];
  categoryCounts: Map<string, number>;
  showAddModal: boolean;
  onCloseAddModal: () => void;
  showBulkModal: boolean;
  onCloseBulkModal: () => void;
  showImportModal: boolean;
  onCloseImportModal: () => void;
  showReadingModal: boolean;
  onCloseReadingModal: () => void;
  showReuseModal: boolean;
  onCloseReuseModal: () => void;
  showCompareModal: boolean;
  onCloseCompareModal: () => void;
  showBulkEditModal: boolean;
  onCloseBulkEditModal: () => void;
  showShortcutHelpModal: boolean;
  onCloseShortcutHelpModal: () => void;
  showAudioExportModal: boolean;
  onCloseAudioExportModal: () => void;
  showImpactModal: boolean;
  onCloseImpactModal: () => void;
  showStalenessModal: boolean;
  onCloseStalenessModal: () => void;
  postSpeedModal: PostSpeedModalState;
  onClosePostSpeedModal: () => void;
  showCategoryRenameModal: boolean;
  renameCatOld: string;
  renameCatNew: string;
  renamingCategory: boolean;
  onChangeRenameCatOld: (val: string) => void;
  onChangeRenameCatNew: (val: string) => void;
  onConfirmRenameCategory: () => Promise<void>;
  onCloseCategoryRenameModal: () => void;
  onSelectCreatedAssignment: (dcId: string) => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onRefreshCharacters: () => Promise<void>;
  onRefreshProjects: () => Promise<void>;
  onGoSettings?: () => void;
  onNotify: NotifyFn;
}

export function WorkspaceModals({
  selectedProjectId,
  characters,
  diagnostics,
  activeRow,
  checkedIds,
  takes,
  variants,
  availableCategories,
  categoryCounts,
  showAddModal,
  onCloseAddModal,
  showBulkModal,
  onCloseBulkModal,
  showImportModal,
  onCloseImportModal,
  showReadingModal,
  onCloseReadingModal,
  showReuseModal,
  onCloseReuseModal,
  showCompareModal,
  onCloseCompareModal,
  showBulkEditModal,
  onCloseBulkEditModal,
  showShortcutHelpModal,
  onCloseShortcutHelpModal,
  showAudioExportModal,
  onCloseAudioExportModal,
  showImpactModal,
  onCloseImpactModal,
  showStalenessModal,
  onCloseStalenessModal,
  postSpeedModal,
  onClosePostSpeedModal,
  showCategoryRenameModal,
  renameCatOld,
  renameCatNew,
  renamingCategory,
  onChangeRenameCatOld,
  onChangeRenameCatNew,
  onConfirmRenameCategory,
  onCloseCategoryRenameModal,
  onSelectCreatedAssignment,
  loadDialogues,
  loadInspector,
  onRefreshCharacters,
  onRefreshProjects,
  onGoSettings,
  onNotify,
}: WorkspaceModalsProps) {
  const refreshDialoguesAndInspector = async () => {
    await loadDialogues(selectedProjectId);
    if (activeRow) await loadInspector(activeRow.assignment.id);
  };

  return (
    <>
      <AddDialogueModal
        open={showAddModal}
        selectedProjectId={selectedProjectId}
        characters={characters}
        diagnostics={diagnostics}
        onClose={onCloseAddModal}
        onCreated={async (firstAssignmentId) => {
          await loadDialogues(selectedProjectId);
          if (firstAssignmentId) onSelectCreatedAssignment(firstAssignmentId);
        }}
        onNotify={onNotify}
      />

      <BulkScriptAddModal
        open={showBulkModal}
        projectId={selectedProjectId}
        characters={characters}
        onClose={onCloseBulkModal}
        onCreated={async (_count, firstAssignmentId) => {
          await loadDialogues(selectedProjectId);
          if (firstAssignmentId) onSelectCreatedAssignment(firstAssignmentId);
        }}
        onNotify={onNotify}
      />

      <QuickDictionaryRetakeModal
        open={showReadingModal}
        dcId={activeRow?.assignment.id ?? null}
        dialogueText={activeRow?.dialogue.text ?? ''}
        characterName={activeRow?.assignment.character_name ?? ''}
        onClose={onCloseReadingModal}
        onCompleted={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <ScriptImportModal
        open={showImportModal}
        projectId={selectedProjectId}
        characters={characters}
        onClose={onCloseImportModal}
        onImported={async () => {
          await onRefreshCharacters();
          await loadDialogues(selectedProjectId);
          await onRefreshProjects();
        }}
        onGoSettings={onGoSettings}
        onNotify={onNotify}
      />

      <AudioExportModal
        open={showAudioExportModal}
        projectId={selectedProjectId}
        characters={characters}
        checkedDcIds={Array.from(checkedIds)}
        onClose={onCloseAudioExportModal}
        onNotify={onNotify}
      />

      <PostSpeedModal
        open={postSpeedModal.open}
        mode={postSpeedModal.mode}
        projectId={selectedProjectId}
        dcId={activeRow?.assignment.id ?? null}
        sourceTake={postSpeedModal.sourceTake}
        existingVariants={variants}
        adoptedAudioType={activeRow?.assignment.selected_audio_type ?? null}
        adoptedAudioId={activeRow?.assignment.selected_audio_id ?? null}
        batchDcIds={Array.from(checkedIds)}
        characterName={activeRow?.assignment.character_name}
        dialoguePreview={activeRow?.dialogue.text}
        ffmpegAvailable={diagnostics?.ffmpeg.available ?? true}
        onClose={onClosePostSpeedModal}
        onChanged={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <DictionaryImpactModal
        open={showImpactModal}
        projectId={selectedProjectId}
        onClose={onCloseImpactModal}
        onChanged={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <StalenessReportModal
        open={showStalenessModal}
        projectId={selectedProjectId}
        onClose={onCloseStalenessModal}
        onChanged={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <AudioReuseModal
        open={showReuseModal}
        dialogue={activeRow?.dialogue ?? null}
        assignment={activeRow?.assignment ?? null}
        onClose={onCloseReuseModal}
        onReused={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <AudioCompareModal
        open={showCompareModal}
        dialogue={activeRow?.dialogue ?? null}
        assignment={activeRow?.assignment ?? null}
        takes={takes}
        variants={variants}
        onClose={onCloseCompareModal}
        onChanged={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <BulkEditModal
        open={showBulkEditModal}
        projectId={selectedProjectId}
        selectedDcIds={Array.from(checkedIds)}
        characters={characters}
        availableCategories={availableCategories}
        onClose={onCloseBulkEditModal}
        onApplied={refreshDialoguesAndInspector}
        onNotify={onNotify}
      />

      <ModalDialog
        open={showShortcutHelpModal}
        title="キーボードショートカット一覧"
        onClose={onCloseShortcutHelpModal}
        maxWidth={500}
      >
        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: 110 }}>キー</th>
              <th>動作</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="mono">Space</td>
              <td>選択中の音声を再生 / 一時停止</td>
            </tr>
            <tr>
              <td className="mono">↓ / J・↑ / K</td>
              <td>次 / 前のセリフへ移動（再生中は続けて試聴）</td>
            </tr>
            <tr>
              <td className="mono">[ / ]</td>
              <td>選択中セリフ内の Take を前後に切替試聴</td>
            </tr>
            <tr>
              <td className="mono">C</td>
              <td>複数 Take・派生音声の並列比較モーダルを開く</td>
            </tr>
            <tr>
              <td className="mono">A または 1</td>
              <td>再生中 / 選択中の Take・派生音声を採用（★）</td>
            </tr>
            <tr>
              <td className="mono">2 / 3 / 4</td>
              <td>評価ステータス変更（2:保留 / 3:要リテイク / 4:不採用）</td>
            </tr>
            <tr>
              <td className="mono">R</td>
              <td>選択中セリフを新 Seed でリテイク</td>
            </tr>
            <tr>
              <td className="mono">?</td>
              <td>このショートカット一覧を開閉</td>
            </tr>
          </tbody>
        </table>
      </ModalDialog>

      <CategoryRenameModal
        open={showCategoryRenameModal}
        availableCategories={availableCategories}
        categoryCounts={categoryCounts}
        renameCatOld={renameCatOld}
        renameCatNew={renameCatNew}
        renamingCategory={renamingCategory}
        onChangeRenameCatOld={onChangeRenameCatOld}
        onChangeRenameCatNew={onChangeRenameCatNew}
        onConfirm={onConfirmRenameCategory}
        onClose={onCloseCategoryRenameModal}
      />
    </>
  );
}
