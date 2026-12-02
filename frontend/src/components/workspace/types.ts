import type {
  AudioTake,
  Character,
  DiagnosticsResponse,
  Dialogue,
  DialogueAssignment,
  PlayableAudioRef,
  Project,
  QueueSummary,
} from '../../types/api';

export interface WorkspaceViewProps {
  projects: Project[];
  selectedProjectId: string | null;
  onSelectProject: (id: string) => void;
  onRefreshProjects: () => Promise<void>;
  onRefreshCharacters: () => Promise<void>;
  onGoPresets: () => void;
  onGoSettings?: () => void;
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  queueSummary: QueueSummary | null;
  queueRevision: number;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export interface FlatRow {
  dialogue: Dialogue;
  assignment: DialogueAssignment;
}

export interface InspectorBuffer {
  dcId: string;
  dialogueId: string;
  originalExternalId: string;
  editExternalId: string;
  originalCategory: string;
  editCategory: string;
  originalText: string;
  editText: string;
  editTtsText: string;
  editCaptionMode: string;
  editCaption: string;
  editDurationMode: string;
  editSpeed: string;
  editTargetSec: string;
  editDictEnabled: boolean;
  editApplyToManual: boolean;
  editPresetId: string;
}

export interface VisibleCols {
  captionSpeed: boolean;
  status: boolean;
  takeCount: boolean;
  duration: boolean;
}

export type WorkspaceSortBy =
  | 'order'
  | 'external_id'
  | 'character'
  | 'status'
  | 'duration_desc'
  | 'duration_asc';

export interface PostSpeedModalState {
  open: boolean;
  mode: 'single' | 'batch';
  sourceTake: AudioTake | null;
}

export interface DropTargetState {
  dialogueId: string;
  position: 'above' | 'below';
}

export function getRowPlayableRef(a: DialogueAssignment): PlayableAudioRef | null {
  const audioType = a.playable_audio_type ?? (a.playable_take_id ? 'take' : null);
  const audioId = a.playable_audio_id ?? a.playable_take_id ?? null;
  if (!audioType || !audioId) return null;
  return { audioType, audioId };
}
