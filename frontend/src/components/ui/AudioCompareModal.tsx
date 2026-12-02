import { useEffect, useMemo, useRef, useState } from 'react';
import { AudioLines, Check, Pause, Play, Plus, Save, Star, Trash2 } from 'lucide-react';
import { api, audioStreamUrl, audioWaveformUrl } from '../../api/client';
import type { AudioTake, AudioVariant, Dialogue, DialogueAssignment } from '../../types/api';
import { ISSUE_TAG_OPTIONS, REVIEW_STATUS_META, formatDurationMs } from '../../utils/format';
import { ModalDialog } from './ModalDialog';
import { RubyText } from './RubyText';
import { WaveformScrubber } from './WaveformScrubber';

interface AudioCompareModalProps {
  open: boolean;
  dialogue: Dialogue | null;
  assignment: DialogueAssignment | null;
  takes: AudioTake[];
  variants: AudioVariant[];
  onClose: () => void;
  onChanged: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

interface CompareEntry {
  key: string;
  slotLabel: string;
  audioType: 'take' | 'variant';
  audioId: string;
  title: string;
  subtitle: string;
  durationMs: number;
  sampleRate: number;
  isAdopted: boolean;
  reviewStatus: 'unreviewed' | 'adopted' | 'rejected' | 'hold' | 'needs_retake';
  issueTags: string[];
  notes: string;
  seed: number | null;
  caption: string;
  speedLabel: string;
  processSummary: string;
  take?: AudioTake;
  variant?: AudioVariant;
}

const PLAYBACK_RATES = [0.85, 1.0, 1.15, 1.3];

function summarizeVariantParams(v: AudioVariant): string {
  const p = v.params ?? {};
  const parts: string[] = [];
  if (v.post_speed != null) parts.push(`話速 ${v.post_speed.toFixed(2)}x`);
  if (typeof p.gain_db === 'number') parts.push(`ゲイン ${p.gain_db >= 0 ? '+' : ''}${p.gain_db}dB`);
  if (typeof p.normalize_lufs === 'number') parts.push(`正規化 ${p.normalize_lufs}LUFS`);
  if (p.trim_silence) parts.push('無音トリム');
  if (typeof p.pad_start_ms === 'number' && p.pad_start_ms > 0) parts.push(`前余白 +${p.pad_start_ms}ms`);
  if (typeof p.pad_end_ms === 'number' && p.pad_end_ms > 0) parts.push(`後余白 +${p.pad_end_ms}ms`);
  if (typeof p.target_sample_rate === 'number') parts.push(`${Math.round(p.target_sample_rate / 1000)}kHz`);
  return parts.join(' / ') || v.variant_type;
}

export function AudioCompareModal({
  open,
  dialogue,
  assignment,
  takes,
  variants,
  onClose,
  onChanged,
  onNotify,
}: AudioCompareModalProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [activeSrc, setActiveSrc] = useState('');
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1.0);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({});
  const [customTagDraft, setCustomTagDraft] = useState<Record<string, string>>({});

  const entries = useMemo<CompareEntry[]>(() => {
    if (!assignment) return [];
    const list: CompareEntry[] = [];
    const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    let idx = 0;

    for (const t of takes) {
      const snap = t.snapshot ?? {};
      const isAdopted =
        (assignment.selected_audio_type ?? 'take') === 'take' &&
        assignment.selected_audio_id === t.id;
      const spd = typeof snap.speed === 'number' ? snap.speed : 1.0;
      list.push({
        key: `take:${t.id}`,
        slotLabel: letters[idx % letters.length] ?? String(idx + 1),
        audioType: 'take',
        audioId: t.id,
        title: `Take ${String(t.take_number).padStart(3, '0')}`,
        subtitle: `オリジナル生成音声`,
        durationMs: t.duration_ms,
        sampleRate: t.sample_rate,
        isAdopted,
        reviewStatus: t.review_status,
        issueTags: t.issue_tags ?? [],
        notes: t.notes ?? '',
        seed: t.used_seed,
        caption: typeof snap.caption === 'string' ? snap.caption : '',
        speedLabel: `${spd.toFixed(2)}x`,
        processSummary: '',
        take: t,
      });
      idx += 1;

      const tVars = variants.filter((v) => v.source_take_id === t.id);
      for (const v of tVars) {
        const isVarAdopted =
          assignment.selected_audio_type === 'variant' && assignment.selected_audio_id === v.id;
        list.push({
          key: `variant:${v.id}`,
          slotLabel: letters[idx % letters.length] ?? String(idx + 1),
          audioType: 'variant',
          audioId: v.id,
          title: `Take ${String(t.take_number).padStart(3, '0')} → V${String(v.variant_number).padStart(2, '0')}`,
          subtitle: '非破壊加工（AudioVariant）',
          durationMs: v.duration_ms,
          sampleRate: v.sample_rate,
          isAdopted: isVarAdopted,
          reviewStatus: v.review_status,
          issueTags: v.issue_tags ?? [],
          notes: v.notes ?? '',
          seed: t.used_seed,
          caption: typeof snap.caption === 'string' ? snap.caption : '',
          speedLabel: v.post_speed != null ? `加工 ${v.post_speed.toFixed(2)}x` : `${spd.toFixed(2)}x`,
          processSummary: summarizeVariantParams(v),
          variant: v,
        });
        idx += 1;
      }
    }
    return list;
  }, [assignment, takes, variants]);

