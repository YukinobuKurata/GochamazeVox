import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';

export interface VirtualWindow {
  virtualized: boolean;
  startIndex: number;
  endIndex: number;
  topSpacerHeight: number;
  bottomSpacerHeight: number;
}

export function computeVirtualWindow(params: {
  totalCount: number;
  scrollTop: number;
  viewportHeight: number;
  rowHeight: number;
  overscan: number;
  threshold: number;
}): VirtualWindow {
  const { totalCount, scrollTop, viewportHeight, rowHeight, overscan, threshold } = params;
  if (totalCount <= threshold || rowHeight <= 0) {
    return {
      virtualized: false,
      startIndex: 0,
      endIndex: totalCount,
      topSpacerHeight: 0,
      bottomSpacerHeight: 0,
    };
  }
  const safeViewport = viewportHeight > 0 ? viewportHeight : 640;
  const visibleCount = Math.ceil(safeViewport / rowHeight);
  const rawStart = Math.floor(Math.max(0, scrollTop) / rowHeight) - overscan;
  const startIndex = Math.max(0, Math.min(totalCount, rawStart));
  const endIndex = Math.max(startIndex, Math.min(totalCount, startIndex + visibleCount + overscan * 2));
  return {
    virtualized: true,
    startIndex,
    endIndex,
    topSpacerHeight: startIndex * rowHeight,
    bottomSpacerHeight: Math.max(0, (totalCount - endIndex) * rowHeight),
  };
}

/**
 * Lightweight zero-dependency row windowing hook for very large tables (Phase 4D).
 * Below `threshold` (default 600 rows), relies on CSS `content-visibility: auto` so native
 * scrollbar thumb tracking has zero height-estimation drift on variable-height rows.
 * Above `threshold`, uses rAF-throttled scrolling and measured average row height.
 */
export function useVirtualRows(
  containerRef: RefObject<HTMLElement | null>,
  totalCount: number,
  options?: { rowHeight?: number; overscan?: number; threshold?: number },
): VirtualWindow & { onScroll: () => void } {
  const initialRowHeight = options?.rowHeight ?? 68;
  const overscan = options?.overscan ?? 14;
  const threshold = options?.threshold ?? 600;

  const [scrollTop, setScrollTop] = useState(0);
  const [viewportHeight, setViewportHeight] = useState(640);
  const [measuredRowHeight, setMeasuredRowHeight] = useState(initialRowHeight);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    setMeasuredRowHeight(initialRowHeight);
  }, [initialRowHeight]);

  const measureRowsIfNeeded = useCallback(() => {
    if (totalCount <= threshold) return;
    const el = containerRef.current;
    if (!el) return;
    const rows = el.querySelectorAll<HTMLTableRowElement>('tbody tr:not([aria-hidden="true"])');
    if (rows.length < 4) return;
    let sum = 0;
    let count = 0;
    for (let i = 0; i < Math.min(rows.length, 24); i += 1) {
      const h = rows[i]?.getBoundingClientRect().height ?? 0;
      if (h > 10) {
        sum += h;
        count += 1;
      }
    }
    if (count >= 4) {
      const avg = Math.round(sum / count);
      setMeasuredRowHeight((prev) => (Math.abs(prev - avg) >= 6 ? avg : prev));
    }
  }, [containerRef, totalCount, threshold]);

  const syncMetrics = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    if (totalCount <= threshold) return;
    if (rafRef.current !== null) return;
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null;
      const cur = containerRef.current;
      if (!cur) return;
      setScrollTop(cur.scrollTop);
      if (cur.clientHeight > 0) {
        setViewportHeight(cur.clientHeight);
      }
    });
  }, [containerRef, totalCount, threshold]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (totalCount <= threshold) return;
    const el = containerRef.current;
    if (!el) return;
    if (el.clientHeight > 0) setViewportHeight(el.clientHeight);
    measureRowsIfNeeded();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => {
      if (el.clientHeight > 0) setViewportHeight(el.clientHeight);
      measureRowsIfNeeded();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [containerRef, totalCount, threshold, measureRowsIfNeeded]);

  const win = computeVirtualWindow({
    totalCount,
    scrollTop,
    viewportHeight,
    rowHeight: measuredRowHeight,
    overscan,
    threshold,
  });

  return {
    ...win,
    onScroll: syncMetrics,
  };
}
