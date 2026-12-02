import { useEffect, useState, type PointerEvent as ReactPointerEvent } from 'react';

const PRESETS_PREVIEW_HEIGHT_KEY = 'irodori:presets-preview-height';
const PRESETS_PREVIEW_WIDTH_KEY = 'irodori:presets-preview-width';

function readStoredSize(key: string, min: number, max: number, fallback: number): number {
  try {
    const raw = Number(localStorage.getItem(key));
    if (Number.isFinite(raw) && raw >= min && raw <= max) return raw;
  } catch {
    // ignore
  }
  return fallback;
}

export function useResizableBench() {
  const [isStackedLayout, setIsStackedLayout] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth <= 1260 : false,
  );
  const [previewHeight, setPreviewHeight] = useState<number>(() =>
    readStoredSize(PRESETS_PREVIEW_HEIGHT_KEY, 110, 520, 230),
  );
  const [previewWidth, setPreviewWidth] = useState<number>(() =>
    readStoredSize(PRESETS_PREVIEW_WIDTH_KEY, 260, 520, 340),
  );
  const [previewCollapsed, setPreviewCollapsed] = useState(false);
  const [resizingPreview, setResizingPreview] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(max-width: 1260px)');
    const sync = () => setIsStackedLayout(mq.matches);
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);

  const startPreviewResize = (e: ReactPointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (previewCollapsed) setPreviewCollapsed(false);
    setResizingPreview(true);
    const startX = e.clientX;
    const startY = e.clientY;
    const startH = previewHeight;
    const startW = previewWidth;
    const stacked = isStackedLayout;

    const onMove = (ev: PointerEvent) => {
      if (stacked) {
        const maxH = Math.min(520, Math.max(240, window.innerHeight - 220));
        const nextH = Math.min(maxH, Math.max(110, startH + (startY - ev.clientY)));
        setPreviewHeight(nextH);
      } else {
        const nextW = Math.min(520, Math.max(260, startW + (startX - ev.clientX)));
        setPreviewWidth(nextW);
      }
    };
    const onUp = (ev: PointerEvent) => {
      setResizingPreview(false);
      try {
        if (stacked) {
          const maxH = Math.min(520, Math.max(240, window.innerHeight - 220));
          const finalH = Math.min(maxH, Math.max(110, startH + (startY - ev.clientY)));
          localStorage.setItem(PRESETS_PREVIEW_HEIGHT_KEY, String(Math.round(finalH)));
        } else {
          const finalW = Math.min(520, Math.max(260, startW + (startX - ev.clientX)));
          localStorage.setItem(PRESETS_PREVIEW_WIDTH_KEY, String(Math.round(finalW)));
        }
      } catch {
        // ignore
      }
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  return {
    isStackedLayout,
    previewHeight,
    previewWidth,
    previewCollapsed,
    setPreviewCollapsed,
    resizingPreview,
    startPreviewResize,
  };
}