  useEffect(() => {
    if (!open) {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      }
      setPlaying(false);
      setActiveKey(null);
      return;
    }
    const nextNotes: Record<string, string> = {};
    for (const e of entries) {
      nextNotes[e.key] = e.notes;
    }
    setNotesDraft(nextNotes);
  }, [open, entries]);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = playbackRate;
    }
  }, [playbackRate, activeSrc]);

  const handleTogglePlay = (entry: CompareEntry) => {
    const el = audioRef.current;
    if (!el) return;
    if (activeKey === entry.key) {
      if (el.paused) {
        void el.play().catch(() => {});
      } else {
        el.pause();
      }
      return;
    }
    const url = audioStreamUrl({ audioType: entry.audioType, audioId: entry.audioId });
    setActiveKey(entry.key);
    setActiveSrc(url);
    setCurrentTime(0);
    setDuration(entry.durationMs / 1000);
    window.setTimeout(() => {
      if (audioRef.current) {
        audioRef.current.currentTime = 0;
        audioRef.current.playbackRate = playbackRate;
        void audioRef.current.play().catch(() => {});
      }
    }, 20);
  };

  const handleSeek = (entry: CompareEntry, timeSec: number) => {
    const el = audioRef.current;
    if (activeKey !== entry.key) {
      const url = audioStreamUrl({ audioType: entry.audioType, audioId: entry.audioId });
      setActiveKey(entry.key);
      setActiveSrc(url);
      setCurrentTime(timeSec);
      setDuration(entry.durationMs / 1000);
      window.setTimeout(() => {
        if (audioRef.current) {
          audioRef.current.currentTime = timeSec;
          audioRef.current.playbackRate = playbackRate;
          void audioRef.current.play().catch(() => {});
        }
      }, 30);
      return;
    }
    if (el) {
      el.currentTime = timeSec;
      setCurrentTime(timeSec);
    }
  };

  const handleAdopt = async (entry: CompareEntry) => {
    if (!assignment) return;
    setBusyKey(entry.key);
    try {
      if (entry.audioType === 'take') {
        await api.adoptTake(assignment.id, entry.audioId);
      } else {
        await api.adoptVariant(assignment.id, entry.audioId);
      }
      await onChanged();
      onNotify(`${entry.title} を採用音声に確定しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusyKey(null);
    }
  };

  const handleUpdateReview = async (
    entry: CompareEntry,
    patch: { review_status?: string; issue_tags?: string[]; notes?: string },
  ) => {
    setBusyKey(entry.key);
    try {
      if (entry.audioType === 'take') {
        await api.updateTakeReview(entry.audioId, patch);
      } else {
        await api.updateVariantReview(entry.audioId, patch);
      }
      await onChanged();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusyKey(null);
    }
  };

  const handleToggleIssueTag = (entry: CompareEntry, tag: string) => {
    const exists = entry.issueTags.includes(tag);
    const next = exists
      ? entry.issueTags.filter((t) => t !== tag)
      : [...entry.issueTags, tag];
    void handleUpdateReview(entry, { issue_tags: next });
  };

  const handleAddCustomTag = (entry: CompareEntry) => {
    const raw = (customTagDraft[entry.key] ?? '').trim();
    if (!raw) return;
    const tag = raw.startsWith('その他:') ? raw : `その他: ${raw}`;
    if (!entry.issueTags.includes(tag)) {
      void handleUpdateReview(entry, { issue_tags: [...entry.issueTags, tag] });
    }
    setCustomTagDraft((prev) => ({ ...prev, [entry.key]: '' }));
  };

  const handleDeleteVariant = async (entry: CompareEntry) => {
    if (entry.audioType !== 'variant') return;
    if (!window.confirm(`${entry.title} を削除しますか？（元の Take は保持されます）`)) return;
    setBusyKey(entry.key);
    try {
      await api.deleteVariant(entry.audioId, true);
      await onChanged();
      onNotify(`${entry.title} を削除しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={`音声候補の並列比較・品質評価（${assignment?.character_name ?? ''} / ${entries.length}件）`}
      onClose={onClose}
      maxWidth={1020}
      maxHeight="92vh"
      footer={
        <div className="row" style={{ justifyContent: 'space-between', width: '100%' }}>
          <div className="row" style={{ gap: 8 }}>
            <span className="muted" style={{ fontSize: 12 }}>
              比較試聴速度（非破壊）:
            </span>
            <div className="speed-pills">
              {PLAYBACK_RATES.map((r) => (
                <button
                  key={r}
                  type="button"
                  className={`speed-pill ${Math.abs(playbackRate - r) < 1e-4 ? 'active' : ''}`}
                  onClick={() => setPlaybackRate(r)}
                >
                  {r === 1 ? '1.0x' : `${r}x`}
                </button>
              ))}
            </div>
          </div>
          <button type="button" onClick={onClose}>
            閉じる
          </button>
        </div>
      }
    >
      <audio
        ref={audioRef}
        src={activeSrc || undefined}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || duration)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        style={{ display: 'none' }}
      />

      {dialogue && assignment && (
        <div className="col" style={{ gap: 10 }}>
          <div className="card-subtle" style={{ padding: '8px 12px' }}>
            <div className="row" style={{ gap: 8, marginBottom: 4 }}>
              <AudioLines size={14} />
              <strong style={{ fontSize: 12.5 }}>{assignment.character_name}</strong>
              <span className="mono muted" style={{ fontSize: 11.5 }}>
                {dialogue.external_id || '(IDなし)'}
              </span>
            </div>
            <div style={{ fontSize: 13 }}>
              <RubyText text={dialogue.text} />
            </div>
          </div>

          {entries.length === 0 ? (
            <div className="empty-state" style={{ padding: 32 }}>
              <span className="muted">比較対象の音声がありません。先に音声を生成してください。</span>
            </div>
          ) : (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(430px, 1fr))',
                gap: 10,
              }}
            >
              {entries.map((entry) => {
                const isCurrent = activeKey === entry.key;
                const isCardPlaying = isCurrent && playing;
                const rev = REVIEW_STATUS_META[entry.reviewStatus] ?? {
                  label: entry.reviewStatus,
                  badgeClass: 'badge-muted',
                };
                const cardDurSec = isCurrent && duration > 0 ? duration : entry.durationMs / 1000;
                const cardTimeSec = isCurrent ? currentTime : 0;
                const customTags = entry.issueTags.filter(
                  (tg) => !(ISSUE_TAG_OPTIONS as readonly string[]).includes(tg),
                );
                return (
                  <div
                    key={entry.key}
                    className={`take-item ${entry.isAdopted ? 'adopted' : ''} ${isCurrent ? 'playing' : ''}`}
                    style={{ display: 'grid', gap: 8, padding: 10 }}
                  >
                    {/* Header Row */}
                    <div className="row" style={{ justifyContent: 'space-between', gap: 6 }}>
                      <div className="row-wrap" style={{ gap: 6 }}>
                        <span className="badge badge-info mono" style={{ fontWeight: 700 }}>
                          {entry.slotLabel}
                        </span>
                        <strong className="mono" style={{ fontSize: 13 }}>
                          {entry.title}
                        </strong>
                        <span className={`badge ${rev.badgeClass}`}>{rev.label}</span>
                        {entry.isAdopted && (
                          <span className="badge badge-adopted">
                            <Star size={10} /> 採用中
                          </span>
                        )}
                      </div>
                      <div className="row" style={{ gap: 4 }}>
                        <button
                          type="button"
                          className={`small ${entry.isAdopted ? 'adopted-action' : 'primary'}`}
                          disabled={entry.isAdopted || busyKey === entry.key}
                          onClick={() => void handleAdopt(entry)}
                        >
                          <Star size={11} /> {entry.isAdopted ? '採用済' : '採用'}
                        </button>
                        {entry.audioType === 'variant' && (
                          <button
                            type="button"
                            className="small icon-btn danger"
                            title="派生音声を削除（元 Take は保持）"
                            disabled={busyKey === entry.key}
                            onClick={() => void handleDeleteVariant(entry)}
                          >
                            <Trash2 size={11} />
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Waveform & Play Row */}
                    <div className="row" style={{ gap: 8, alignItems: 'center' }}>
                      <button
                        type="button"
                        className={`small icon-btn ${isCardPlaying ? 'primary' : ''}`}
                        aria-label={isCardPlaying ? `${entry.title}を一時停止` : `${entry.title}を再生`}
                        onClick={() => handleTogglePlay(entry)}
                      >
                        {isCardPlaying ? <Pause size={13} /> : <Play size={13} />}
                      </button>
                      <WaveformScrubber
                        waveformUrl={audioWaveformUrl(
                          { audioType: entry.audioType, audioId: entry.audioId },
                          120,
                        )}
                        currentTime={cardTimeSec}
                        duration={cardDurSec}
                        height={32}
                        onSeek={(sec) => handleSeek(entry, sec)}
                      />
                      <span className="mono muted" style={{ fontSize: 11, flexShrink: 0 }}>
                        {formatDurationMs(entry.durationMs)}
                      </span>
                    </div>

                    {/* Parameter Diff Summary */}
                    <div className="row-wrap" style={{ gap: 6, fontSize: 11 }}>
                      <span className="badge badge-muted mono">seed:{entry.seed ?? '-'}</span>
                      <span className="badge badge-muted mono">{entry.speedLabel}</span>
                      <span className="badge badge-muted mono">
                        {Math.round(entry.sampleRate / 1000)}kHz
                      </span>
                      {entry.processSummary && (
                        <span className="badge badge-info">{entry.processSummary}</span>
                      )}
                      {entry.caption && (
                        <span className="muted" style={{ fontSize: 11 }}>
                          Caption: {entry.caption}
                        </span>
                      )}
                    </div>

                    {/* Quality Review Status + Issue Tags */}
                    <div className="row-wrap" style={{ gap: 6, alignItems: 'center' }}>
                      <select
                        aria-label={`${entry.title}の評価ステータス`}
                        value={entry.reviewStatus}
                        disabled={busyKey === entry.key}
                        onChange={(e) =>
                          void handleUpdateReview(entry, { review_status: e.target.value })
                        }
                        style={{ fontSize: 11.5 }}
                      >
                        <option value="unreviewed">未確認</option>
                        <option value="adopted">採用</option>
                        <option value="hold">保留</option>
                        <option value="needs_retake">要リテイク</option>
                        <option value="rejected">不採用</option>
                      </select>

                      <div className="row-wrap" style={{ gap: 4 }}>
                        {ISSUE_TAG_OPTIONS.map((tag) => {
                          const on = entry.issueTags.includes(tag);
                          return (
                            <button
                              key={tag}
                              type="button"
                              className={`speed-pill ${on ? 'active' : ''}`}
                              style={{ fontSize: 10.5, padding: '2px 6px' }}
                              disabled={busyKey === entry.key}
                              onClick={() => handleToggleIssueTag(entry, tag)}
                            >
                              {on && <Check size={9} style={{ marginRight: 2 }} />}
                              {tag}
                            </button>
                          );
                        })}
                        {customTags.map((tg) => (
                          <button
                            key={tg}
                            type="button"
                            className="speed-pill active"
                            style={{ fontSize: 10.5, padding: '2px 6px' }}
                            title="クリックで削除"
                            onClick={() => handleToggleIssueTag(entry, tg)}
                          >
                            {tg} ×
                          </button>
                        ))}
                      </div>
                    </div>

                    {/* Custom Tag & Notes Row */}
                    <div className="row" style={{ gap: 6 }}>
                      <input
                        type="text"
                        value={customTagDraft[entry.key] ?? ''}
                        onChange={(e) =>
                          setCustomTagDraft((prev) => ({ ...prev, [entry.key]: e.target.value }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            handleAddCustomTag(entry);
                          }
                        }}
                        placeholder="その他タグ追加…"
                        style={{ width: 135, fontSize: 11.5 }}
                      />
                      <button
                        type="button"
                        className="small icon-btn"
                        title="カスタム問題タグを追加"
                        onClick={() => handleAddCustomTag(entry)}
                      >
                        <Plus size={11} />
                      </button>
                      <input
                        type="text"
                        value={notesDraft[entry.key] ?? ''}
                        onChange={(e) =>
                          setNotesDraft((prev) => ({ ...prev, [entry.key]: e.target.value }))
                        }
                        placeholder="評価メモ…"
                        style={{ flex: 1, fontSize: 11.5 }}
                      />
                      <button
                        type="button"
                        className="small"
                        disabled={
                          busyKey === entry.key || (notesDraft[entry.key] ?? '') === entry.notes
                        }
                        onClick={() =>
                          void handleUpdateReview(entry, {
                            notes: (notesDraft[entry.key] ?? '').trim(),
                          })
                        }
                      >
                        <Save size={11} /> 保存
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </ModalDialog>
  );
}
