import { useCallback, useEffect, useMemo, useState } from 'react';
import type { MatrixVisibleDialogue } from '../components/ui/CharacterMatrixTable';
import type { FlatRow, VisibleCols, WorkspaceSortBy } from '../components/workspace/types';
import { useI18n } from '../i18n';
import type { Character, Dialogue, DialogueAssignment, Project } from '../types/api';
import { isSystemCharacter } from '../utils/characters';

const VIEW_MODE_KEY_PREFIX = 'irodori:workspace-view-mode:';
const LIST_COLS_KEY = 'irodori:list-columns-v1';

function readStoredViewMode(
  projectId: string | null,
  projectType?: 'video_script' | 'voice_library',
): 'list' | 'matrix' {
  if (projectId) {
    try {
      const saved = localStorage.getItem(`${VIEW_MODE_KEY_PREFIX}${projectId}`);
      if (saved === 'list' || saved === 'matrix') return saved;
    } catch {
      // ignore storage errors
    }
  }
  return projectType === 'voice_library' ? 'matrix' : 'list';
}

function readStoredVisibleCols(): VisibleCols {
  try {
    const raw = localStorage.getItem(LIST_COLS_KEY);
    if (raw) {
      return {
        captionSpeed: true,
        status: true,
        takeCount: true,
        duration: false,
        ...JSON.parse(raw),
      };
    }
  } catch {
    // ignore
  }
  return { captionSpeed: true, status: true, takeCount: true, duration: false };
}

interface UseWorkspaceFiltersArgs {
  projects: Project[];
  selectedProjectId: string | null;
  characters: Character[];
  dialogues: Dialogue[];
}

