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
import type { AudioTake, AudioVariant, PlayableAudioRef } from '../../types/api';
import { ISSUE_TAG_OPTIONS, formatDurationMs } from '../../utils/format';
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
  take: t,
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
  const isAdopted =
    activeRow.assignment.selected_audio_id === t.id &&
    (activeRow.assignment.selected_audio_type ?? 'take') === 'take';
  const isPlaying =
    isAudioPlaying && playingAudio?.audioType === 'take' && playingAudio?.audioId === t.id;
  const isLoaded =
    effectiveTransportAudio?.audioType === 'take' && effectiveTransportAudio?.audioId === t.id;
  const isMock = Boolean(t.snapshot?.engine_is_mock);
  const snapSeconds =
    t.snapshot?.duration_mode === 'seconds' && typeof t.snapshot?.seconds === 'number'
      ? Number(t.snapshot.seconds)
      : null;
  const secDelta = snapSeconds != null ? t.duration_ms / 1000 - snapSeconds : null;

  const [updatingIssueTags, setUpdatingIssueTags] = useState(false);

  const handleUpdateIssueTags = async (next: string[]) => {
    if (updatingIssueTags) return;
    setUpdatingIssueTags(true);
    try {
      await api.updateTakeReview(t.id, { issue_tags: next });
      await loadInspector(activeRow.assignment.id);
    } catch (err) {
      onNotify(`問題タグの更新に失敗しました: ${(err as Error).message}`, true);
    } finally {
      setUpdatingIssueTags(false);
    }
  };

  return (
    <div className={`take-item ${isAdopted ? 'adopted' : ''} ${isLoaded ? 'playing' : ''}`}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div className="row-wrap" style={{ gap: 6 }}>
          <strong className="mono">Take {String(t.take_number).padStart(3, '0')}</strong>
          <span className="mono muted">{formatDurationMs(t.duration_ms)}</span>
          {snapSeconds != null && secDelta != null && (
            <span
              className="badge badge-info mono"
              title={`目標音声長 ${snapSeconds.toFixed(2)}秒 に対する実測音声長の差`}
            >
              目標{snapSeconds.toFixed(2)}s ({secDelta >= 0 ? '+' : ''}
              {secDelta.toFixed(2)}s)
            </span>
          )}
          <span className="mono muted">seed:{t.used_seed ?? '-'}</span>
          {isAdopted && <span className="badge badge-adopted">★ 採用中</span>}
          {isMock && <span className="badge badge-warn">MOCK</span>}
        </div>
        <div className="row" style={{ gap: 4 }}>
          <button
            type="button"
            className={`small ${isPlaying ? 'primary' : ''}`}
            onClick={() => {
              if (playingAudio?.audioType === 'take' && playingAudio?.audioId === t.id) {
                onTogglePlayCommand((s) => s + 1);
              } else {
                onSetPlayingAudio({ audioType: 'take', audioId: t.id });
                onSetPlayCommand({ audioType: 'take', audioId: t.id, seq: Date.now() });
              }
            }}
          >
            {isPlaying ? <Pause size={11} /> : <Play size={11} />} {isPlaying ? '停止' : '試聴'}
          </button>
          <button
            type="button"
            className={`small ${isAdopted ? 'adopted-action' : ''}`}
            disabled={isAdopted}
            onClick={() => void onAdoptTake(activeRow.assignment.id, t.id, t.take_number)}
          >
            <Star size={11} /> {isAdopted ? '採用済' : '採用'}
          </button>
          <button
            type="button"
            className="small"
            title="この Take を元に FFmpeg で話速加工（非破壊の派生音声を作成）"
            onClick={() => onOpenSinglePostSpeedModal(t)}
          >
            <Gauge size={11} /> 音声加工
          </button>
          <button
            type="button"
            className="small"
            title="同じSeedで再生成"
            onClick={() => void onRetakeSameSeed(activeRow.assignment.id, t.id)}
          >
            同Seed
          </button>
          <button
            type="button"
            className="small icon-btn"
            title="この Take を参照音声アセットへ転用"
            aria-label="参照音声へ転用"
            onClick={() =>
              void onPromoteTakeToRef(
                t,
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
            title="ファイルパスをクリップボードへコピー"
            aria-label="ファイルパスをコピー"
            onClick={() => {
              void navigator.clipboard
                ?.writeText(t.file_path)
                .then(() => onNotify('ファイルパスをコピーしました。'))
                .catch(() => onNotify('クリップボードへのコピーに失敗しました。', true));
            }}
          >
            <Copy size={11} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            title="保存フォルダを開く"
            aria-label="保存フォルダを開く"
            onClick={() => void onOpenFolder(t.file_path)}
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
            派生音声（話速加工・元 Take 非破壊 / {takeVariants.length}件）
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
                  <span className="badge badge-info mono">加工 {v.post_speed?.toFixed(2)}x</span>
                  <span className="mono muted">{formatDurationMs(v.duration_ms)}</span>
                  {v.notes && (
                    <span className="muted" style={{ fontSize: 11 }}>
                      {v.notes}
                    </span>
                  )}
                  {isVarAdopted && <span className="badge badge-adopted">★ 採用中</span>}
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
                    {isVarPlaying ? '停止' : '試聴'}
                  </button>
                  <button
                    type="button"
                    className={`small ${isVarAdopted ? 'adopted-action' : ''}`}
                    disabled={isVarAdopted}
                    onClick={() =>
                      void onAdoptVariant(activeRow.assignment.id, v.id, v.post_speed)
                    }
                  >
                    <Star size={10} /> {isVarAdopted ? '採用済' : '採用'}
                  </button>
                  <button
                    type="button"
                    className="small icon-btn"
                    title="派生音声の保存フォルダを開く（ファイルを選択）"
                    aria-label="派生音声の保存フォルダを開く"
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
          aria-label="品質確認状態"
          value={t.review_status}
          onChange={async (e) => {
            await api.updateTakeReview(t.id, { review_status: e.target.value });
            await loadDialogues(selectedProjectId);
            await loadInspector(activeRow.assignment.id);
          }}
        >
          <option value="unreviewed">未確認</option>
          <option value="adopted">採用</option>
          <option value="hold">保留</option>
          <option value="needs_retake">要リテイク</option>
          <option value="rejected">不採用</option>
        </select>

        <select
          aria-label="問題タグを追加"
          value=""
          disabled={updatingIssueTags}
          onChange={async (e) => {
            const tag = e.target.value;
            if (!tag) return;
            const next = t.issue_tags.includes(tag)
              ? t.issue_tags.filter((x) => x !== tag)
              : [...t.issue_tags, tag];
            await handleUpdateIssueTags(next);
          }}
        >
          <option value="">+ 問題タグ</option>
          {ISSUE_TAG_OPTIONS.map((tag) => (
            <option key={tag} value={tag}>
              {tag}
            </option>
          ))}
        </select>

        {t.issue_tags.map((tag) => (
          <button
            key={tag}
            type="button"
            className="badge badge-danger badge-removable"
            disabled={updatingIssueTags}
            title={`クリックで「${tag}」を削除`}
            aria-label={`問題タグ「${tag}」を削除`}
            onClick={() => {
              void handleUpdateIssueTags(t.issue_tags.filter((x) => x !== tag));
            }}
          >
            <span>{tag}</span>
            <X size={11} aria-hidden="true" />
          </button>
        ))}
      </div>

      <details className="studio-details subtle" style={{ marginTop: 7, marginBottom: 0 }}>
        <summary style={{ padding: '5px 8px', fontSize: 11.5 }}>
          <span>生成条件スナップショット</span>
          <span className="details-chevron" aria-hidden="true">
            <ChevronRight size={13} />
          </span>
        </summary>
        <div className="studio-details-body mono muted" style={{ padding: 8, fontSize: 11 }}>
          <div>モデル: {String(t.snapshot?.base_model ?? '-')}</div>
          <div>話者方式: {String(t.snapshot?.speaker_mode ?? '-')}</div>
          <div>LoRA: {String(t.snapshot?.lora_adapter ?? 'なし')}</div>
          <div>読み上げ文: {String(t.snapshot?.resolved_tts_text ?? '-')}</div>
          <div>Caption: {String(t.snapshot?.caption ?? 'なし')}</div>
          <div>ファイル: {t.file_path}</div>
        </div>
      </details>
    </div>
  );
}
