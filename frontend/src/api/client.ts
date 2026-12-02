import { backupsApi } from './backups';
import { charactersApi } from './characters';
import { dialoguesApi } from './dialogues';
import { dictionariesApi } from './dictionaries';
import { importsApi } from './imports';
import { jobsApi } from './jobs';
import { libraryApi } from './library';
import { projectsApi } from './projects';
import { quickApi } from './quick';
import { systemApi } from './system';
import { takesApi } from './takes';

export {
  assetWaveformUrl,
  audioAssetUrl,
  audioStreamUrl,
  audioWaveformUrl,
  mediaUrl,
  reusedAudioUrl,
  takeAudioUrl,
  variantAudioUrl,
} from './urls';

export const api = {
  ...systemApi,
  ...projectsApi,
  ...importsApi,
  ...charactersApi,
  ...dialoguesApi,
  ...takesApi,
  ...dictionariesApi,
  ...jobsApi,
  ...libraryApi,
  ...backupsApi,
  ...quickApi,
};
