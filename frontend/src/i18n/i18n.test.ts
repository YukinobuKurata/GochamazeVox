import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import {
  FILENAME_PLACEHOLDER_FALLBACK,
  formatDurationMs,
  getGenerationStatusMeta,
  getIssueTagLabel,
  getModelPresetLabel,
  getReviewStatusMeta,
  getSpeakerModeLabel,
  getStalenessFlagMeta,
  localizeFilenamePlaceholders,
} from '../utils/format';
import {
  LOCALE_STORAGE_KEY,
  computeQuickToggleLocale,
  en,
  formatTemplate,
  ja,
  normalizeLocaleTag,
  readStoredLocalePreference,
  resolveLocale,
  setLocalePreference,
  translate,
  translateDynamic,
  type TranslationKey,
} from './index';

const PLACEHOLDER_RE = /\{([a-zA-Z0-9_]+)\}/g;
const JAPANESE_CHAR_RE = /[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]/;

// Keys in `en` whose values intentionally contain Japanese characters (native language name)
const EN_JAPANESE_ALLOWLIST = new Set<string>(['lang.jaName']);

function extractPlaceholders(text: string): string[] {
  const vars = new Set<string>();
  for (const m of text.matchAll(PLACEHOLDER_RE)) {
    vars.add(m[1]);
  }
  return Array.from(vars).sort();
}

describe('i18n dictionary integrity', () => {
  const jaKeys = Object.keys(ja) as TranslationKey[];
  const enKeys = Object.keys(en) as TranslationKey[];

  it('has identical key sets between ja and en with substantial coverage', () => {
    expect(jaKeys.length).toBeGreaterThan(1000);
    expect(enKeys.length).toBe(jaKeys.length);

    const jaSet = new Set(jaKeys);
    const enSet = new Set(enKeys);
    const missingInEn = jaKeys.filter((k) => !enSet.has(k));
    const extraInEn = enKeys.filter((k) => !jaSet.has(k));

    expect(missingInEn).toEqual([]);
    expect(extraInEn).toEqual([]);
  });

  it('has no empty translation values in either locale', () => {
    const emptyJa = jaKeys.filter((k) => ja[k].trim().length === 0);
    const emptyEn = enKeys.filter((k) => en[k].trim().length === 0);
    expect(emptyJa).toEqual([]);
    expect(emptyEn).toEqual([]);
  });

  it('has identical {placeholder} tokens between ja and en for every key', () => {
    const mismatches: Array<{ key: string; jaVars: string[]; enVars: string[] }> = [];
    for (const key of jaKeys) {
      // Filename placeholder descriptions contain literal template tokens like {character}
      if (key.startsWith('placeholder.')) continue;
      const jaVars = extractPlaceholders(ja[key]);
      const enVars = extractPlaceholders(en[key]);
      if (jaVars.join(',') !== enVars.join(',')) {
        mismatches.push({ key, jaVars, enVars });
      }
    }
    expect(mismatches).toEqual([]);
  });

  it('contains no unintended Japanese characters in English translations', () => {
    const leaks = enKeys.filter(
      (k) => !EN_JAPANESE_ALLOWLIST.has(k) && JAPANESE_CHAR_RE.test(en[k]),
    );
    expect(leaks).toEqual([]);
  });
});

describe('locale controller & format helpers', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('normalizes browser language tags accurately', () => {
    expect(normalizeLocaleTag('ja')).toBe('ja');
    expect(normalizeLocaleTag('ja-JP')).toBe('ja');
    expect(normalizeLocaleTag('JA_jp')).toBe('ja');
    expect(normalizeLocaleTag('en')).toBe('en');
    expect(normalizeLocaleTag('en-US')).toBe('en');
    expect(normalizeLocaleTag('fr-FR')).toBe('en');
    expect(normalizeLocaleTag('')).toBe('en');
  });

  it('persists manual locale preference and clears storage on auto', () => {
    expect(readStoredLocalePreference()).toBe('auto');
    expect(resolveLocale('auto', 'en')).toBe('en');
    expect(resolveLocale('auto', 'ja')).toBe('ja');

    setLocalePreference('en', 'ja');
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe('en');
    expect(readStoredLocalePreference()).toBe('en');
    expect(document.documentElement.lang).toBe('en');

    setLocalePreference('ja', 'en');
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe('ja');
    expect(document.documentElement.lang).toBe('ja');

    setLocalePreference('auto', 'en');
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBeNull();
    expect(readStoredLocalePreference()).toBe('auto');
    expect(document.documentElement.lang).toBe('en');

    expect(computeQuickToggleLocale('ja')).toBe('en');
    expect(computeQuickToggleLocale('en')).toBe('ja');
  });

  it('interpolates templates and translates dynamic catalog keys', () => {
    expect(formatTemplate('Hello {name} ({count})', { name: 'Vox', count: 3 })).toBe(
      'Hello Vox (3)',
    );
    expect(translate('ja', 'topbar.tab.presets', { count: 4 })).toBe('プリセット (4)');
    expect(translate('en', 'topbar.tab.presets', { count: 4 })).toBe('Presets (4)');
    expect(translateDynamic('en', 'emoji.👂.label', '囁き')).toBe('Whisper');
    expect(translateDynamic('en', 'nonexistent.key', 'Fallback')).toBe('Fallback');
  });

  it('localizes format.ts metadata helpers while keeping DB issue tags compatible', () => {
    expect(formatDurationMs(1250, 'ja')).toBe('1.25秒');
    expect(formatDurationMs(1250, 'en')).toBe('1.25s');

    expect(getGenerationStatusMeta('generated', 'ja').label).toBe('生成済み');
    expect(getGenerationStatusMeta('generated', 'en').label).toBe('Generated');

    expect(getReviewStatusMeta('adopted', 'en').label).toBe('Adopted');
    expect(getStalenessFlagMeta('script_changed', 'en').label).toBe('Script Changed');
    expect(getSpeakerModeLabel('no_ref', 'en')).toBe('No Reference (Caption only)');

    expect(getIssueTagLabel('読み間違い', 'ja')).toBe('読み間違い');
    expect(getIssueTagLabel('読み間違い', 'en')).toBe('Misreading');
    expect(getIssueTagLabel('その他: 語尾', 'en')).toBe('Other: 語尾');

    expect(
      getModelPresetLabel('Aratako/Irodori-TTS-v4.1-Small', 'fallback', 'en'),
    ).toBe('v4.1 Small (Standard, Recommended)');

    const localizedPlaceholders = localizeFilenamePlaceholders(
      FILENAME_PLACEHOLDER_FALLBACK,
      'en',
    );
    const textToken = localizedPlaceholders.find((p) => p.token === '{text}');
    expect(textToken?.example).toBe('Sample_Line');
  });
});
