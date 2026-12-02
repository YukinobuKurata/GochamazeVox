import type { TranslationDict } from './ja';
import { enCatalog } from './locales/en/catalog';
import { enCommon } from './locales/en/common';
import { enDictionary } from './locales/en/dictionary';
import { enLibrary } from './locales/en/library';
import { enModals } from './locales/en/modals';
import { enPresets } from './locales/en/presets';
import { enQueue } from './locales/en/queue';
import { enSettings } from './locales/en/settings';
import { enTopbar } from './locales/en/topbar';
import { enWorkspace } from './locales/en/workspace';

export const en: TranslationDict = {
  ...enCommon,
  ...enCatalog,
  ...enTopbar,
  ...enWorkspace,
  ...enModals,
  ...enLibrary,
  ...enPresets,
  ...enDictionary,
  ...enQueue,
  ...enSettings,
};
