import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { ChevronDown, ChevronRight, Gauge, RotateCcw, Sliders, Star, Trash2, Wand2 } from 'lucide-react';
import { api, audioWaveformUrl, takeAudioUrl, variantAudioUrl } from '../../api/client';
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

function describeVariant(v: AudioVariant): string {
  const parts: string[] = [];
  if (v.post_speed != null) parts.push(`${v.post_speed.toFixed(2)}x`);
  const p = v.params ?? {};
  if (typeof p.gain_db === 'number') parts.push(`${p.gain_db >= 0 ? '+' : ''}${p.gain_db}dB`);
  if (typeof p.normalize_lufs === 'number') parts.push(`${p.normalize_lufs}LUFS`);
  if (p.trim_silence) parts.push('無音トリム');
  if ((typeof p.pad_start_ms === 'number' && p.pad_start_ms > 0) || (typeof p.pad_end_ms === 'number' && p.pad_end_ms > 0)) {
    parts.push(`余白${p.pad_start_ms ?? 0}/${p.pad_end_ms ?? 0}ms`);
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
      const warnSuffix = res.warnings.length > 0 ? `（注意: ${res.warnings[0]}）` : '';
      onNotify(
        `非破壊加工音声（${describeVariant(res.variant)}）を作成しました（${formatDurationMs(res.source_duration_ms)} → 実測 ${formatDurationMs(res.variant.duration_ms)}）${res.adopted ? '・採用済' : ''}${warnSuffix}`,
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
        `一括音声加工完了: 作成 ${res.created_count}件 / スキップ ${res.skipped_count}件 / 失敗 ${res.failed_count}件`,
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
      onNotify(`加工音声（${describeVariant(variant)}）を採用音声に設定しました。`);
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
      onNotify(`元の生成音声 Take ${String(sourceTake.take_number).padStart(3, '0')} を採用へ戻しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteVariant = async (variant: AudioVariant) => {
    if (!window.confirm(`派生音声（${describeVariant(variant)}）を削除しますか？\n※ 元の生成 Take は削除されません。`)) {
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
          ? '派生音声を削除し、採用音声を元の Take へ安全に戻しました。'
          : '派生音声を削除しました（元 Take は保持されています）。',
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const title =
    mode === 'batch'
      ? `選択中の音声を一括加工（FFmpeg 非破壊 / ${batchDcIds.length}件）`
      : `音声加工・話速調整（${characterName ?? ''} ・ Take ${String(sourceTake?.take_number ?? 1).padStart(3, '0')}）`;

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
            閉じる
          </button>
          {mode === 'single' ? (
            <button
              type="button"
              className="primary"
              disabled={busy || !ffmpegAvailable || !canRun || !sourceTake}
              onClick={() => void handleRunSingle()}
            >
              <Wand2 size={13} /> {busy ? '加工中...' : '派生音声を作成'}
            </button>
          ) : (
            <button
              type="button"
              className="primary"
              disabled={busy || !ffmpegAvailable || !canRun || batchDcIds.length === 0}
              onClick={() => void handleRunBatch()}
            >
              <Wand2 size={13} />{' '}
              {busy ? '一括加工中...' : `${batchDcIds.length}件に一括加工を適用`}
            </button>
          )}
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        {!ffmpegAvailable && (
          <div className="callout-danger" role="alert">
            FFmpeg が見つかりません。PATH に <code>ffmpeg</code> が通っているか「設定・診断」タブで確認してください。
          </div>
        )}

        <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
          <div>
            <strong>非破壊 FFmpeg 音声加工</strong>：元の生成音声（オリジナル Take）は一切上書きせず、常に元 Take から単一パスで派生音声（AudioVariant）を生成します。
          </div>
          {mode === 'single' && dialoguePreview && (
            <div className="muted" style={{ marginTop: 4 }}>
              対象セリフ：{dialoguePreview}
            </div>
          )}
        </div>

        {/* Speed controls */}
        <div className="form-grid">
          <span className="form-label">加工後の話速倍率</span>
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
                aria-label="加工後の話速倍率"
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
                title="標準速度 1.00x へ戻す（音量・無音・SR のみ加工したい場合）"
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
                ※ 話速倍率を変更するか、下の「詳細加工オプション」で音量・無音・サンプリングレートを設定してください。
              </div>
            )}
            {isExtreme && (
              <div className="badge badge-warn" style={{ display: 'inline-block', marginTop: 6 }}>
                極端な倍率（0.60x未満 / 1.80x超）は音質劣化や不自然な響きが生じる場合があります。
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
              <Sliders size={13} /> 詳細加工オプション（音量・ラウドネス・無音調整・サンプリングレート）
              {hasExtraOps && <span className="badge badge-info">設定あり</span>}
            </span>
            {showAdvanced ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>

          {showAdvanced && (
            <div className="form-grid" style={{ marginTop: 10, gap: 8 }}>
              <span className="form-label">音量 / ラウドネス</span>
              <div className="row-wrap" style={{ gap: 8 }}>
                <select
                  aria-label="音量調整方式"
                  value={volumeMode}
                  onChange={(e) => setVolumeMode(e.target.value as 'none' | 'gain' | 'loudnorm')}
                >
                  <option value="none">変更なし</option>
                  <option value="gain">ゲイン指定 (dB)</option>
                  <option value="loudnorm">ラウドネス正規化 (LUFS)</option>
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
                    <span>LUFS（動画標準: -16〜-14）</span>
                  </label>
                )}
              </div>

              <span className="form-label">無音区間調整</span>
              <div className="row-wrap" style={{ gap: 10 }}>
                <label className="row" style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={trimSilence}
                    onChange={(e) => setTrimSilence(e.target.checked)}
                  />
                  前後無音トリム
                </label>
                {trimSilence && (
                  <label className="row" style={{ gap: 4, fontSize: 12 }}>
                    <span className="muted">しきい値</span>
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
                  <span className="muted">先頭余白</span>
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
                  <span className="muted">末尾余白</span>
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

              <span className="form-label">サンプリングレート</span>
              <select
                aria-label="サンプリングレート変換"
                value={targetSampleRate}
                onChange={(e) => setTargetSampleRate(e.target.value)}
                style={{ width: 220 }}
              >
                <option value="">元を維持（既定）</option>
                <option value="48000">48,000 Hz（動画編集標準）</option>
                <option value="44100">44,100 Hz（CD 品質）</option>
                <option value="24000">24,000 Hz（軽量）</option>
              </select>
            </div>
          )}
        </div>

        <div className="form-grid">
          {mode === 'single' && sourceTake && (
            <>
              <span className="form-label">音声長の目安</span>
              <div className="row-wrap" style={{ gap: 10 }}>
                <span className="badge badge-muted mono">
                  変更前（元 Take）: {formatDurationMs(sourceTake.duration_ms)}
                </span>
                <span className="badge badge-info mono">
                  予想長: {expectedMs != null ? formatDurationMs(expectedMs) : '-'}
                </span>
                {activeCompareVariant && (
                  <span className="badge badge-ok mono">
                    直近実測 ({describeVariant(activeCompareVariant)}):{' '}
                    {formatDurationMs(activeCompareVariant.duration_ms)}
                  </span>
                )}
              </div>
            </>
          )}

          {mode === 'batch' && (
            <>
              <span className="form-label">加工元の選択</span>
              <select
                value={sourceMode}
                onChange={(e) =>
                  setSourceMode(e.target.value as 'adopted_or_latest' | 'latest_only')
                }
              >
                <option value="adopted_or_latest">
                  採用中音声の元 Take 優先（未採用時は最新 Take）
                </option>
                <option value="latest_only">常に最新 Take から加工</option>
              </select>
            </>
          )}

          <span className="form-label">加工メモ（任意）</span>
          <input
            type="text"
            placeholder="例：テンポ調整・-16LUFS 正規化"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />

          <span className="form-label">採用設定</span>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={adoptAfter}
              onChange={(e) => setAdoptAfter(e.target.checked)}
            />
            <span>作成後にこの加工音声をそのまま採用音声（★）にする</span>
          </label>
        </div>

        {/* Batch Result Summary */}
        {mode === 'batch' && batchResult && (
          <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
            <strong>一括加工結果：</strong>作成 {batchResult.created_count} 件 / スキップ{' '}
            {batchResult.skipped_count} 件 / 失敗 {batchResult.failed_count} 件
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
                    加工前：元 Take {String(sourceTake.take_number).padStart(3, '0')}（
                    {formatDurationMs(sourceTake.duration_ms)}）
                  </span>
                  {adoptedAudioType !== 'variant' && adoptedAudioId === sourceTake.id ? (
                    <span className="badge badge-adopted">★ 採用中</span>
                  ) : (
                    <button
                      type="button"
                      className="small"
                      disabled={busy}
                      onClick={() => void handleRevertToOriginalTake()}
                    >
                      元 Take へ戻す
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
                      <Gauge size={12} style={{ verticalAlign: -2 }} /> 加工後：
                      {describeVariant(activeCompareVariant)}（実測{' '}
                      {formatDurationMs(activeCompareVariant.duration_ms)}）
                    </span>
                    {adoptedAudioType === 'variant' && adoptedAudioId === activeCompareVariant.id ? (
                      <span className="badge badge-adopted">★ 採用中</span>
                    ) : (
                      <button
                        type="button"
                        className="small primary"
                        disabled={busy}
                        onClick={() => void handleAdoptVariant(activeCompareVariant)}
                      >
                        <Star size={11} /> これを採用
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
                  この Take の加工履歴（{takeVariants.length}件・クリックで比較試聴）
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
                            V{String(v.variant_number).padStart(2, '0')} · {describeVariant(v)} ·{' '}
                            {formatDurationMs(v.duration_ms)}
                          </span>
                          {v.notes && <span className="muted">（{v.notes}）</span>}
                          {isVarAdopted && <span className="badge badge-adopted">★ 採用中</span>}
                        </button>
                        <div className="row" style={{ gap: 4 }}>
                          {!isVarAdopted && (
                            <button
                              type="button"
                              className="small"
                              disabled={busy}
                              onClick={() => void handleAdoptVariant(v)}
                            >
                              <Star size={11} /> 採用
                            </button>
                          )}
                          <button
                            type="button"
                            className="small icon-btn danger"
                            title="この派生音声のみ削除（元 Take は保持）"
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
