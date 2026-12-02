import { useEffect, useRef, useState, type CSSProperties } from 'react';
import {
  BookPlus,
  FolderOpen,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  SkipBack,
  SkipForward,
  Star,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { audioStreamUrl, audioWaveformUrl } from '../../api/client';
import { useI18n } from '../../i18n';
import type { PlayableAudioRef } from '../../types/api';
import { WaveformScrubber } from './WaveformScrubber';

interface BottomTransportDockProps {
  audioRef: PlayableAudioRef | null;
  title: string;
  subtitle: string;
  isAdopted: boolean;
  canActOnRow: boolean;
  canOpenFolder: boolean;
  hasPrev: boolean;
  hasNext: boolean;
  continuousPlay: boolean;
  playbackRate: number;
  playCommand: { audioType: 'take' | 'variant' | 'reuse'; audioId: string; seq: number } | null;
  toggleCommandSeq: number;
  onPlayingChange: (playing: boolean) => void;
  onToggleContinuous: () => void;
  onPlaybackRateChange: (rate: number) => void;
  onPrev: () => void;
  onNext: () => void;
  onEndedContinuous: () => void;
  onAdopt: () => void;
  onRetake: () => void;
  onFixReading: () => void;
  onOpenFolder: () => void;
}

const RATES = [0.85, 1.0, 1.15, 1.3];

function fmtSec(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00.0';
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, '0')}:${s < 10 ? '0' : ''}${s.toFixed(1)}`;
}

/**
 * Persistent studio audition transport bar at the bottom of the Workspace.
 * Follows modern-web-guidance: toolbar, slider.
 */
export function BottomTransportDock({
  audioRef: activeAudio,
  title,
  subtitle,
  isAdopted,
  canActOnRow,
  canOpenFolder,
  hasPrev,
  hasNext,
  continuousPlay,
  playbackRate,
  playCommand,
  toggleCommandSeq,
  onPlayingChange,
  onToggleContinuous,
  onPlaybackRateChange,
  onPrev,
  onNext,
  onEndedContinuous,
  onAdopt,
  onRetake,
  onFixReading,
  onOpenFolder,
}: BottomTransportDockProps) {
  const { t } = useI18n();
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1.0);
  const [muted, setMuted] = useState(false);

  const src = activeAudio ? audioStreamUrl(activeAudio) : '';
  const activeKey = activeAudio ? `${activeAudio.audioType}:${activeAudio.audioId}` : '';

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.playbackRate = playbackRate;
  }, [playbackRate, src]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.volume = volume;
    el.muted = muted;
  }, [volume, muted]);

  // Reset position when audio source changes
  useEffect(() => {
    setCurrentTime(0);
    setDuration(0);
    setPlaying(false);
    onPlayingChange(false);
  }, [activeKey]);

  // External explicit play request (row play button / continuous play advance)
  useEffect(() => {
    if (!playCommand || !playCommand.audioId) return;
    const el = audioRef.current;
    if (!el) return;
    const timer = window.setTimeout(() => {
      if (audioRef.current) {
        audioRef.current.currentTime = 0;
        audioRef.current.playbackRate = playbackRate;
        void audioRef.current.play().catch(() => {});
      }
    }, 15);
    return () => window.clearTimeout(timer);
  }, [playCommand?.seq]);

  // External Space toggle command
  useEffect(() => {
    if (toggleCommandSeq === 0 || !activeAudio) return;
    const el = audioRef.current;
    if (!el) return;
    if (el.paused) {
      void el.play().catch(() => {});
    } else {
      el.pause();
    }
  }, [toggleCommandSeq]);

  const handleTogglePlay = () => {
    const el = audioRef.current;
    if (!el || !activeAudio) return;
    if (el.paused) {
      void el.play().catch(() => {});
    } else {
      el.pause();
    }
  };

  const waveformSrc = activeAudio ? audioWaveformUrl(activeAudio, 160) : null;

  const volStyle = {
    '--attr-min': 0,
    '--attr-max': 1,
    '--control-value': muted ? 0 : volume,
  } as CSSProperties;

  return (
    <div className="transport-dock" role="toolbar" aria-label={t('dock.toolbarAria')}>
      <audio
        ref={audioRef}
        src={src || undefined}
        preload="metadata"
        onPlay={() => {
          setPlaying(true);
          onPlayingChange(true);
        }}
        onPause={() => {
          setPlaying(false);
          onPlayingChange(false);
        }}
        onEnded={() => {
          setPlaying(false);
          onPlayingChange(false);
          if (continuousPlay) {
            onEndedContinuous();
          }
        }}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
      />

      {/* Playback Transport Group */}
      <div className="row" role="group" aria-label={t('dock.controlsAria')}>
        <button
          type="button"
          className="ghost icon-btn"
          disabled={!hasPrev}
          title={t('dock.prevTitle')}
          aria-label={t('dock.prevAria')}
          onClick={onPrev}
        >
          <SkipBack size={14} />
        </button>
        <button
          type="button"
          className="primary icon-btn"
          style={{ width: 32, height: 32, borderRadius: '50%' }}
          disabled={!activeAudio}
          title={t('audio.playWithSpace')}
          aria-label={playing ? t('audio.pause') : t('audio.play')}
          onClick={handleTogglePlay}
        >
          {playing ? <Pause size={15} /> : <Play size={15} />}
        </button>
        <button
          type="button"
          className="ghost icon-btn"
          disabled={!hasNext}
          title={t('dock.nextTitle')}
          aria-label={t('dock.nextAria')}
          onClick={onNext}
        >
          <SkipForward size={14} />
        </button>
        <button
          type="button"
          className="small"
          aria-pressed={continuousPlay}
          title={t('dock.continuousTitle')}
          onClick={onToggleContinuous}
        >
          <Repeat size={12} /> {t('dock.continuous')}
        </button>
      </div>

      {/* Now Playing Metadata */}
      <div className="transport-meta">
        <div className="transport-meta-title">{title}</div>
        <div className="transport-meta-sub">{subtitle}</div>
      </div>

      {/* Lazy Waveform Seek Bar & Time (Phase 4C) */}
      <div className="transport-scrub">
        <WaveformScrubber
          waveformUrl={waveformSrc}
          currentTime={currentTime}
          duration={duration}
          height={28}
          disabled={!activeAudio}
          onSeek={(val) => {
            if (audioRef.current) audioRef.current.currentTime = val;
            setCurrentTime(val);
          }}
        />
        <span className="studio-player-time">
          {fmtSec(currentTime)} / {fmtSec(duration)}
        </span>
      </div>

      {/* Non-destructive Playback Speed & Volume */}
      <div className="row" role="group" aria-label={t('dock.speedAndVolumeAria')}>
        <div className="speed-pills" title={t('dock.speedTitle')}>
          {RATES.map((r) => (
            <button
              key={r}
              type="button"
              className={`speed-pill ${Math.abs(playbackRate - r) < 1e-4 ? 'active' : ''}`}
              onClick={() => onPlaybackRateChange(r)}
            >
              {r === 1 ? '1x' : `${r}x`}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="ghost icon-btn"
          aria-label={muted ? t('player.unmute') : t('player.mute')}
          onClick={() => setMuted((m) => !m)}
        >
          {muted || volume === 0 ? <VolumeX size={13} /> : <Volume2 size={13} />}
        </button>
        <input
          type="range"
          className="studio-range"
          aria-label={t('player.volume')}
          min={0}
          max={1}
          step={0.05}
          value={muted ? 0 : volume}
          style={{ ...volStyle, inlineSize: 56, flexShrink: 0 }}
          onChange={(e) => {
            const v = Number(e.target.value);
            setVolume(v);
            if (v > 0 && muted) setMuted(false);
          }}
        />
      </div>

      <span className="divider" role="separator" aria-orientation="vertical" />

      {/* Fast Decision Actions */}
      <div className="transport-actions" role="group" aria-label={t('dock.actionsAria')}>
        <button
          type="button"
          className={`small ${isAdopted ? 'adopted-action' : ''}`}
          disabled={!activeAudio || isAdopted}
          title={t('dock.adoptTitle')}
          onClick={onAdopt}
        >
          <Star size={12} /> {isAdopted ? t('dock.adopted') : t('dock.adopt')} <kbd className="studio-kbd">A</kbd>
        </button>
        <button
          type="button"
          className="small"
          disabled={!canActOnRow}
          title={t('dock.retakeTitle')}
          onClick={onRetake}
        >
          <RefreshCw size={12} /> {t('dock.retake')} <kbd className="studio-kbd">R</kbd>
        </button>
        <button
          type="button"
          className="small"
          disabled={!canActOnRow}
          title={t('dock.fixReadingTitle')}
          onClick={onFixReading}
        >
          <BookPlus size={12} /> {t('dock.fixReading')}
        </button>
        <button
          type="button"
          className="small icon-btn"
          disabled={!canOpenFolder}
          title={canOpenFolder ? t('dock.openFolderTitle') : t('dock.openFolderDisabledTitle')}
          aria-label={t('dock.openFolderAria')}
          onClick={onOpenFolder}
        >
          <FolderOpen size={12} />
        </button>
      </div>
    </div>
  );
}
