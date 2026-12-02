import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { Pause, Play, RotateCcw, Volume2, VolumeX } from 'lucide-react';
import { useI18n } from '../../i18n';
import { WaveformScrubber } from './WaveformScrubber';

interface StudioAudioPlayerProps {
  src: string;
  waveformUrl?: string | null;
  label?: string;
  autoPlay?: boolean;
  compact?: boolean;
  showPlaybackRate?: boolean;
  playbackRate?: number;
  onPlaybackRateChange?: (rate: number) => void;
}

const SPEED_OPTIONS = [0.75, 0.9, 1.0, 1.1, 1.25, 1.5];

function formatTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00.0';
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, '0')}:${s < 10 ? '0' : ''}${s.toFixed(1)}`;
}

export function StudioAudioPlayer({
  src,
  waveformUrl,
  label,
  autoPlay = false,
  compact = false,
  showPlaybackRate = false,
  playbackRate: controlledRate,
  onPlaybackRateChange,
}: StudioAudioPlayerProps) {
  const { t } = useI18n();
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1.0);
  const [muted, setMuted] = useState(false);
  const [internalRate, setInternalRate] = useState(1.0);

  const rate = controlledRate ?? internalRate;
  const setRate = (next: number) => {
    if (onPlaybackRateChange) onPlaybackRateChange(next);
    else setInternalRate(next);
  };

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.playbackRate = rate;
  }, [rate, src]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.volume = volume;
    el.muted = muted;
  }, [volume, muted]);

  useEffect(() => {
    setCurrentTime(0);
    setDuration(0);
    setPlaying(false);
    if (autoPlay && audioRef.current) {
      void audioRef.current.play().catch(() => {});
    }
  }, [src, autoPlay]);

  const togglePlay = () => {
    const el = audioRef.current;
    if (!el) return;
    if (el.paused) {
      void el.play().catch(() => {});
    } else {
      el.pause();
    }
  };

  const restart = () => {
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = 0;
    setCurrentTime(0);
    void el.play().catch(() => {});
  };

  const seekStyle = {
    '--attr-min': 0,
    '--attr-max': Math.max(duration, 0.01),
    '--control-value': currentTime,
  } as CSSProperties;

  const volStyle = {
    '--attr-min': 0,
    '--attr-max': 1,
    '--control-value': muted ? 0 : volume,
  } as CSSProperties;

  return (
    <div className={`studio-player ${compact ? 'studio-player-compact' : ''}`}>
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
      />

      {label && (
        <div className="row" style={{ justifyContent: 'space-between', fontSize: 11.5 }}>
          <span className="muted">{label}</span>
          <span className="studio-player-time">
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>
      )}

      <div className="studio-player-row">
        <button
          type="button"
          className="primary icon-btn"
          aria-label={playing ? t('audio.pause') : t('audio.play')}
          onClick={togglePlay}
        >
          {playing ? <Pause size={13} /> : <Play size={13} />}
        </button>
        <button
          type="button"
          className="ghost icon-btn"
          aria-label={t('player.restart')}
          title={t('player.restart')}
          onClick={restart}
        >
          <RotateCcw size={12} />
        </button>

        {waveformUrl ? (
          <WaveformScrubber
            waveformUrl={waveformUrl}
            currentTime={currentTime}
            duration={duration}
            height={compact ? 24 : 30}
            onSeek={(val) => {
              if (audioRef.current) audioRef.current.currentTime = val;
              setCurrentTime(val);
            }}
          />
        ) : (
          <input
            type="range"
            className="studio-range"
            aria-label={t('player.seekPosition')}
            aria-valuetext={`${formatTime(currentTime)} / ${formatTime(duration)}`}
            min={0}
            max={duration || 1}
            step={0.01}
            value={currentTime}
            style={seekStyle}
            onChange={(e) => {
              const val = Number(e.target.value);
              if (audioRef.current) audioRef.current.currentTime = val;
              setCurrentTime(val);
            }}
          />
        )}

        {!label && (
          <span className="studio-player-time">
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        )}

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
          style={{ ...volStyle, inlineSize: 64, flexShrink: 0 }}
          onChange={(e) => {
            const v = Number(e.target.value);
            setVolume(v);
            if (v > 0 && muted) setMuted(false);
          }}
        />
      </div>

      {showPlaybackRate && (
        <div className="studio-player-speed">
          <span className="muted">{t('player.speedNote')}</span>
          <div className="speed-pills">
            {SPEED_OPTIONS.map((sp) => (
              <button
                key={sp}
                type="button"
                className={`speed-pill ${Math.abs(rate - sp) < 1e-4 ? 'active' : ''}`}
                onClick={() => setRate(sp)}
              >
                {sp.toFixed(2)}x
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
