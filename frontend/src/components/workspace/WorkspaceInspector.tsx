import type { Dispatch, SetStateAction } from 'react';
import { Check, Save } from 'lucide-react';
import type { NotifyFn } from '../../hooks/useToast';
import type { useWorkspaceInspector } from '../../hooks/useWorkspaceInspector';
import type {
  AudioTake,
  Character,
  DiagnosticsResponse,
  Dialogue,
  PlayableAudioRef,
} from '../../types/api';
import { InspectorSettingsTab } from './InspectorSettingsTab';
import { InspectorTakesTab } from './InspectorTakesTab';
import type { FlatRow } from './types';

interface WorkspaceInspectorProps {
  selectedProjectId: string | null;
  activeRow: FlatRow | null;
  activeChar: Character | null;
  activeRowRubyPairsCount: number;
  dialogues: Dialogue[];
  dialogueOrderMap: Map<string, number>;
  availableCategories: string[];
  categoryCounts: Map<string, number>;
  diagnostics: DiagnosticsResponse | null;
  skipLoraOnce: boolean;
  inspector: ReturnType<typeof useWorkspaceInspector>;
  isAudioPlaying: boolean;
  playingAudio: PlayableAudioRef | null;
  effectiveTransportAudio: PlayableAudioRef | null;
  onSetPlayingAudio: (ref: PlayableAudioRef | null) => void;
  onSetPlayCommand: (cmd: { audioType: 'take' | 'variant' | 'reuse'; audioId: string; seq: number }) => void;
  onTogglePlayCommand: Dispatch<SetStateAction<number>>;
  onRetake: (dcId: string, seedMode: 'new' | 'same', baseTakeId?: string) => Promise<void>;
  onEnqueueSelected: (ids?: string[], opts?: { useLora?: boolean; numCandidates?: number }) => Promise<void>;
  onAdoptTake: (dcId: string, takeId: string, takeNum?: number) => Promise<void>;
  onAdoptVariant: (dcId: string, variantId: string, postSpeed?: number | null) => Promise<void>;
  onClearReuse: (dcId: string) => Promise<void>;
  onPromoteTakeToRef: (take: AudioTake, characterId: string, presetId: string | null) => Promise<void>;
  onNormalizeDialogueIds: () => Promise<void>;
  onOpenReadingModal: () => void;
  onOpenReuseModal: () => void;
  onOpenCompareModal: () => void;
  onOpenStalenessModal: () => void;
  onOpenSinglePostSpeedModal: (take: AudioTake) => void;
  onOpenFolder: (filePath: string | null | undefined) => Promise<void>;
  loadDialogues: (pid: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function WorkspaceInspector({
  selectedProjectId,
  activeRow,
  activeChar,
  activeRowRubyPairsCount,
  dialogues,
  dialogueOrderMap,
  availableCategories,
  categoryCounts,
  diagnostics,
  skipLoraOnce,
  inspector,
  isAudioPlaying,
  playingAudio,
  effectiveTransportAudio,
  onSetPlayingAudio,
  onSetPlayCommand,
  onTogglePlayCommand,
  onRetake,
  onEnqueueSelected,
  onAdoptTake,
  onAdoptVariant,
  onClearReuse,
  onPromoteTakeToRef,
  onNormalizeDialogueIds,
  onOpenReadingModal,
  onOpenReuseModal,
  onOpenCompareModal,
  onOpenStalenessModal,
  onOpenSinglePostSpeedModal,
  onOpenFolder,
  loadDialogues,
  onNotify,
}: WorkspaceInspectorProps) {
  return (
    <div className="pane pane-right">
      {!activeRow ? (
        <div className="scroll-area">
          <div className="card-subtle muted" style={{ padding: 20, textAlign: 'center' }}>
            <div style={{ marginBottom: 8 }}>
              左の一覧からセリフを選択すると、Take試聴・リテイク・詳細設定が表示されます。
            </div>
            <div style={{ fontSize: 11.5 }}>
              ショートカット: <kbd className="studio-kbd">Space</kbd> 再生/停止 ・{' '}
              <kbd className="studio-kbd">↑</kbd>
              <kbd className="studio-kbd">↓</kbd> 行移動 ・{' '}
              <kbd className="studio-kbd">A</kbd> 採用 ・{' '}
              <kbd className="studio-kbd">R</kbd> リテイク
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* Inspector Header + Auto-Save Indicator */}
          <div className="toolbar" style={{ justifyContent: 'space-between' }}>
            <div className="row" style={{ minWidth: 0 }}>
              <strong className="mono">
                #{dialogueOrderMap.get(activeRow.dialogue.id) ?? 1}
              </strong>
              <span style={{ fontWeight: 600 }}>{activeRow.assignment.character_name}</span>
              <span className="mono muted" style={{ fontSize: 11 }} title="固定の台本ID（external_id）">
                ID:{activeRow.dialogue.external_id || '-'}
              </span>
            </div>
            <div className="row">
              {inspector.saveState === 'saving' && <span className="save-pill saving">保存中...</span>}
              {inspector.saveState === 'saved' && (
                <span className="save-pill saved">
                  <Check size={11} /> 自動保存済
                </span>
              )}
              {inspector.saveState === 'dirty' && (
                <button
                  type="button"
                  className="primary small"
                  onClick={() => {
                    if (inspector.bufferRef.current) {
                      void inspector.persistBuffer({ ...inspector.bufferRef.current }, true);
                    }
                  }}
                >
                  <Save size={11} /> 今すぐ保存
                </button>
              )}
            </div>
          </div>

          {/* Inspector Tabs (modern-web-guidance: tabs) */}
          <div
            className="inspector-tabs"
            role="tablist"
            aria-label="インスペクター表示切替"
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
                e.preventDefault();
                inspector.setInspectorTab((t) => (t === 'takes' ? 'settings' : 'takes'));
              }
            }}
          >
            <button
              type="button"
              role="tab"
              className="inspector-tab"
              aria-selected={inspector.inspectorTab === 'takes'}
              onClick={() => inspector.setInspectorTab('takes')}
            >
              Take・試聴 ({inspector.takes.length})
            </button>
            <button
              type="button"
              role="tab"
              className="inspector-tab"
              aria-selected={inspector.inspectorTab === 'settings'}
              onClick={() => inspector.setInspectorTab('settings')}
            >
              詳細設定・辞書
              {inspector.effective && inspector.effective.dictionary_result.applied.length > 0 && (
                <span className="badge badge-info" style={{ marginLeft: 5 }}>
                  辞書 {inspector.effective.dictionary_result.applied.length}
                </span>
              )}
            </button>
          </div>

          <div className="scroll-area" role="tabpanel">
            {inspector.inspectorTab === 'takes' ? (
              <InspectorTakesTab
                selectedProjectId={selectedProjectId}
                activeRow={activeRow}
                activeRowRubyPairsCount={activeRowRubyPairsCount}
                effective={inspector.effective}
                takes={inspector.takes}
                variants={inspector.variants}
                retakeCandidates={inspector.retakeCandidates}
                onRetakeCandidatesChange={inspector.setRetakeCandidates}
                isAudioPlaying={isAudioPlaying}
                playingAudio={playingAudio}
                effectiveTransportAudio={effectiveTransportAudio}
                onSetPlayingAudio={onSetPlayingAudio}
                onSetPlayCommand={onSetPlayCommand}
                onTogglePlayCommand={onTogglePlayCommand}
                onRetake={onRetake}
                onEnqueueSelected={onEnqueueSelected}
                onAdoptTake={onAdoptTake}
                onAdoptVariant={onAdoptVariant}
                onClearReuse={onClearReuse}
                onPromoteTakeToRef={onPromoteTakeToRef}
                onOpenReadingModal={onOpenReadingModal}
                onOpenReuseModal={onOpenReuseModal}
                onOpenCompareModal={onOpenCompareModal}
                onOpenSinglePostSpeedModal={onOpenSinglePostSpeedModal}
                onOpenFolder={onOpenFolder}
                loadDialogues={loadDialogues}
                loadInspector={inspector.loadInspector}
                onNotify={onNotify}
              />
            ) : (
              <InspectorSettingsTab
                selectedProjectId={selectedProjectId}
                activeRow={activeRow}
                activeChar={activeChar}
                activeRowRubyPairsCount={activeRowRubyPairsCount}
                dialogues={dialogues}
                dialogueOrderMap={dialogueOrderMap}
                availableCategories={availableCategories}
                categoryCounts={categoryCounts}
                diagnostics={diagnostics}
                effective={inspector.effective}
                readingOverrides={inspector.readingOverrides}
                skipLoraOnce={skipLoraOnce}
                inspector={inspector}
                onNormalizeDialogueIds={onNormalizeDialogueIds}
                onEnqueueSelected={onEnqueueSelected}
                onOpenStalenessModal={onOpenStalenessModal}
                onOpenReadingModal={onOpenReadingModal}
                loadDialogues={loadDialogues}
                loadInspector={inspector.loadInspector}
                onNotify={onNotify}
              />
            )}
          </div>
        </>
      )}
    </div>
  );
}
