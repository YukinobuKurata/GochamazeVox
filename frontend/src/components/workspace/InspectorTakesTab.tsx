import type { Dispatch, SetStateAction } from 'react';
import { AudioLines, BookPlus, Link2, Mic, Play, RefreshCw } from 'lucide-react';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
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
  const { locale, t } = useI18n();

  return (
    <>
      {/* Quick Action Header */}
      <div className="card-subtle">
        <div style={{ fontWeight: 600, marginBottom: 6 }}>
          <RubyText text={activeRow.dialogue.text} />
        </div>
        <div className="row-wrap">
          <select
            aria-label={t('workspace.takes.retakeCandidatesAria')}
            value={retakeCandidates}
            onChange={(e) => onRetakeCandidatesChange(Number(e.target.value))}
          >
            <option value={1}>{t('workspace.candidateSingle')}</option>
            <option value={2}>{t('workspace.candidatePlural', { count: 2 })}</option>
            <option value={3}>{t('workspace.candidatePlural', { count: 3 })}</option>
          </select>
          <button
            type="button"
            className="primary small"
            onClick={() => void onRetake(activeRow.assignment.id, 'new')}
          >
            <RefreshCw size={12} /> {t('workspace.retakeNewSeed')}
          </button>
          <button type="button" className="small" onClick={onOpenReadingModal}>
            <BookPlus size={12} />{' '}
            {activeRowRubyPairsCount > 0
              ? t('workspace.registerRubyToDict', { count: activeRowRubyPairsCount })
              : t('workspace.fixReadingAndRetake')}
          </button>
          <button
            type="button"
            className="small"
            title={t('workspace.takes.reuseTitle')}
            onClick={onOpenReuseModal}
          >
            <Link2 size={12} /> {t('workspace.takes.reuseButton')}
          </button>
          {takes.length > 0 && (
            <button
              type="button"
              className="small"
              title={t('workspace.takes.compareTitle')}
              onClick={onOpenCompareModal}
            >
              <AudioLines size={12} />{' '}
              {t('workspace.takes.compareButton', { count: takes.length + variants.length })}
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
                  <Link2 size={11} /> {t('workspace.takes.reuseAdoptedBadge')}
                </span>
                <span className="mono muted">
                  {formatDurationMs(activeRow.assignment.playable_duration_ms ?? 0, locale)}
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
                  <Play size={11} /> {t('workspace.audition')}
                </button>
                <button
                  type="button"
                  className="small"
                  onClick={() => void onClearReuse(activeRow.assignment.id)}
                >
                  {t('workspace.takes.clearReuseButton')}
                </button>
              </div>
            </div>
            <div className="muted" style={{ fontSize: 11.5 }}>
              {t('workspace.takes.reuseSourceLabel')}{' '}
              <strong>
                {activeRow.assignment.reused_source_project_name ||
                  t('workspace.takes.externalAsset')}
              </strong>
              {activeRow.assignment.reused_source_character_name
                ? ` / ${activeRow.assignment.reused_source_character_name}`
                : ''}
            </div>
          </div>
        )}

      {takes.length === 0 ? (
        <div className="card-subtle muted" style={{ padding: 18, textAlign: 'center' }}>
          <div style={{ marginBottom: 10 }}>{t('workspace.takes.emptyMessage')}</div>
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
              <Mic size={13} /> {t('workspace.takes.generateThisLine')}
            </button>
            {(effective?.error_codes ?? []).includes('LORA_MODEL_MISMATCH') && (
              <button
                type="button"
                className="small"
                onClick={() =>
                  void onEnqueueSelected([activeRow.assignment.id], { useLora: false })
                }
              >
                {t('workspace.generateWithoutLoraOnce')}
              </button>
            )}
          </div>
        </div>
      ) : (
        takes.map((take) => (
          <TakeCard
            key={take.id}
            selectedProjectId={selectedProjectId}
            activeRow={activeRow}
            take={take}
            takeVariants={variants.filter((v) => v.source_take_id === take.id)}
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
