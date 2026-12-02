import { Monitor, Moon, Sun } from 'lucide-react';
import type { ResolvedTheme, ThemePreference } from '../../utils/theme';

interface QuickThemeToggleProps {
  preference: ThemePreference;
  resolved: ResolvedTheme;
  onQuickToggle: () => void;
}

/** Compact header quick toggle (switches between rendered scheme and its opposite). */
export function QuickThemeToggle({
  preference,
  resolved,
  onQuickToggle,
}: QuickThemeToggleProps) {
  const nextLabel = resolved === 'dark' ? 'ライトテーマへ切替' : 'ダークテーマへ切替';
  const stateHint =
    preference === 'system'
      ? `システム連動（${resolved === 'dark' ? 'ダーク' : 'ライト'}）`
      : resolved === 'dark'
        ? 'ダーク固定'
        : 'ライト固定';

  return (
    <button
      type="button"
      className="ghost icon-btn"
      title={`${nextLabel}（現在: ${stateHint}）`}
      aria-label={nextLabel}
      onClick={onQuickToggle}
    >
      {resolved === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
    </button>
  );
}

interface ThemePreferenceSelectorProps {
  preference: ThemePreference;
  systemTheme: ResolvedTheme;
  onChange: (pref: ThemePreference) => void;
}

/** Explicit three-state selector for the Settings surface. */
export function ThemePreferenceSelector({
  preference,
  systemTheme,
  onChange,
}: ThemePreferenceSelectorProps) {
  const sysLabel = systemTheme === 'dark' ? 'ダーク' : 'ライト';
  return (
    <div className="segmented" role="group" aria-label="テーマ設定">
      <button
        type="button"
        className={preference === 'system' ? 'active' : ''}
        onClick={() => onChange('system')}
      >
        <Monitor size={13} /> システム連動（現在: {sysLabel}）
      </button>
      <button
        type="button"
        className={preference === 'light' ? 'active' : ''}
        onClick={() => onChange('light')}
      >
        <Sun size={13} /> ライト
      </button>
      <button
        type="button"
        className={preference === 'dark' ? 'active' : ''}
        onClick={() => onChange('dark')}
      >
        <Moon size={13} /> ダーク
      </button>
    </div>
  );
}
