import { FolderOpen } from 'lucide-react';
import type { ToastState } from '../../hooks/useToast';

interface ToastBannerProps {
  toast: ToastState | null;
  onDismiss: () => void;
}

export function ToastBanner({ toast, onDismiss }: ToastBannerProps) {
  if (!toast) return null;
  return (
    <div
      key={toast.seq}
      className={`banner-toast ${toast.isError ? 'banner-error' : ''}`}
      role="status"
    >
      <span>{toast.text}</span>
      <div className="row" style={{ gap: 6, flexShrink: 0 }}>
        {toast.action && (
          <button
            type="button"
            className="small primary"
            onClick={() => {
              toast.action?.onClick();
            }}
          >
            <FolderOpen size={12} /> {toast.action.label}
          </button>
        )}
        <button type="button" className="small ghost" onClick={onDismiss}>
          閉じる
        </button>
      </div>
    </div>
  );
}
