import { useCallback, useEffect, useRef, useState } from 'react';
import { Check, Link2, Pause, Play, Search, Star } from 'lucide-react';
import { api, audioAssetUrl, audioStreamUrl } from '../../api/client';
import { useLatestSearch } from '../../hooks/useLatestSearch';
import { useI18n } from '../../i18n';
import type { AudioAsset, Dialogue, DialogueAssignment, ReuseCandidateItem } from '../../types/api';
import { formatDurationMs } from '../../utils/format';
import { ModalDialog } from './ModalDialog';
import { RubyText } from './RubyText';

interface AudioReuseModalProps {
  open: boolean;
  dialogue: Dialogue | null;
  assignment: DialogueAssignment | null;
  onClose: () => void;
  onReused: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function AudioReuseModal({
  open,
  dialogue,
  assignment,
  onClose,
  onReused,
  onNotify,
}: AudioReuseModalProps) {
  const { locale, t } = useI18n();
  const [sourceTab, setSourceTab] = useState<'generated' | 'assets'>('generated');
  const [query, setQuery] = useState('');
  const [sameCharOnly, setSameCharOnly] = useState(true);
  const [adoptedOnly, setAdoptedOnly] = useState(true);
  const [notes, setNotes] = useState('');
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<ReuseCandidateItem[]>([]);
  const [assets, setAssets] = useState<AudioAsset[]>([]);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const [playingUrl, setPlayingUrl] = useState('');

  const stopAudio = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    setPlayingKey(null);
  }, []);

  const togglePlay = (key: string, url: string) => {
    const el = audioRef.current;
    if (!el) return;
    if (playingKey === key && !el.paused) {
      el.pause();
      setPlayingKey(null);
      return;
    }
    setPlayingUrl(url);
    setPlayingKey(key);
    window.setTimeout(() => {
      if (audioRef.current) {
        audioRef.current.currentTime = 0;
        void audioRef.current.play().catch(() => setPlayingKey(null));
      }
    }, 15);
  };

  const assignmentId = assignment?.id;
  const characterId = assignment?.character_id;
  const searchSources = useCallback(async (search: string, signal: AbortSignal) => {
    if (assignmentId === undefined) return { candidates: [] as ReuseCandidateItem[] };
    const q = search.trim() || undefined;
    if (sourceTab === 'generated') {
      const result = await api.findReuseCandidates(assignmentId, {
        q,
        same_character_only: sameCharOnly,
        adopted_only: adoptedOnly,
        limit: 60,
      }, { signal });
      return { candidates: result.candidates } as const;
    }
    const list = await api.listAudioAssets({
      q,
      character_id: sameCharOnly ? characterId : null,
    }, { signal });
    return { assets: list.filter((asset) => asset.file_exists) } as const;
  }, [assignmentId, characterId, sourceTab, sameCharOnly, adoptedOnly]);
  const applySources = useCallback((result: Awaited<ReturnType<typeof searchSources>>) => {
    if (result.candidates) setCandidates(result.candidates);
    else setAssets(result.assets);
  }, []);
  const { loading } = useLatestSearch(
    open && assignmentId !== undefined, query, searchSources, applySources, onNotify,
  );

  useEffect(() => {
    if (open) setNotes('');
    else stopAudio();
  }, [open, assignmentId, stopAudio]);

  const handleConfirmReuse = async (sourceType: 'take' | 'variant' | 'asset', sourceId: string) => {
    if (!assignment) return;
    setApplyingId(`${sourceType}:${sourceId}`);
    try {
      await api.applyAudioReuse(assignment.id, {
        source_type: sourceType,
        source_id: sourceId,
        notes: notes.trim(),
      });
      stopAudio();
      await onReused();
      onNotify(t('modal.reuse.reusedNotify'));
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setApplyingId(null);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('modal.reuse.title')}
      onClose={() => {
        stopAudio();
        onClose();
      }}
      maxWidth={840}
    >
      <audio
        ref={audioRef}
        src={playingUrl || undefined}
        onEnded={() => setPlayingKey(null)}
        onError={() => setPlayingKey(null)}
        style={{ display: 'none' }}
      />
      {dialogue && assignment && (
        <div className="col" style={{ gap: 10 }}>
          <div
            style={{
              padding: '8px 12px',
              borderRadius: 8,
              background: 'var(--bg-subtle)',
              fontSize: 12.5,
            }}
          >
            <div className="row" style={{ gap: 8, marginBottom: 3 }}>
              <span className="badge">{assignment.character_name}</span>
              <span className="mono muted">{dialogue.external_id || t('modal.reuse.noId')}</span>
              <span className="muted" style={{ fontSize: 11.5 }}>
                {t('modal.reuse.manualNotice')}
              </span>
            </div>
            <div>
              <RubyText text={dialogue.text} />
            </div>
          </div>

          <div className="row" style={{ gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <div className="segmented-control">
              <button
                type="button"
                className={`seg-btn ${sourceTab === 'generated' ? 'active' : ''}`}
                onClick={() => {
                  stopAudio();
                  setSourceTab('generated');
                }}
              >
                {t('modal.reuse.tabGenerated')}
              </button>
              <button
                type="button"
                className={`seg-btn ${sourceTab === 'assets' ? 'active' : ''}`}
                onClick={() => {
                  stopAudio();
                  setSourceTab('assets');
                }}
              >
                {t('modal.reuse.tabAssets')}
              </button>
            </div>

            <div className="row" style={{ gap: 4, flex: '1 1 200px' }}>
              <Search size={13} className="muted" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('modal.reuse.searchPlaceholder')}
                style={{ width: '100%' }}
              />
            </div>

            <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={sameCharOnly}
                onChange={(e) => setSameCharOnly(e.target.checked)}
              />
              {t('modal.reuse.sameCharOnly')}
            </label>
            {sourceTab === 'generated' && (
              <label className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={adoptedOnly}
                  onChange={(e) => setAdoptedOnly(e.target.checked)}
                />
                {t('modal.reuse.adoptedOnly')}
              </label>
            )}
          </div>

          <div style={{ maxHeight: 380, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 8 }}>
            {loading ? (
              <div className="empty-state" style={{ padding: 28 }}>
                <span className="muted">{t('modal.reuse.searching')}</span>
              </div>
            ) : sourceTab === 'generated' ? (
              candidates.length === 0 ? (
                <div className="empty-state" style={{ padding: 28 }}>
                  <span className="muted">{t('modal.reuse.emptyGenerated')}</span>
                </div>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 42 }}>{t('modal.reuse.colAudition')}</th>
                      <th style={{ width: 145 }}>{t('modal.reuse.colMatchSource')}</th>
                      <th>{t('modal.reuse.colTextCaption')}</th>
                      <th style={{ width: 88 }}>{t('modal.reuse.colDurationSpeed')}</th>
                      <th style={{ width: 135 }}>{t('modal.reuse.colAction')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {candidates.map((c) => {
                      const isPlaying = playingKey === c.item_key;
                      const url = audioStreamUrl({ audioType: c.audio_type, audioId: c.audio_id });
                      const busy = applyingId === `${c.audio_type}:${c.audio_id}`;
                      return (
                        <tr key={c.item_key}>
                          <td>
                            <button
                              type="button"
                              className={`small icon-btn ${isPlaying ? 'primary' : ''}`}
                              onClick={() => togglePlay(c.item_key, url)}
                              title={t('modal.reuse.auditionTitle')}
                            >
                              {isPlaying ? <Pause size={12} /> : <Play size={12} />}
                            </button>
                          </td>
                          <td>
                            <div className="col" style={{ gap: 3 }}>
                              <span
                                className={
                                  c.match_score >= 100 ? 'badge badge-adopted' : 'badge'
                                }
                                style={{ width: 'fit-content' }}
                              >
                                {c.match_reason}
                              </span>
                              <span style={{ fontSize: 11.5 }}>{c.project_name}</span>
                              <span className="muted" style={{ fontSize: 10.5 }}>
                                {c.character_name} ·{' '}
                                {c.audio_type === 'variant'
                                  ? c.post_speed
                                    ? t('modal.reuse.variantWithSpeed', {
                                        speed: c.post_speed.toFixed(2),
                                      })
                                    : t('modal.reuse.variant')
                                  : `Take #${c.take_number}`}
                                {c.is_adopted && (
                                  <>
                                    {' '}
                                    <Star size={10} style={{ verticalAlign: 'middle' }} />
                                  </>
                                )}
                              </span>
                            </div>
                          </td>
                          <td>
                            <div style={{ fontSize: 12.5 }}>
                              <RubyText text={c.text} />
                            </div>
                            {c.caption && (
                              <div className="muted" style={{ fontSize: 11 }}>
                                Caption: {c.caption}
                              </div>
                            )}
                          </td>
                          <td className="mono" style={{ fontSize: 11.5 }}>
                            <div>{formatDurationMs(c.duration_ms, locale)}</div>
                            <div className="muted">{c.speed.toFixed(2)}x</div>
                          </td>
                          <td>
                            <button
                              type="button"
                              className="small primary"
                              disabled={applyingId !== null}
                              onClick={() => void handleConfirmReuse(c.audio_type, c.audio_id)}
                            >
                              <Check size={12} />{' '}
                              {busy ? t('modal.reuse.applying') : t('modal.reuse.reuseAdoptBtn')}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )
            ) : assets.length === 0 ? (
              <div className="empty-state" style={{ padding: 28 }}>
                <span className="muted">{t('modal.reuse.emptyAssets')}</span>
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 42 }}>{t('modal.reuse.colAudition')}</th>
                    <th>{t('modal.reuse.colFileContent')}</th>
                    <th style={{ width: 90 }}>{t('modal.reuse.colDuration')}</th>
                    <th style={{ width: 135 }}>{t('modal.reuse.colAction')}</th>
                  </tr>
                </thead>
                <tbody>
                  {assets.map((a) => {
                    const key = `asset:${a.id}`;
                    const isPlaying = playingKey === key;
                    const busy = applyingId === key;
                    return (
                      <tr key={a.id}>
                        <td>
                          <button
                            type="button"
                            className={`small icon-btn ${isPlaying ? 'primary' : ''}`}
                            onClick={() => togglePlay(key, audioAssetUrl(a.id))}
                            title={t('modal.reuse.auditionTitle')}
                          >
                            {isPlaying ? <Pause size={12} /> : <Play size={12} />}
                          </button>
                        </td>
                        <td>
                          <div style={{ fontSize: 12.5, fontWeight: 500 }}>{a.filename}</div>
                          <div className="muted" style={{ fontSize: 11 }}>
                            {a.content_text || a.notes || a.file_path}
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          {a.duration_ms != null ? formatDurationMs(a.duration_ms, locale) : '—'}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="small primary"
                            disabled={applyingId !== null}
                            onClick={() => void handleConfirmReuse('asset', a.id)}
                          >
                            <Link2 size={12} />{' '}
                            {busy ? t('modal.reuse.applying') : t('modal.reuse.reuseAdoptBtn')}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>

          <div className="row" style={{ gap: 8, alignItems: 'center' }}>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder={t('modal.reuse.notesPlaceholder')}
              style={{ flex: 1 }}
            />
            <button
              type="button"
              onClick={() => {
                stopAudio();
                onClose();
              }}
            >
              {t('common.close')}
            </button>
          </div>
        </div>
      )}
    </ModalDialog>
  );
}
