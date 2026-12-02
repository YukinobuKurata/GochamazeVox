import { useCallback, useEffect, useState } from 'react';

export interface ToastAction {
  label: string;
  onClick: () => void;
}

export interface ToastState {
  text: string;
  isError: boolean;
  seq: number;
  action?: ToastAction;
}

export type NotifyFn = (text: string, isError?: boolean, action?: ToastAction) => void;

export function useToast() {
  const [toast, setToast] = useState<ToastState | null>(null);

  const notify: NotifyFn = useCallback((text, isError = false, action) => {
    setToast({ text, isError, seq: Date.now(), action });
  }, []);

  const dismissToast = useCallback(() => {
    setToast(null);
  }, []);

  // Auto-dismiss non-error notifications (5s default, 8s when actionable)
  useEffect(() => {
    if (!toast || toast.isError) return;
    const durationMs = toast.action ? 8000 : 5000;
    const t = window.setTimeout(() => {
      setToast((cur) => (cur?.seq === toast.seq ? null : cur));
    }, durationMs);
    return () => window.clearTimeout(t);
  }, [toast]);

  return { toast, notify, dismissToast };
}
