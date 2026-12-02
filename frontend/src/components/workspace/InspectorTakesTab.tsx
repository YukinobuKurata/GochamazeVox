import type { Dispatch, SetStateAction } from 'react';
import { AudioLines, BookPlus, Link2, Mic, Play, RefreshCw } from 'lucide-react';
import type { NotifyFn } from '../../hooks/useToast';
import type {
  AudioTake,
  AudioVariant,
  EffectiveConfig,
  PlayableAudioRef,
} from '../../types/api';
import { formatDurationMs } from '../../utils/format';
import { RubyText } from '../ui/RubyText';
import { TakeCard } from './TakeCard';
import type { FlatRow } from './types';

interface InspectorTakesTabProps {
  selectedProjectId: string | null;
  activeRow: FlatRow;
  activeRowRubyPairsCount: number;
  effective: EffectiveConfig | null;
  takes: AudioTake[];
  variants: AudioVariant[];
  retakeCandidates: number;
  onRetakeCandidatesChange: (val: number) => void;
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
  onOpenReadingModal: () => void;
  onOpenReuseModal: () => void;
  onOpenCompareModal: () => void;
  onOpenSinglePostSpeedModal: (take: AudioTake) => void;
  onOpenFolder: (filePath: string | null | undefined) => Promise<void>;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function InspectorTakesTab({
  selectedProjectId,
  activeRow,
  activeRowRubyPairsCount,
  effective,
  takes,
  variants,
  retakeCandidates,
  onRetakeCandidatesChange,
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
  onOpenReadingModal,
  onOpenReuseModal,
  onOpenCompareModal,
  onOpenSinglePostSpeedModal,
  onOpenFolder,
  loadDialogues,
  loadInspector,
  onNotify,
}: InspectorTakesTabProps) {
  return (
    <>
      {/* Quick Action Header */}
      <div className="card-subtle">
        <div style={{ fontWeight: 600, marginBottom: 6 }}>
          <RubyText text={activeRow.dialogue.text} />
        </div>
        <div className="row-wrap">
          <select
            aria-label="リテイク候補数"
            value={retakeCandidates}
            onChange={(e) => onRetakeCandidatesChange(Number(e.target.value))}
          >
            <option value={1}>1候補</option>
            <option value={2}>2候補</option>
            <option value={3}>3候補</option>
          </select>
          <button
            type="button"
            className="primary small"
            onClick={() => void onRetake(activeRow.assignment.id, 'new')}
          >
            <RefreshCw size={12} /> 新Seedでリテイク
          </button>
          <button type="button" className="small" onClick={onOpenReadingModal}>
            <BookPlus size={12} />{' '}
            {activeRowRubyPairsCount > 0
              ? `ルビを辞書登録 (${activeRowRubyPairsCount}件)`
              : '読み修正＆リテイク'}
          </button>
          <button
            type="button"
            className="small"
            title="別プロジェクトの生成音声や外部音声台帳から確認付きで再利用"
            onClick={onOpenReuseModal}
          >
            <Link2 size={12} /> 既存音声を再利用
          </button>
          {takes.length > 0 && (
            <button
              type="button"
              className="small"
              title="複数 Take・派生音声を波形付きで並列比較＆詳細品質評価 (ショートカット: C)"
              onClick={onOpenCompareModal}
            >
              <AudioLines size={12} /> 並列比較 ({takes.length + variants.length})
            </button>
          )}
        </div>
      </div>

      {activeRow.assignment.selected_audio_type === 'reuse' &&
        activeRow.assignment.selected_audio_id && (
          <div className="take-item adopted" style={{ display: 'grid', gap: 6, marginBottom: 8 }}>
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <div className="row-wrap" style={{ gap: 6 }}>
                <span className="badge badge-adopted">
                  <Link2 size={11} /> 再利用音声を採用中
                </span>
                <span className="mono muted">
                  {formatDurationMs(activeRow.assignment.playable_duration_ms ?? 0)}
                </span>
              </div>
              <div className="row" style={{ gap: 4 }}>
                <button
                  type="button"
                  className="small primary"
                  onClick={() => {
                    const ref: PlayableAudioRef = {
                      audioType: 'reuse',
                      audioId: activeRow.assignment.selected_audio_id!,
                    };
                    onSetPlayingAudio(ref);
                    onSetPlayCommand({ ...ref, seq: Date.now() });
                  }}
                >
                  <Play size={11} /> 試聴
                </button>
                <button
                  type="button"
                  className="small"
                  onClick={() => void onClearReuse(activeRow.assignment.id)}
                >
                  再利用を解除
                </button>
              </div>
            </div>
            <div className="muted" style={{ fontSize: 11.5 }}>
              再利用元:{' '}
              <strong>
                {activeRow.assignment.reused_source_project_name || '外部素材'}
              </strong>
              {activeRow.assignment.reused_source_character_name
                ? ` / ${activeRow.assignment.reused_source_character_name}`
                : ''}
            </div>
          </div>
        )}

      {takes.length === 0 ? (
        <div className="card-subtle muted" style={{ padding: 18, textAlign: 'center' }}>
          <div style={{ marginBottom: 10 }}>まだ音声が生成されていません。</div>
          {(effective?.errors.length ?? 0) > 0 && (
            <div className="callout-danger" role="alert">
              {effective?.errors.join(' / ')}
            </div>
          )}
          <div className="row-wrap" style={{ justifyContent: 'center' }}>
            <button
              type="button"
              className="primary"
              disabled={(effective?.errors.length ?? 0) > 0}
              onClick={() => void onEnqueueSelected([activeRow.assignment.id])}
            >
              <Mic size={13} /> このセリフを生成する
            </button>
            {(effective?.error_codes ?? []).includes('LORA_MODEL_MISMATCH') && (
              <button
                type="button"
                className="small"
                onClick={() =>
                  void onEnqueueSelected([activeRow.assignment.id], { useLora: false })
                }
              >
                LoRA なしでこの回だけ生成
              </button>
            )}
          </div>
        </div>
      ) : (
        takes.map((t) => (
          <TakeCard
            key={t.id}
            selectedProjectId={selectedProjectId}
            activeRow={activeRow}
            take={t}
            takeVariants={variants.filter((v) => v.source_take_id === t.id)}
            isAudioPlaying={isAudioPlaying}
            playingAudio={playingAudio}
            effectiveTransportAudio={effectiveTransportAudio}
            onSetPlayingAudio={onSetPlayingAudio}
            onSetPlayCommand={onSetPlayCommand}
            onTogglePlayCommand={onTogglePlayCommand}
            onAdoptTake={onAdoptTake}
            onAdoptVariant={onAdoptVariant}
            onRetakeSameSeed={(dcId, baseTakeId) => onRetake(dcId, 'same', baseTakeId)}
            onPromoteTakeToRef={onPromoteTakeToRef}
            onOpenSinglePostSpeedModal={onOpenSinglePostSpeedModal}
            onOpenFolder={onOpenFolder}
            loadDialogues={loadDialogues}
            loadInspector={loadInspector}
            onNotify={onNotify}
          />
        ))
      )}
    </>
  );
}
