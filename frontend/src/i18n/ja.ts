import { jaCatalog } from './locales/ja/catalog';
import { jaCommon } from './locales/ja/common';
import { jaDictionary } from './locales/ja/dictionary';
import { jaLibrary } from './locales/ja/library';
import { jaModals } from './locales/ja/modals';
import { jaPresets } from './locales/ja/presets';
import { jaQueue } from './locales/ja/queue';
import { jaSettings } from './locales/ja/settings';
import { jaTopbar } from './locales/ja/topbar';
import { jaWorkspace } from './locales/ja/workspace';

export const ja = {
  ...jaCommon,
  ...jaCatalog,
  ...jaTopbar,
  ...jaWorkspace,
  ...jaModals,
  ...jaLibrary,
  ...jaPresets,
  ...jaDictionary,
  ...jaQueue,
  ...jaSettings,
} as const;

export type TranslationKey = keyof typeof ja;
export type TranslationDict = Record<TranslationKey, string>;
