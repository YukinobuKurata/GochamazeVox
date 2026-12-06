import { useCallback, useEffect, useRef, useState } from 'react';

export function useLatestSearch<Input, Result>(
  enabled: boolean,
  input: Input,
  request: (input: Input, signal: AbortSignal) => Promise<Result>,
  applyResult: (result: Result) => void,
  onNotify: (message: string, isError: boolean) => void,
) {
  const [loading, setLoading] = useState(false);
  const requestSequence = useRef(0);
  const previousSearch = useRef<{ input: Input; request: typeof request } | null>(null);
  const reloadRef = useRef<(() => Promise<void>) | null>(null);
  const reload = useCallback(async () => {
    await reloadRef.current?.();
  }, []);

  useEffect(() => {
    if (!enabled) {
      previousSearch.current = null;
      setLoading(false);
      return;
    }

    let timer: number | undefined;
    let controller: AbortController | undefined;
    const run = async () => {
      window.clearTimeout(timer);
      controller?.abort();
      const current = new AbortController();
      controller = current;
      const sequence = ++requestSequence.current;
      setLoading(true);
      try {
        const result = await request(input, current.signal);
        if (sequence === requestSequence.current && !current.signal.aborted) applyResult(result);
      } catch (err) {
        if (
          sequence === requestSequence.current &&
          !current.signal.aborted &&
          !(err instanceof Error && err.name === 'AbortError')
        ) {
          onNotify(err instanceof Error ? err.message : String(err), true);
        }
      } finally {
        if (sequence === requestSequence.current) setLoading(false);
      }
    };

    reloadRef.current = run;
    const previous = previousSearch.current;
    previousSearch.current = { input, request };
    // Changing an immediate filter creates a new request callback. Only typing waits.
    if (previous?.request === request && !Object.is(previous.input, input)) {
      timer = window.setTimeout(() => void run(), 250);
    } else {
      void run();
    }

    return () => {
      window.clearTimeout(timer);
      ++requestSequence.current;
      controller?.abort();
      reloadRef.current = null;
    };
  }, [enabled, input, request, applyResult, onNotify]);

  return { loading, reload };
}
