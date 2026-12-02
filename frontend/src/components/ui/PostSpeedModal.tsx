import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { ChevronDown, ChevronRight, Gauge, RotateCcw, Sliders, Star, Trash2, Wand2 } from 'lucide-react';
import { api, audioWaveformUrl, takeAudioUrl, variantAudioUrl } from '../../api/client';
import { useI18n, type I18nContextValue } from '../../i18n';
import type { AudioProcessOptions, AudioTake, AudioVariant } from '../../types/api';
import { formatDurationMs } from '../../utils/format';
import { ModalDialog } from './ModalDialog';
import { StudioAudioPlayer } from './StudioAudioPlayer';

interface PostSpeedModalProps {
  open: boolean;
  mode: 'single' | 'batch';
  projectId: string | null;
  dcId: string | null;
  sourceTake: AudioTake | null;
  existingVariants: AudioVariant[];
  adoptedAudioType: string | null;
  adoptedAudioId: string | null;
  batchDcIds: string[];
  characterName?: string;
  dialoguePreview?: string;
  ffmpegAvailable: boolean;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

const SPEED_PRESETS = [0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2, 1.35];

function describeVariant(v: AudioVariant, t: I18nContextValue['t']): string {
  const parts: string[] = [];
  if (v.post_speed != null) parts.push(`${v.post_speed.toFixed(2)}x`);
  const p = v.params ?? {};
  if (typeof p.gain_db === 'number') parts.push(`${p.gain_db >= 0 ? '+' : ''}${p.gain_db}dB`);
  if (typeof p.normalize_lufs === 'number') parts.push(`${p.normalize_lufs}LUFS`);
  if (p.trim_silence) parts.push(t('modal.postSpeed.descTrimSilence'));
  if ((typeof p.pad_start_ms === 'number' && p.pad_start_ms > 0) || (typeof p.pad_end_ms === 'number' && p.pad_end_ms > 0)) {
    parts.push(
      t('modal.postSpeed.descPadding', {
        start: typeof p.pad_start_ms === 'number' ? p.pad_start_ms : 0,
        end: typeof p.pad_end_ms === 'number' ? p.pad_end_ms : 0,
      }),
    );
  }
  if (typeof p.target_sample_rate === 'number') {
    parts.push(`${Math.round(p.target_sample_rate / 1000)}kHz`);
  }
  return parts.join(' · ') || v.variant_type;
}

export function PostSpeedModal({
  open,
  mode,
  projectId,
  dcId,
  sourceTake,
  existingVariants,
  adoptedAudioType,
  adoptedAudioId,
  batchDcIds,
  characterName,
  dialoguePreview,
  ffmpegAvailable,
  onClose,
  onChanged,
  onNotify,
}: PostSpeedModalProps) {
  const { locale, t } = useI18n();
  const [speedInput, setSpeedInput] = useState('1.15');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [volumeMode, setVolumeMode] = useState<'none' | 'gain' | 'loudnorm'>('none');
  const [gainDbInput, setGainDbInput] = useState('0');
  const [lufsInput, setLufsInput] = useState('-16');
  const [trimSilence, setTrimSilence] = useState(false);
  const [trimThresholdDb, setTrimThresholdDb] = useState('-45');
  const [padStartMs, setPadStartMs] = useState('0');
  const [padEndMs, setPadEndMs] = useState('0');
  const [targetSampleRate, setTargetSampleRate] = useState<string>('');

  const [notes, setNotes] = useState('');
  const [adoptAfter, setAdoptAfter] = useState(true);
  const [sourceMode, setSourceMode] = useState<'adopted_or_latest' | 'latest_only'>(
    'adopted_or_latest',
  );
  const [busy, setBusy] = useState(false);
  const [activeCompareVariant, setActiveCompareVariant] = useState<AudioVariant | null>(null);
  const [batchResult, setBatchResult] = useState<{
    created_count: number;
    skipped_count: number;
    failed_count: number;
    warnings: string[];
  } | null>(null);

  const takeVariants = useMemo(
    () =>
      sourceTake
        ? existingVariants.filter((v) => v.source_take_id === sourceTake.id)
        : [],
    [existingVariants, sourceTake],
  );

  useEffect(() => {
    if (open) {
      setBatchResult(null);
      setNotes('');
      setAdoptAfter(true);
      setVolumeMode('none');
      setGainDbInput('0');
      setLufsInput('-16');
      setTrimSilence(false);
      setTrimThresholdDb('-45');
      setPadStartMs('0');
      setPadEndMs('0');
      setTargetSampleRate('');
      if (mode === 'single' && takeVariants.length > 0) {
        const adoptedVar =
          adoptedAudioType === 'variant'
            ? takeVariants.find((v) => v.id === adoptedAudioId) ?? takeVariants[0]
            : takeVariants[0];
        setActiveCompareVariant(adoptedVar);
        if (adoptedVar.post_speed) {
          setSpeedInput(String(adoptedVar.post_speed));
        } else {
          setSpeedInput('1.00');
        }
      } else {
        setActiveCompareVariant(null);
        setSpeedInput('1.15');
      }
    }
  }, [open, mode, sourceTake?.id]);

  const numericSpeed = useMemo(() => {
    const n = Number(speedInput);
    if (!Number.isFinite(n)) return 1.0;
    return n;
  }, [speedInput]);

  const speedActive = numericSpeed >= 0.25 && numericSpeed <= 4.0 && Math.abs(numericSpeed - 1.0) >= 1e-4;
  const isSpeedInRange = numericSpeed >= 0.25 && numericSpeed <= 4.0;
  const isExtreme = speedActive && (numericSpeed < 0.6 || numericSpeed > 1.8);

  const gainVal = volumeMode === 'gain' ? Number(gainDbInput) : null;
  const lufsVal = volumeMode === 'loudnorm' ? Number(lufsInput) : null;
  const padStartVal = Math.max(0, Math.round(Number(padStartMs) || 0));
  const padEndVal = Math.max(0, Math.round(Number(padEndMs) || 0));
  const srVal = targetSampleRate ? Number(targetSampleRate) : null;

  const hasExtraOps =
    (volumeMode === 'gain' && gainVal != null && Number.isFinite(gainVal) && Math.abs(gainVal) >= 0.05) ||
    (volumeMode === 'loudnorm' && lufsVal != null && Number.isFinite(lufsVal)) ||
    trimSilence ||
    padStartVal > 0 ||
    padEndVal > 0 ||
    srVal != null;

  const canRun = isSpeedInRange && (speedActive || hasExtraOps);

  const buildProcessBody = (): AudioProcessOptions => ({
    post_speed: speedActive ? numericSpeed : null,
    gain_db: volumeMode === 'gain' && gainVal != null && Math.abs(gainVal) >= 0.05 ? gainVal : null,
    normalize_lufs: volumeMode === 'loudnorm' && lufsVal != null ? lufsVal : null,
    trim_silence: trimSilence,
    trim_threshold_db: Number(trimThresholdDb) || -45.0,
    pad_start_ms: padStartVal,
    pad_end_ms: padEndVal,
    target_sample_rate: srVal,
    notes: notes.trim(),
    adopt_after: adoptAfter,
  });

  const expectedMs = useMemo(() => {
    if (!sourceTake || sourceTake.duration_ms <= 0 || numericSpeed <= 0) return null;
    return Math.max(1, Math.round(sourceTake.duration_ms / numericSpeed)) + padStartVal + padEndVal;
  }, [sourceTake, numericSpeed, padStartVal, padEndVal]);

  const sliderStyle = {
    '--attr-min': 0.5,
    '--attr-max': 2.0,
    '--control-value': Math.min(2.0, Math.max(0.5, numericSpeed)),
  } as CSSProperties;

  const handleRunSingle = async () => {
    if (!sourceTake || !canRun) return;
    setBusy(true);
    try {
      const res = await api.createProcessedVariant(sourceTake.id, buildProcessBody());
      setActiveCompareVariant(res.variant);
      await onChanged();
      const warnSuffix =
        res.warnings.length > 0 ? t('modal.postSpeed.warnSuffix', { warning: res.warnings[0] }) : '';
      onNotify(
        t('modal.postSpeed.singleCreatedNotify', {
          desc: describeVariant(res.variant, t),
          srcDur: formatDurationMs(res.source_duration_ms, locale),
          outDur: formatDurationMs(res.variant.duration_ms, locale),
          adopted: res.adopted ? t('modal.postSpeed.adoptedSuffix') : '',
          warn: warnSuffix,
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleRunBatch = async () => {
    if (!projectId || batchDcIds.length === 0 || !canRun) return;
    setBusy(true);
    try {
      const res = await api.batchCreateProcessedVariants(projectId, {
        ...buildProcessBody(),
        dialogue_character_ids: batchDcIds,
        source_mode: sourceMode,
      });
      setBatchResult({
        created_count: res.created_count,
        skipped_count: res.skipped_count,
        failed_count: res.failed_count,
        warnings: res.warnings,
      });
      await onChanged();
      onNotify(
        t('modal.postSpeed.batchDoneNotify', {
          created: res.created_count,
          skipped: res.skipped_count,
          failed: res.failed_count,
        }),
        res.failed_count > 0,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleAdoptVariant = async (variant: AudioVariant) => {
    if (!dcId) return;
    setBusy(true);
    try {
      await api.adoptVariant(dcId, variant.id);
      await onChanged();
      onNotify(
        t('modal.postSpeed.adoptedVariantNotify', { desc: describeVariant(variant, t) }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleRevertToOriginalTake = async () => {
    if (!dcId || !sourceTake) return;
    setBusy(true);
    try {
      await api.adoptTake(dcId, sourceTake.id);
      await onChanged();
      onNotify(
        t('modal.postSpeed.revertedNotify', {
          takeNum: String(sourceTake.take_number).padStart(3, '0'),
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteVariant = async (variant: AudioVariant) => {
    if (
      !window.confirm(
        t('modal.postSpeed.deleteVariantConfirm', { desc: describeVariant(variant, t) }),
      )
    ) {
      return;
    }
    setBusy(true);
    try {
      const res = await api.deleteVariant(variant.id, true);
      if (activeCompareVariant?.id === variant.id) {
        setActiveCompareVariant(null);
      }
      await onChanged();
      onNotify(
        res.reverted_to_take_id
          ? t('modal.postSpeed.deletedRevertedNotify')
          : t('modal.postSpeed.deletedNotify'),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const title =
    mode === 'batch'
      ? t('modal.postSpeed.titleBatch', { count: batchDcIds.length })
      : t('modal.postSpeed.titleSingle', {
          character: characterName ?? '',
          takeNum: String(sourceTake?.take_number ?? 1).padStart(3, '0'),
        });

  return (
    <ModalDialog
      open={open}
      title={title}
      onClose={onClose}
      maxWidth={900}
      maxHeight="92vh"
      footer={
        <>
          <button type="button" onClick={onClose} disabled={busy}>
            {t('common.close')}
          </button>
          {mode === 'single' ? (
            <button
              type="button"
              className="primary"
              disabled={busy || !ffmpegAvailable || !canRun || !sourceTake}
              onClick={() => void handleRunSingle()}
            >
              <Wand2 size={13} />{' '}
              {busy ? t('modal.postSpeed.processingSingle') : t('modal.postSpeed.createVariantBtn')}
            </button>
          ) : (
            <button
              type="button"
              className="primary"
              disabled={busy || !ffmpegAvailable || !canRun || batchDcIds.length === 0}
              onClick={() => void handleRunBatch()}
            >
              <Wand2 size={13} />{' '}
              {busy
                ? t('modal.postSpeed.processingBatch')
                : t('modal.postSpeed.runBatchBtn', { count: batchDcIds.length })}
            </button>
          )}
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        {!ffmpegAvailable && (
          <div className="callout-danger" role="alert">
            {t('modal.postSpeed.ffmpegMissingPrefix')}
            <code>ffmpeg</code>
            {t('modal.postSpeed.ffmpegMissingSuffix')}
          </div>
        )}

        <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
          <div>
            <strong>{t('modal.postSpeed.infoStrong')}</strong>
            {t('modal.postSpeed.infoDesc')}
          </div>
          {mode === 'single' && dialoguePreview && (
            <div className="muted" style={{ marginTop: 4 }}>
              {t('modal.postSpeed.targetDialogue', { text: dialoguePreview })}
            </div>
          )}
        </div>

        {/* Speed controls */}
        <div className="form-grid">
          <span className="form-label">{t('modal.postSpeed.speedLabel')}</span>
          <div style={{ minWidth: 0 }}>
            <div className="row" style={{ gap: 8 }}>
              <input
                type="range"
                className="studio-range"
                min="0.5"
                max="2.0"
                step="0.05"
                value={Math.min(2.0, Math.max(0.5, numericSpeed))}
                style={sliderStyle}
                onChange={(e) => setSpeedInput(e.target.value)}
              />
              <input
                type="number"
                aria-label={t('modal.postSpeed.speedLabel')}
                step="0.05"
                min="0.25"
                max="4.0"
                style={{ width: 72 }}
                value={speedInput}
                onChange={(e) => setSpeedInput(e.target.value)}
              />
              <span className="mono muted">x</span>
              <button
                type="button"
                className="small"
                title={t('modal.postSpeed.resetSpeedTitle')}
                onClick={() => setSpeedInput('1.00')}
              >
                <RotateCcw size={11} /> 1.00x
              </button>
            </div>
            <div className="speed-pills" style={{ marginTop: 6 }}>
              {SPEED_PRESETS.map((sp) => (
                <button
                  key={sp}
                  type="button"
                  className={`speed-pill ${Math.abs(numericSpeed - sp) < 1e-4 ? 'active' : ''}`}
                  onClick={() => setSpeedInput(sp.toFixed(2))}
                >
                  {sp.toFixed(2)}x
                </button>
              ))}
            </div>
            {!speedActive && !hasExtraOps && (
              <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>
                {t('modal.postSpeed.noopHint')}
              </div>
            )}
            {isExtreme && (
              <div className="badge badge-warn" style={{ display: 'inline-block', marginTop: 6 }}>
                {t('modal.postSpeed.extremeWarn')}
              </div>
            )}
          </div>
        </div>

        {/* Collapsible Additional Audio Processing Options (Phase 4C) */}
        <div className="card-subtle" style={{ padding: '8px 10px' }}>
          <button
            type="button"
            className="small ghost"
            style={{ width: '100%', justifyContent: 'space-between', padding: '2px 0' }}
            onClick={() => setShowAdvanced((s) => !s)}
          >
            <span className="row" style={{ gap: 6, fontWeight: 600 }}>
              <Sliders size={13} /> {t('modal.postSpeed.advancedToggle')}
              {hasExtraOps && (
                <span className="badge badge-info">{t('modal.postSpeed.advancedActiveBadge')}</span>
              )}
            </span>
            {showAdvanced ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>

          {showAdvanced && (
            <div className="form-grid" style={{ marginTop: 10, gap: 8 }}>
              <span className="form-label">{t('modal.postSpeed.volumeLabel')}</span>
              <div className="row-wrap" style={{ gap: 8 }}>
                <select
                  aria-label={t('modal.postSpeed.volumeModeAria')}
                  value={volumeMode}
                  onChange={(e) => setVolumeMode(e.target.value as 'none' | 'gain' | 'loudnorm')}
                >
                  <option value="none">{t('modal.postSpeed.volumeNone')}</option>
                  <option value="gain">{t('modal.postSpeed.volumeGain')}</option>
                  <option value="loudnorm">{t('modal.postSpeed.volumeLoudnorm')}</option>
                </select>
                {volumeMode === 'gain' && (
                  <label className="row" style={{ gap: 4, fontSize: 12 }}>
                    <input
                      type="number"
                      step="0.5"
                      min="-24"
                      max="24"
                      style={{ width: 76 }}
                      value={gainDbInput}
                      onChange={(e) => setGainDbInput(e.target.value)}
                    />
                    <span>dB</span>
                  </label>
                )}
                {volumeMode === 'loudnorm' && (
                  <label className="row" style={{ gap: 4, fontSize: 12 }}>
                    <input
                      type="number"
                      step="0.5"
                      min="-30"
                      max="-6"
                      style={{ width: 76 }}
                      value={lufsInput}
                      onChange={(e) => setLufsInput(e.target.value)}
                    />
                    <span>{t('modal.postSpeed.lufsHint')}</span>
                  </label>
                )}
              </div>

              <span className="form-label">{t('modal.postSpeed.silenceLabel')}</span>
              <div className="row-wrap" style={{ gap: 10 }}>
                <label className="row" style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={trimSilence}
                    onChange={(e) => setTrimSilence(e.target.checked)}
                  />
                  {t('modal.postSpeed.trimSilenceCheck')}
                </label>
                {trimSilence && (
                  <label className="row" style={{ gap: 4, fontSize: 12 }}>
                    <span className="muted">{t('modal.postSpeed.thresholdLabel')}</span>
                    <input
                      type="number"
                      step="1"
                      min="-70"
                      max="-15"
                      style={{ width: 64 }}
                      value={trimThresholdDb}
                      onChange={(e) => setTrimThresholdDb(e.target.value)}
                    />
                    <span className="muted">dB</span>
                  </label>
                )}
                <label className="row" style={{ gap: 4, fontSize: 12 }}>
                  <span className="muted">{t('modal.postSpeed.padStartLabel')}</span>
                  <input
                    type="number"
                    step="50"
                    min="0"
                    max="5000"
                    style={{ width: 68 }}
                    value={padStartMs}
                    onChange={(e) => setPadStartMs(e.target.value)}
                  />
                  <span className="muted">ms</span>
                </label>
                <label className="row" style={{ gap: 4, fontSize: 12 }}>
                  <span className="muted">{t('modal.postSpeed.padEndLabel')}</span>
                  <input
                    type="number"
                    step="50"
                    min="0"
                    max="5000"
                    style={{ width: 68 }}
                    value={padEndMs}
                    onChange={(e) => setPadEndMs(e.target.value)}
                  />
                  <span className="muted">ms</span>
                </label>
              </div>

              <span className="form-label">{t('modal.postSpeed.sampleRateLabel')}</span>
              <select
                aria-label={t('modal.postSpeed.sampleRateAria')}
                value={targetSampleRate}
                onChange={(e) => setTargetSampleRate(e.target.value)}
                style={{ width: 220 }}
              >
                <option value="">{t('modal.postSpeed.srKeep')}</option>
                <option value="48000">{t('modal.postSpeed.sr48k')}</option>
                <option value="44100">{t('modal.postSpeed.sr44k')}</option>
                <option value="24000">{t('modal.postSpeed.sr24k')}</option>
              </select>
            </div>
          )}
        </div>

        <div className="form-grid">
          {mode === 'single' && sourceTake && (
            <>
              <span className="form-label">{t('modal.postSpeed.durationEstimateLabel')}</span>
              <div className="row-wrap" style={{ gap: 10 }}>
                <span className="badge badge-muted mono">
                  {t('modal.postSpeed.durationBefore', {
                    dur: formatDurationMs(sourceTake.duration_ms, locale),
                  })}
                </span>
                <span className="badge badge-info mono">
                  {t('modal.postSpeed.durationExpected', {
                    dur: expectedMs != null ? formatDurationMs(expectedMs, locale) : '-',
                  })}
                </span>
                {activeCompareVariant && (
                  <span className="badge badge-ok mono">
                    {t('modal.postSpeed.durationActual', {
                      desc: describeVariant(activeCompareVariant, t),
                      dur: formatDurationMs(activeCompareVariant.duration_ms, locale),
                    })}
                  </span>
                )}
              </div>
            </>
          )}

          {mode === 'batch' && (
            <>
              <span className="form-label">{t('modal.postSpeed.batchSourceLabel')}</span>
              <select
                value={sourceMode}
                onChange={(e) =>
                  setSourceMode(e.target.value as 'adopted_or_latest' | 'latest_only')
                }
              >
                <option value="adopted_or_latest">
                  {t('modal.postSpeed.batchSourceAdoptedOrLatest')}
                </option>
                <option value="latest_only">{t('modal.postSpeed.batchSourceLatestOnly')}</option>
              </select>
            </>
          )}

          <span className="form-label">{t('modal.postSpeed.notesLabel')}</span>
          <input
            type="text"
            placeholder={t('modal.postSpeed.notesPlaceholder')}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />

          <span className="form-label">{t('modal.postSpeed.adoptSettingLabel')}</span>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={adoptAfter}
              onChange={(e) => setAdoptAfter(e.target.checked)}
            />
            <span>{t('modal.postSpeed.adoptAfterCheck')}</span>
          </label>
        </div>

        {/* Batch Result Summary */}
        {mode === 'batch' && batchResult && (
          <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
            <strong>{t('modal.postSpeed.batchResultStrong')}</strong>
            {t('modal.postSpeed.batchResultDetail', {
              created: batchResult.created_count,
              skipped: batchResult.skipped_count,
              failed: batchResult.failed_count,
            })}
          </div>
        )}

        {/* Single Mode: Before / After Comparison Playback with Waveform */}
        {mode === 'single' && sourceTake && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: activeCompareVariant ? 'minmax(0, 1fr) minmax(0, 1fr)' : 'minmax(0, 1fr)',
                gap: 10,
              }}
            >
              <div className="card" style={{ marginBottom: 0, minWidth: 0 }}>
                <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontWeight: 600, fontSize: 12 }}>
                    {t('modal.postSpeed.beforeCardTitle', {
                      takeNum: String(sourceTake.take_number).padStart(3, '0'),
                      dur: formatDurationMs(sourceTake.duration_ms, locale),
                    })}
                  </span>
                  {adoptedAudioType !== 'variant' && adoptedAudioId === sourceTake.id ? (
                    <span className="badge badge-adopted">{t('modal.postSpeed.adoptedBadge')}</span>
                  ) : (
                    <button
                      type="button"
                      className="small"
                      disabled={busy}
                      onClick={() => void handleRevertToOriginalTake()}
                    >
                      {t('modal.postSpeed.revertToTakeBtn')}
                    </button>
                  )}
                </div>
                <StudioAudioPlayer
                  src={takeAudioUrl(sourceTake.id)}
                  waveformUrl={audioWaveformUrl({ audioType: 'take', audioId: sourceTake.id }, 120)}
                  compact
                />
              </div>

              {activeCompareVariant && (
                <div className="card" style={{ marginBottom: 0, minWidth: 0 }}>
                  <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
                    <span style={{ fontWeight: 600, fontSize: 12 }}>
                      <Gauge size={12} style={{ verticalAlign: -2 }} />{' '}
                      {t('modal.postSpeed.afterCardTitle', {
                        desc: describeVariant(activeCompareVariant, t),
                        dur: formatDurationMs(activeCompareVariant.duration_ms, locale),
                      })}
                    </span>
                    {adoptedAudioType === 'variant' && adoptedAudioId === activeCompareVariant.id ? (
                      <span className="badge badge-adopted">{t('modal.postSpeed.adoptedBadge')}</span>
                    ) : (
                      <button
                        type="button"
                        className="small primary"
                        disabled={busy}
                        onClick={() => void handleAdoptVariant(activeCompareVariant)}
                      >
                        <Star size={11} /> {t('modal.postSpeed.adoptThisBtn')}
                      </button>
                    )}
                  </div>
                  <StudioAudioPlayer
                    src={variantAudioUrl(activeCompareVariant.id)}
                    waveformUrl={audioWaveformUrl(
                      { audioType: 'variant', audioId: activeCompareVariant.id },
                      120,
                    )}
                    compact
                  />
                </div>
              )}
            </div>

            {/* Variant history for this Take */}
            {takeVariants.length > 0 && (
              <div className="card-subtle" style={{ padding: '8px 10px' }}>
                <div className="form-label" style={{ marginBottom: 6 }}>
                  {t('modal.postSpeed.historyTitle', { count: takeVariants.length })}
                </div>
                <div style={{ display: 'grid', gap: 4 }}>
                  {takeVariants.map((v) => {
                    const isVarAdopted = adoptedAudioType === 'variant' && adoptedAudioId === v.id;
                    const isSelectedCompare = activeCompareVariant?.id === v.id;
                    return (
                      <div
                        key={v.id}
                        className="row"
                        style={{
                          justifyContent: 'space-between',
                          padding: '4px 6px',
                          borderRadius: 6,
                          background: isSelectedCompare ? 'var(--bg-elevated)' : 'transparent',
                        }}
                      >
                        <button
                          type="button"
                          className="small ghost"
                          style={{ flex: 1, justifyContent: 'flex-start' }}
                          onClick={() => setActiveCompareVariant(v)}
                        >
                          <span className="mono">
                            V{String(v.variant_number).padStart(2, '0')} · {describeVariant(v, t)} ·{' '}
                            {formatDurationMs(v.duration_ms, locale)}
                          </span>
                          {v.notes && (
                            <span className="muted">
                              {t('modal.postSpeed.notesParen', { notes: v.notes })}
                            </span>
                          )}
                          {isVarAdopted && (
                            <span className="badge badge-adopted">
                              {t('modal.postSpeed.adoptedBadge')}
                            </span>
                          )}
                        </button>
                        <div className="row" style={{ gap: 4 }}>
                          {!isVarAdopted && (
                            <button
                              type="button"
                              className="small"
                              disabled={busy}
                              onClick={() => void handleAdoptVariant(v)}
                            >
                              <Star size={11} /> {t('modal.postSpeed.adoptBtn')}
                            </button>
                          )}
                          <button
                            type="button"
                            className="small icon-btn danger"
                            title={t('modal.postSpeed.deleteVariantTitle')}
                            disabled={busy}
                            onClick={() => void handleDeleteVariant(v)}
                          >
                            <Trash2 size={11} />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