export function useWorkspaceFilters({
  projects,
  selectedProjectId,
  characters,
  dialogues,
}: UseWorkspaceFiltersArgs) {
  const { locale } = useI18n();
  const selectedProjectObj = projects.find((p) => p.id === selectedProjectId) ?? null;
  const [viewMode, setViewMode] = useState<'list' | 'matrix'>(() =>
    readStoredViewMode(selectedProjectId, selectedProjectObj?.project_type),
  );
  const [search, setSearch] = useState('');
  const [charFilter, setCharFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);
  const [sceneFilter, setSceneFilter] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const [reviewFilter, setReviewFilter] = useState('all');
  const [dictEnabledFilter, setDictEnabledFilter] = useState<'all' | 'on' | 'off'>('all');
  const [stalenessFlagFilter, setStalenessFlagFilter] = useState('all');
  const [sortBy, setSortBy] = useState<WorkspaceSortBy>('order');
  const [colMenuOpen, setColMenuOpen] = useState(false);
  const [visibleCols, setVisibleCols] = useState<VisibleCols>(() => readStoredVisibleCols());

  const toggleVisibleCol = (key: keyof VisibleCols) => {
    setVisibleCols((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      try {
        localStorage.setItem(LIST_COLS_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  };

  useEffect(() => {
    const proj = projects.find((p) => p.id === selectedProjectId);
    setViewMode(readStoredViewMode(selectedProjectId, proj?.project_type));
    setCategoryFilter('all');
  }, [selectedProjectId, projects]);

  const handleSetViewMode = (mode: 'list' | 'matrix') => {
    setViewMode(mode);
    if (selectedProjectId) {
      try {
        localStorage.setItem(`${VIEW_MODE_KEY_PREFIX}${selectedProjectId}`, mode);
      } catch {
        // ignore storage errors
      }
    }
  };

  const resetAdvancedFilters = () => {
    setSceneFilter('');
    setTagFilter('');
    setReviewFilter('all');
    setDictEnabledFilter('all');
    setStalenessFlagFilter('all');
    setSortBy('order');
  };

  const dialogueOrderMap = useMemo(() => {
    const map = new Map<string, number>();
    dialogues.forEach((d, idx) => {
      map.set(d.id, d.order_index ?? idx + 1);
    });
    return map;
  }, [dialogues]);

  const flatRows: FlatRow[] = useMemo(() => {
    const out: FlatRow[] = [];
    for (const d of dialogues) {
      for (const a of d.assignments) {
        out.push({ dialogue: d, assignment: a });
      }
    }
    return out;
  }, [dialogues]);

  const availableCategories = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const d of dialogues) {
      const c = (d.category ?? '').trim();
      if (c && !seen.has(c)) {
        seen.add(c);
        out.push(c);
      }
    }
    return out;
  }, [dialogues]);

  const categoryCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const d of dialogues) {
      const c = (d.category ?? '').trim();
      if (c) counts.set(c, (counts.get(c) ?? 0) + 1);
    }
    return counts;
  }, [dialogues]);

  const matchesStatusFilter = useCallback(
    (assignment: DialogueAssignment) => {
      if (statusFilter === 'all') return true;
      if (statusFilter === 'needs_retake') return assignment.review_status === 'needs_retake';
      if (statusFilter === 'adopted') return assignment.review_status === 'adopted';
      if (statusFilter === 'stale') return (assignment.staleness_flags?.length ?? 0) > 0;
      return assignment.generation_status === statusFilter;
    },
    [statusFilter],
  );

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const scQ = sceneFilter.trim().toLowerCase();
    const tgQ = tagFilter.trim().toLowerCase();
    const base = flatRows.filter(({ dialogue, assignment }) => {
      if (charFilter !== 'all' && assignment.character_id !== charFilter) return false;
      if (categoryFilter !== 'all' && (dialogue.category ?? '').trim() !== categoryFilter) {
        return false;
      }
      if (!matchesStatusFilter(assignment)) return false;
      if (scQ && !(dialogue.scene_id ?? '').toLowerCase().includes(scQ)) return false;
      if (tgQ && !(dialogue.tags ?? []).some((t) => t.toLowerCase().includes(tgQ))) return false;
      if (reviewFilter !== 'all' && assignment.review_status !== reviewFilter) return false;
      if (dictEnabledFilter === 'on' && !assignment.dictionary_enabled) return false;
      if (dictEnabledFilter === 'off' && assignment.dictionary_enabled) return false;
      if (
        stalenessFlagFilter !== 'all' &&
        !(assignment.staleness_flags ?? []).includes(stalenessFlagFilter)
      ) {
        return false;
      }
      if (q) {
        const hay =
          `${dialogue.external_id} ${dialogue.category} ${dialogue.scene_id} ${dialogue.text} ${assignment.character_name} ${assignment.caption ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortBy === 'order') return base;
    const copy = [...base];
    copy.sort((a, b) => {
      if (sortBy === 'external_id') {
        return (a.dialogue.external_id || '').localeCompare(b.dialogue.external_id || '', locale, {
          numeric: true,
        });
      }
      if (sortBy === 'character') {
        return a.assignment.character_name.localeCompare(b.assignment.character_name, locale);
      }
      if (sortBy === 'status') {
        return a.assignment.generation_status.localeCompare(b.assignment.generation_status);
      }
      if (sortBy === 'duration_desc') {
        return (b.assignment.playable_duration_ms ?? 0) - (a.assignment.playable_duration_ms ?? 0);
      }
      if (sortBy === 'duration_asc') {
        return (a.assignment.playable_duration_ms ?? 0) - (b.assignment.playable_duration_ms ?? 0);
      }
      return 0;
    });
    return copy;
  }, [
    flatRows,
    search,
    charFilter,
    categoryFilter,
    matchesStatusFilter,
    sceneFilter,
    tagFilter,
    reviewFilter,
    dictEnabledFilter,
    stalenessFlagFilter,
    sortBy,
    locale,
  ]);

  const matrixVisibleCharacters = useMemo(() => {
    const usedCharIds = new Set<string>();
    for (const d of dialogues) {
      for (const a of d.assignments) {
        usedCharIds.add(a.character_id);
      }
    }
    if (charFilter !== 'all') {
      return characters.filter((c) => c.id === charFilter);
    }
    return characters.filter((c) => !isSystemCharacter(c) || usedCharIds.has(c.id));
  }, [characters, charFilter, dialogues]);

  const matrixRows: MatrixVisibleDialogue[] = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out: MatrixVisibleDialogue[] = [];
    for (const d of dialogues) {
      if (categoryFilter !== 'all' && (d.category ?? '').trim() !== categoryFilter) {
        continue;
      }
      const byChar = new Map<string, DialogueAssignment>();
      for (const a of d.assignments) {
        byChar.set(a.character_id, a);
      }
      if (q) {
        const dlgHay = `${d.external_id} ${d.category} ${d.text}`.toLowerCase();
        const assignMatch = d.assignments.some((a) =>
          `${a.character_name} ${a.caption ?? ''}`.toLowerCase().includes(q),
        );
        if (!dlgHay.includes(q) && !assignMatch) continue;
      }
      if (statusFilter !== 'all') {
        const hasMatchInVisibleChars = matrixVisibleCharacters.some((c) => {
          const a = byChar.get(c.id);
          return a ? matchesStatusFilter(a) : false;
        });
        if (!hasMatchInVisibleChars) continue;
      }
      out.push({ dialogue: d, assignmentsByCharId: byChar });
    }
    return out;
  }, [dialogues, categoryFilter, search, statusFilter, matrixVisibleCharacters, matchesStatusFilter]);

  const ungeneratedIds = useMemo(
    () =>
      filteredRows
        .filter((r) => r.assignment.generation_status === 'not_generated')
        .map((r) => r.assignment.id),
    [filteredRows],
  );

  const staleCount = useMemo(
    () => flatRows.filter((r) => (r.assignment.staleness_flags?.length ?? 0) > 0).length,
    [flatRows],
  );

  return {
    viewMode,
    handleSetViewMode,
    search,
    setSearch,
    charFilter,
    setCharFilter,
    categoryFilter,
    setCategoryFilter,
    statusFilter,
    setStatusFilter,
    showAdvancedFilters,
    setShowAdvancedFilters,
    sceneFilter,
    setSceneFilter,
    tagFilter,
    setTagFilter,
    reviewFilter,
    setReviewFilter,
    dictEnabledFilter,
    setDictEnabledFilter,
    stalenessFlagFilter,
    setStalenessFlagFilter,
    sortBy,
    setSortBy,
    colMenuOpen,
    setColMenuOpen,
    visibleCols,
    toggleVisibleCol,
    resetAdvancedFilters,
    dialogueOrderMap,
    flatRows,
    availableCategories,
    categoryCounts,
    filteredRows,
    matrixVisibleCharacters,
    matrixRows,
    ungeneratedIds,
    staleCount,
  };
}
