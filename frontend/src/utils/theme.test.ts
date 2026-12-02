import { describe, expect, it } from 'vitest';
import { computeQuickTogglePreference, resolveTheme } from './theme';

describe('theme controller (modern-web-guidance dark-mode-toggle)', () => {
  it('stores explicit override when diverging from system and reverts to system on undo', () => {
    // OS is light, currently following system
    const step1 = computeQuickTogglePreference('system', 'light');
    expect(step1).toBe('dark');
    expect(resolveTheme(step1, 'light')).toBe('dark');

    // OS switches to dark while user pinned dark: stays dark until user toggles
    expect(resolveTheme('dark', 'dark')).toBe('dark');

    // OS back to light, user toggles -> target is light which matches OS -> reverts to 'system'
    const step4 = computeQuickTogglePreference('dark', 'light');
    expect(step4).toBe('system');
  });

  it('works symmetrically when OS is dark', () => {
    expect(computeQuickTogglePreference('system', 'dark')).toBe('light');
    expect(computeQuickTogglePreference('light', 'dark')).toBe('system');
  });
});
