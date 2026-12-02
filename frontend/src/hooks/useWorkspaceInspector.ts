import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from 'react';
import { api } from '../api/client';
import type { FlatRow, InspectorBuffer } from '../components/workspace/types';
import { useI18n } from '../i18n';
import type {
  AudioTake,
  AudioVariant,
  EffectiveConfig,
  ReadingOverrideRecord,
} from '../types/api';
import type { NotifyFn } from './useToast';

const INSPECTOR_WIDTH_KEY = 'irodori:inspector-width';

function readStoredInspectorWidth(): number {
  try {
    const raw = Number(localStorage.getItem(INSPECTOR_WIDTH_KEY));
    if (Number.isFinite(raw) && raw >= 320 && raw <= 680) return raw;
  } catch {
    // ignore storage errors
  }
  return 430;
}

interface UseWorkspaceInspectorArgs {
  selectedProjectId: string | null;
  activeDcId: string | null;
  activeRow: FlatRow | null;
  queueRevision: number;
  skipLoraOnce: boolean;
  loadDialogues: (pid: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function useWorkspaceInspector({
  selectedProjectId,
  activeDcId,
  activeRow,
  queueRevision,
  skipLoraOnce,
  loadDialogues,
  onNotify,
}: UseWorkspaceInspectorArgs) {
  const { t } = useI18n();
  const [inspectorTab, setInspectorTab] = useState<'takes' | 'settings'>('takes');
  const [effective, setEffective] = useState<EffectiveConfig | null>(null);
  const [takes, setTakes] = useState<AudioTake[]>([]);
  const [variants, setVariants] = useState<AudioVariant[]>([]);
  const [readingOverrides, setReadingOverrides] = useState<ReadingOverrideRecord[]>([]);

  // Resizable Split Pane
  const [inspectorWidth, setInspectorWidth] = useState<number>(() => readStoredInspectorWidth());
  const [resizing, setResizing] = useState(false);

  // Inspector edit buffers + Debounced Auto-save
  const [editExternalId, setEditExternalId] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [editText, setEditText] = useState('');
  const [editTtsText, setEditTtsText] = useState('');
  const [editCaptionMode, setEditCaptionMode] = useState('preset_plus_character_line');
  const [editCaption, setEditCaption] = useState('');
  const [editDurationMode, setEditDurationMode] = useState('auto');
  const [editSpeed, setEditSpeed] = useState<string>('1.0');
  const [editTargetSec, setEditTargetSec] = useState<string>('');
  const [editDictEnabled, setEditDictEnabled] = useState(true);
  const [editApplyToManual, setEditApplyToManual] = useState(true);
  const [editPresetId, setEditPresetId] = useState<string>('');
  const [retakeCandidates, setRetakeCandidates] = useState<number>(1);
  const [saveState, setSaveState] = useState<'idle' | 'dirty' | 'saving' | 'saved'>('idle');

  const isDirtyRef = useRef(false);
  const saveTimerRef = useRef<number | null>(null);
  const bufferRef = useRef<InspectorBuffer | null>(null);
  const onNotifyRef = useRef(onNotify);
  onNotifyRef.current = onNotify;

  const loadInspector = useCallback(
    async (dcId: string | null) => {
      if (!dcId) {
        setEffective(null);
        setTakes([]);
        setVariants([]);
        setReadingOverrides([]);
        return;
      }
      try {
        const [eff, takeList, variantList, overrideList] = await Promise.all([
          api.getEffectiveConfig(dcId, skipLoraOnce ? false : undefined),
          api.listTakes(dcId),
          api.listVariants(dcId),
          api.listReadingOverrides(dcId),
        ]);
        setEffective(eff);
        setTakes(takeList);
        setVariants(variantList);
        setReadingOverrides(overrideList);
      } catch (err) {
        onNotifyRef.current(err instanceof Error ? err.message : String(err), true);
      }
    },
    [skipLoraOnce],
  );

  // Sync bufferRef with current inspector state
  useEffect(() => {
    if (!activeRow) {
      bufferRef.current = null;
      return;
    }
    bufferRef.current = {
      dcId: activeRow.assignment.id,
      dialogueId: activeRow.dialogue.id,
      originalExternalId: activeRow.dialogue.external_id,
      editExternalId,
      originalCategory: activeRow.dialogue.category ?? '',
      editCategory,
      originalText: activeRow.dialogue.text,
      editText,
      editTtsText,
      editCaptionMode,
      editCaption,
      editDurationMode,
      editSpeed,
      editTargetSec,
      editDictEnabled,
      editApplyToManual,
      editPresetId,
    };
  }, [
    activeRow,
    editExternalId,
    editCategory,
    editText,
    editTtsText,
    editCaptionMode,
    editCaption,
    editDurationMode,
    editSpeed,
    editTargetSec,
    editDictEnabled,
    editApplyToManual,
    editPresetId,
  ]);

  const persistBuffer = useCallback(
    async (buf: InspectorBuffer, showToast = false) => {
      setSaveState('saving');
      try {
        const dlgPatch: Record<string, unknown> = {};
        if (buf.editText !== buf.originalText) dlgPatch.text = buf.editText;
        if (buf.editExternalId.trim() !== buf.originalExternalId) {
          dlgPatch.external_id = buf.editExternalId.trim();
        }
        if (buf.editCategory.trim() !== buf.originalCategory) {
          dlgPatch.category = buf.editCategory.trim();
        }
        if (Object.keys(dlgPatch).length > 0) {
          await api.updateDialogue(buf.dialogueId, dlgPatch);
        }
        await api.updateAssignment(buf.dcId, {
          preset_id: buf.editPresetId || null,
          tts_text: buf.editTtsText.trim() || null,
          dictionary_enabled: buf.editDictEnabled,
          apply_dictionary_to_manual_tts: buf.editApplyToManual,
          caption_mode: buf.editCaptionMode,
          caption: buf.editCaption.trim() || null,
          duration_mode: buf.editDurationMode || null,
          speed: buf.editDurationMode === 'speed' ? Number(buf.editSpeed) || 1.0 : null,
          target_seconds: buf.editDurationMode === 'seconds' ? Number(buf.editTargetSec) || null : null,
        });
        isDirtyRef.current = false;
        setSaveState('saved');
        await loadDialogues(selectedProjectId);
        await loadInspector(buf.dcId);
        if (showToast) onNotify(t('workspace.inspector.savedToast'));
      } catch (err) {
        setSaveState('dirty');
        onNotify(err instanceof Error ? err.message : String(err), true);
      }
    },
    [loadDialogues, loadInspector, onNotify, selectedProjectId, t],
  );

  const flushPendingSave = useCallback(() => {
    if (saveTimerRef.current !== null) {
      window.clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    if (isDirtyRef.current && bufferRef.current) {
      const snapshot = { ...bufferRef.current };
      isDirtyRef.current = false;
      void persistBuffer(snapshot, false);
    }
  }, [persistBuffer]);

  const markDirty = useCallback(() => {
    isDirtyRef.current = true;
    setSaveState('dirty');
    if (saveTimerRef.current !== null) {
      window.clearTimeout(saveTimerRef.current);
    }
    saveTimerRef.current = window.setTimeout(() => {
      saveTimerRef.current = null;
      if (isDirtyRef.current && bufferRef.current) {
        void persistBuffer({ ...bufferRef.current }, false);
      }
    }, 700);
  }, [persistBuffer]);

  useEffect(() => {
    return () => {
      if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    };
  }, []);

  // Hydrate inspector fields when active row changes (not while user is editing)
  useEffect(() => {
    if (activeRow) {
      if (!isDirtyRef.current) {
        setEditExternalId(activeRow.dialogue.external_id);
        setEditCategory(activeRow.dialogue.category ?? '');
        setEditText(activeRow.dialogue.text);
        setEditTtsText(activeRow.assignment.tts_text ?? '');
        setEditCaptionMode(activeRow.assignment.caption_mode);
        setEditCaption(activeRow.assignment.caption ?? '');
        setEditDurationMode(activeRow.assignment.duration_mode ?? '');
        setEditSpeed(String(activeRow.assignment.speed ?? 1.0));
        setEditTargetSec(
          activeRow.assignment.target_seconds != null
            ? String(activeRow.assignment.target_seconds)
            : '',
        );
        setEditDictEnabled(activeRow.assignment.dictionary_enabled);
        setEditApplyToManual(activeRow.assignment.apply_dictionary_to_manual_tts);
        setEditPresetId(activeRow.assignment.preset_id ?? '');
        setSaveState('idle');
      }
      void loadInspector(activeRow.assignment.id);
    } else {
      setEffective(null);
      setTakes([]);
      setVariants([]);
      setSaveState('idle');
    }
  }, [activeDcId, queueRevision, skipLoraOnce]);

  // Resizable Split Handle
  const startResize = (e: ReactPointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    setResizing(true);
    const startX = e.clientX;
    const startW = inspectorWidth;

    const onMove = (ev: PointerEvent) => {
      const next = Math.min(680, Math.max(320, startW + (startX - ev.clientX)));
      setInspectorWidth(next);
    };
    const onUp = (ev: PointerEvent) => {
      setResizing(false);
      const finalW = Math.min(680, Math.max(320, startW + (startX - ev.clientX)));
      try {
        localStorage.setItem(INSPECTOR_WIDTH_KEY, String(Math.round(finalW)));
      } catch {
        // ignore
      }
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  return {
    inspectorTab,
    setInspectorTab,
    effective,
    takes,
    variants,
    readingOverrides,
    loadInspector,
    inspectorWidth,
    resizing,
    startResize,
    editExternalId,
    setEditExternalId,
    editCategory,
    setEditCategory,
    editText,
    setEditText,
    editTtsText,
    setEditTtsText,
    editCaptionMode,
    setEditCaptionMode,
    editCaption,
    setEditCaption,
    editDurationMode,
    setEditDurationMode,
    editSpeed,
    setEditSpeed,
    editTargetSec,
    setEditTargetSec,
    editDictEnabled,
    setEditDictEnabled,
    editApplyToManual,
    setEditApplyToManual,
    editPresetId,
    setEditPresetId,
    retakeCandidates,
    setRetakeCandidates,
    saveState,
    isDirtyRef,
    bufferRef,
    persistBuffer,
    flushPendingSave,
    markDirty,
  };
}
