import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { useI18n } from '../../i18n';
import type { WaveformData } from '../../types/api';
import { getSystemTheme, readStoredPreference, resolveTheme } from '../../utils/theme';

interface WaveformScrubberProps {
  waveformUrl: string | null;
  currentTime: number;
  duration: number;
  height?: number;
  disabled?: boolean;
  onSeek: (timeSec: number) => void;
}

const MEMORY_CACHE = new Map<string, number[]>();

/**
 * Lazy-loaded, in-memory cached Canvas waveform seek bar (Phase 4C).
 * Renders only where mounted (transport dock, player, compare modal) — never in bulk table rows.
 */
export function WaveformScrubber({
  waveformUrl,
  currentTime,
  duration,
  height = 28,
  disabled = false,
  onSeek,
}: WaveformScrubberProps) {
  const { t } = useI18n();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const draggingRef = useRef(false);
  const [peaks, setPeaks] = useState<number[] | null>(() =>
    waveformUrl ? MEMORY_CACHE.get(waveformUrl) ?? null : null,
  );
  const [hoverRatio, setHoverRatio] = useState<number | null>(null);

  useEffect(() => {
    if (!waveformUrl) {
      setPeaks(null);
      return;
    }
    const cached = MEMORY_CACHE.get(waveformUrl);
    if (cached) {
      setPeaks(cached);
      return;
    }
    let cancelled = false;
    setPeaks(null);
    void fetch(waveformUrl)
      .then((res) => (res.ok ? (res.json() as Promise<WaveformData>) : null))
      .then((data) => {
        if (cancelled || !data || !Array.isArray(data.peaks)) return;
        MEMORY_CACHE.set(waveformUrl, data.peaks);
        setPeaks(data.peaks);
      })
      .catch(() => {
        // Ignore network errors — fall back to flat bar
      });
    return () => {
      cancelled = true;
    };
  }, [waveformUrl]);

  const progress = duration > 0 ? Math.max(0, Math.min(1, currentTime / duration)) : 0;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext?.('2d');
    if (!ctx) return;

    const dpr = typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1;
    const width = Math.max(120, canvas.clientWidth || 240);
    const h = height;
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, h);

    const bars = peaks && peaks.length > 0 ? peaks : new Array(60).fill(0.12);
    const barCount = bars.length;
    const slotW = width / barCount;
    const barW = Math.max(1, slotW - 1);
    const midY = h / 2;
    const maxAmp = h * 0.44;

    const isDark = resolveTheme(readStoredPreference(), getSystemTheme()) === 'dark';
    const accentColor = isDark ? '#ffa500' : '#ea580c';
    const mutedColor = isDark ? 'rgba(255, 255, 255, 0.34)' : 'rgba(15, 23, 42, 0.25)';
    const hoverColor = isDark ? 'rgba(255, 165, 0, 0.6)' : 'rgba(234, 88, 12, 0.48)';

    for (let i = 0; i < barCount; i += 1) {
      const ratio = (i + 0.5) / barCount;
      const amp = Math.max(0.08, Math.min(1, bars[i] ?? 0.08));
      const barH = Math.max(2, amp * maxAmp * 2);
      const x = i * slotW;
      const y = midY - barH / 2;
      if (ratio <= progress) {
        ctx.fillStyle = accentColor;
      } else if (hoverRatio !== null && ratio <= hoverRatio) {
        ctx.fillStyle = hoverColor;
      } else {
        ctx.fillStyle = mutedColor;
      }
      ctx.fillRect(x, y, barW, barH);
    }

    // Playhead indicator
    if (duration > 0) {
      const px = Math.max(0, Math.min(width - 1.5, progress * width));
      ctx.fillStyle = accentColor;
      ctx.fillRect(px, 0, 1.5, h);
    }
  }, [peaks, progress, hoverRatio, height, duration]);

  const ratioFromClientX = (clientX: number, target: HTMLElement): number => {
    const rect = target.getBoundingClientRect();
    if (rect.width <= 0) return 0;
    return Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
  };

  const handlePointerDown = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (disabled || duration <= 0) return;
    draggingRef.current = true;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    const r = ratioFromClientX(e.clientX, e.currentTarget);
    onSeek(r * duration);
  };

  const handlePointerMove = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (disabled) return;
    const r = ratioFromClientX(e.clientX, e.currentTarget);
    setHoverRatio(r);
    if (draggingRef.current && duration > 0) {
      onSeek(r * duration);
    }
  };

  const handlePointerUp = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (draggingRef.current) {
      draggingRef.current = false;
      e.currentTarget.releasePointerCapture?.(e.pointerId);
    }
  };

  return (
    <canvas
      ref={canvasRef}
      role="slider"
      tabIndex={disabled ? -1 : 0}
      aria-label={t('audio.waveformAria')}
      aria-valuemin={0}
      aria-valuemax={Math.round(duration * 10) / 10}
      aria-valuenow={Math.round(currentTime * 10) / 10}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerLeave={() => {
        setHoverRatio(null);
        draggingRef.current = false;
      }}
      onKeyDown={(e) => {
        if (disabled || duration <= 0) return;
        if (e.key === 'ArrowRight') {
          e.preventDefault();
          onSeek(Math.min(duration, currentTime + 0.5));
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault();
          onSeek(Math.max(0, currentTime - 0.5));
        }
      }}
      style={{
        width: '100%',
        height,
        display: 'block',
        cursor: disabled || duration <= 0 ? 'default' : 'pointer',
        borderRadius: 4,
        flex: 1,
        minWidth: 100,
      }}
    />
  );
}
