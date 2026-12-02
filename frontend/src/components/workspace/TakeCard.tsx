import { useState, type Dispatch, type SetStateAction } from 'react';
import {
  ChevronRight,
  Copy,
  FolderOpen,
  Gauge,
  Pause,
  Play,
  Sparkles,
  Star,
  X,
} from 'lucide-react';
import { api } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import type { AudioTake, AudioVariant, PlayableAudioRef } from '../../types/api';
import { ISSUE_TAG_OPTIONS, formatDurationMs, getIssueTagLabel } from '../../utils/format';
import type { FlatRow } from './types';

interface TakeCardProps {
  selectedProjectId: string | null;
  activeRow: FlatRow;
  take: AudioTake;
  takeVariants: AudioVariant[];
  isAudioPlaying: boolean;
  playingAudio: PlayableAudioRef | null;
  effectiveTransportAudio: PlayableAudioRef | null;
  onSetPlayingAudio: (ref: PlayableAudioRef | null) => void;
  onSetPlayCommand: (cmd: { audioType: 'take' | 'variant' | 'reuse'; audioId: string; seq: number }) => void;
  onTogglePlayCommand: Dispatch<SetStateAction<number>>;
  onAdoptTake: (dcId: string, takeId: string, takeNum?: number) => Promise<void>;
  onAdoptVariant: (dcId: string, variantId: string, postSpeed?: number | null) => Promise<void>;
  onRetakeSameSeed: (dcId: string, baseTakeId: string) => Promise<void>;
  onPromoteTakeToRef: (take: AudioTake, characterId: string, presetId: string | null) => Promise<void>;
  onOpenSinglePostSpeedModal: (take: AudioTake) => void;
  onOpenFolder: (filePath: string | null | undefined) => Promise<void>;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function TakeCard({
  selectedProjectId,
  activeRow,
  take,
  takeVariants,
  isAudioPlaying,
  playingAudio,
  effectiveTransportAudio,
  onSetPlayingAudio,
  onSetPlayCommand,
  onTogglePlayCommand,
  onAdoptTake,
  onAdoptVariant,
  onRetakeSameSeed,
  onPromoteTakeToRef,
  onOpenSinglePostSpeedModal,
  onOpenFolder,
  loadDialogues,
  loadInspector,
  onNotify,
}: TakeCardProps) {
  const { locale, t } = useI18n();
  const isAdopted =
    activeRow.assignment.selected_audio_id === take.id &&
    (activeRow.assignment.selected_audio_type ?? 'take') === 'take';
  const isPlaying =
    isAudioPlaying && playingAudio?.audioType === 'take' && playingAudio?.audioId === take.id;
  const isLoaded =
    effectiveTransportAudio?.audioType === 'take' && effectiveTransportAudio?.audioId === take.id;
  const isMock = Boolean(take.snapshot?.engine_is_mock);
  const snapSeconds =
    take.snapshot?.duration_mode === 'seconds' && typeof take.snapshot?.seconds === 'number'
      ? Number(take.snapshot.seconds)
      : null;
  const secDelta = snapSeconds != null ? take.duration_ms / 1000 - snapSeconds : null;

  const [updatingIssueTags, setUpdatingIssueTags] = useState(false);

  const handleUpdateIssueTags = async (next: string[]) => {
    if (updatingIssueTags) return;
    setUpdatingIssueTags(true);
    try {
      await api.updateTakeReview(take.id, { issue_tags: next });
      await loadInspector(activeRow.assignment.id);
    } catch (err) {
      onNotify(t('workspace.take.issueTagUpdateFailed', { message: (err as Error).message }), true);
    } finally {
      setUpdatingIssueTags(false);
    }
  };

  return (
    <div className={`take-item ${isAdopted ? 'adopted' : ''} ${isLoaded ? 'playing' : ''}`}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div className="row-wrap" style={{ gap: 6 }}>
          <strong className="mono">Take {String(take.take_number).padStart(3, '0')}</strong>
          <span className="mono muted">{formatDurationMs(take.duration_ms, locale)}</span>
          {snapSeconds != null && secDelta != null && (
            <span
              className="badge badge-info mono"
              title={t('workspace.take.targetDiffTitle', { seconds: snapSeconds.toFixed(2) })}
            >
              {t('workspace.take.targetDiffBadge', {
                seconds: snapSeconds.toFixed(2),
                delta: `${secDelta >= 0 ? '+' : ''}${secDelta.toFixed(2)}`,
              })}
            </span>
          )}
          <span className="mono muted">seed:{take.used_seed ?? '-'}</span>
          {isAdopted && <span className="badge badge-adopted">{t('workspace.take.adoptedBadge')}</span>}
          {isMock && <span className="badge badge-warn">MOCK</span>}
        </div>
        <div className="row" style={{ gap: 4 }}>
          <button
            type="button"
            className={`small ${isPlaying ? 'primary' : ''}`}
            onClick={() => {
              if (playingAudio?.audioType === 'take' && playingAudio?.audioId === take.id) {
                onTogglePlayCommand((s) => s + 1);
              } else {
                onSetPlayingAudio({ audioType: 'take', audioId: take.id });
                onSetPlayCommand({ audioType: 'take', audioId: take.id, seq: Date.now() });
              }
            }}
          >
            {isPlaying ? <Pause size={11} /> : <Play size={11} />}{' '}
            {isPlaying ? t('audio.stop') : t('workspace.audition')}
          </button>
          <button
            type="button"
            className={`small ${isAdopted ? 'adopted-action' : ''}`}
            disabled={isAdopted}
            onClick={() => void onAdoptTake(activeRow.assignment.id, take.id, take.take_number)}
          >
            <Star size={11} />{' '}
            {isAdopted ? t('workspace.take.adoptedButton') : t('workspace.take.adoptButton')}
          </button>
          <button
            type="button"
            className="small"
            title={t('workspace.take.postSpeedTitle')}
            onClick={() => onOpenSinglePostSpeedModal(take)}
          >
            <Gauge size={11} /> {t('workspace.postProcessButton')}
          </button>
          <button
            type="button"
            className="small"
            title={t('workspace.take.sameSeedTitle')}
            onClick={() => void onRetakeSameSeed(activeRow.assignment.id, take.id)}
          >
            {t('workspace.take.sameSeedButton')}
          </button>
          <button
            type="button"
            className="small icon-btn"
            title={t('workspace.take.promoteRefTitle')}
            aria-label={t('workspace.take.promoteRefAria')}
            onClick={() =>
              void onPromoteTakeToRef(
                take,
                activeRow.assignment.character_id,
                activeRow.assignment.preset_id,
              )
            }
          >
            <Sparkles size={11} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            title={t('workspace.take.copyPathTitle')}
            aria-label={t('audio.copyPath')}
            onClick={() => {
              void navigator.clipboard
                ?.writeText(take.file_path)
                .then(() => onNotify(t('audio.pathCopied')))
                .catch(() => onNotify(t('audio.pathCopyFailed'), true));
            }}
          >
            <Copy size={11} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            title={t('workspace.openFolderAria')}
            aria-label={t('workspace.openFolderAria')}
            onClick={() => void onOpenFolder(take.file_path)}
          >
            <FolderOpen size={11} />
          </button>
        </div>
      </div>

      {takeVariants.length > 0 && (
        <div
          className="card-subtle"
          style={{ marginTop: 7, padding: '6px 8px', display: 'grid', gap: 5 }}
        >
          <div className="muted" style={{ fontSize: 11, fontWeight: 600 }}>
            {t('workspace.take.variantsHeading', { count: takeVariants.length })}
          </div>
          {takeVariants.map((v) => {
            const isVarAdopted =
              activeRow.assignment.selected_audio_type === 'variant' &&
              activeRow.assignment.selected_audio_id === v.id;
            const isVarPlaying =
              isAudioPlaying &&
              playingAudio?.audioType === 'variant' &&
              playingAudio?.audioId === v.id;
            return (
              <div
                key={v.id}
                className="row"
                style={{
                  justifyContent: 'space-between',
                  gap: 6,
                  padding: '3px 5px',
                  borderRadius: 5,
                  background: isVarAdopted
                    ? 'color-mix(in oklab, var(--ok) 12%, transparent)'
                    : 'transparent',
                }}
              >
                <div className="row-wrap" style={{ gap: 5, fontSize: 11.5 }}>
                  <span className="badge badge-info mono">
                    {t('workspace.take.variantSpeedBadge', {
                      speed: v.post_speed?.toFixed(2) ?? '',
                    })}
                  </span>
                  <span className="mono muted">{formatDurationMs(v.duration_ms, locale)}</span>
                  {v.notes && (
                    <span className="muted" style={{ fontSize: 11 }}>
                      {v.notes}
                    </span>
                  )}
                  {isVarAdopted && (
                    <span className="badge badge-adopted">{t('workspace.take.adoptedBadge')}</span>
                  )}
                </div>
                <div className="row" style={{ gap: 4 }}>
                  <button
                    type="button"
                    className={`small ${isVarPlaying ? 'primary' : ''}`}
                    onClick={() => {
                      if (playingAudio?.audioType === 'variant' && playingAudio?.audioId === v.id) {
                        onTogglePlayCommand((s) => s + 1);
                      } else {
                        onSetPlayingAudio({ audioType: 'variant', audioId: v.id });
                        onSetPlayCommand({ audioType: 'variant', audioId: v.id, seq: Date.now() });
                      }
                    }}
                  >
                    {isVarPlaying ? <Pause size={10} /> : <Play size={10} />}{' '}
                    {isVarPlaying ? t('audio.stop') : t('workspace.audition')}
                  </button>
                  <button
                    type="button"
                    className={`small ${isVarAdopted ? 'adopted-action' : ''}`}
                    disabled={isVarAdopted}
                    onClick={() =>
                      void onAdoptVariant(activeRow.assignment.id, v.id, v.post_speed)
                    }
                  >
                    <Star size={10} />{' '}
                    {isVarAdopted
                      ? t('workspace.take.adoptedButton')
                      : t('workspace.take.adoptButton')}
                  </button>
                  <button
                    type="button"
                    className="small icon-btn"
                    title={t('workspace.take.openVariantFolderTitle')}
                    aria-label={t('workspace.take.openVariantFolderAria')}
                    onClick={() => void onOpenFolder(v.file_path)}
                  >
                    <FolderOpen size={10} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <div className="row-wrap" style={{ marginTop: 6 }}>
        <select
          aria-label={t('workspace.take.reviewStatusAria')}
          value={take.review_status}
          onChange={async (e) => {
            await api.updateTakeReview(take.id, { review_status: e.target.value });
            await loadDialogues(selectedProjectId);
            await loadInspector(activeRow.assignment.id);
          }}
        >
          <option value="unreviewed">{t('status.review.unreviewed')}</option>
          <option value="adopted">{t('status.review.adopted')}</option>
          <option value="hold">{t('status.review.hold')}</option>
          <option value="needs_retake">{t('status.review.needs_retake')}</option>
          <option value="rejected">{t('status.review.rejected')}</option>
        </select>

        <select
          aria-label={t('workspace.take.addIssueTagAria')}
          value=""
          disabled={updatingIssueTags}
          onChange={async (e) => {
            const tag = e.target.value;
            if (!tag) return;
            const next = take.issue_tags.includes(tag)
              ? take.issue_tags.filter((x) => x !== tag)
              : [...take.issue_tags, tag];
            await handleUpdateIssueTags(next);
          }}
        >
          <option value="">{t('workspace.take.addIssueTagPlaceholder')}</option>
          {ISSUE_TAG_OPTIONS.map((tag) => (
            <option key={tag} value={tag}>
              {getIssueTagLabel(tag, locale)}
            </option>
          ))}
        </select>

        {take.issue_tags.map((tag) => {
          const tagLabel = getIssueTagLabel(tag, locale);
          return (
            <button
              key={tag}
              type="button"
              className="badge badge-danger badge-removable"
              disabled={updatingIssueTags}
              title={t('workspace.take.removeIssueTagTitle', { tag: tagLabel })}
              aria-label={t('workspace.take.removeIssueTagAria', { tag: tagLabel })}
              onClick={() => {
                void handleUpdateIssueTags(take.issue_tags.filter((x) => x !== tag));
              }}
            >
              <span>{tagLabel}</span>
              <X size={11} aria-hidden="true" />
            </button>
          );
        })}
      </div>

      <details className="studio-details subtle" style={{ marginTop: 7, marginBottom: 0 }}>
        <summary style={{ padding: '5px 8px', fontSize: 11.5 }}>
          <span>{t('workspace.take.snapshotSummary')}</span>
          <span className="details-chevron" aria-hidden="true">
            <ChevronRight size={13} />
          </span>
        </summary>
        <div className="studio-details-body mono muted" style={{ padding: 8, fontSize: 11 }}>
          <div>{t('workspace.take.snapshotModel', { value: String(take.snapshot?.base_model ?? '-') })}</div>
          <div>
            {t('workspace.take.snapshotSpeakerMode', {
              value: String(take.snapshot?.speaker_mode ?? '-'),
            })}
          </div>
          <div>
            {t('workspace.take.snapshotLora', {
              value: String(take.snapshot?.lora_adapter ?? t('common.none')),
            })}
          </div>
          <div>
            {t('workspace.take.snapshotTtsText', {
              value: String(take.snapshot?.resolved_tts_text ?? '-'),
            })}
          </div>
          <div>
            {t('workspace.take.snapshotCaption', {
              value: String(take.snapshot?.caption ?? t('common.none')),
            })}
          </div>
          <div>{t('workspace.take.snapshotFile', { value: take.file_path })}</div>
        </div>
      </details>
    </div>
  );
}
