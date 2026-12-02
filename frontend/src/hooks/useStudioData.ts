import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import type { Character, DiagnosticsResponse, Project } from '../types/api';
import type { NotifyFn } from './useToast';

const LAST_PROJECT_STORAGE_KEY = 'irodori:selected-project-id';

function readStoredProjectId(): string | null {
  try {
    return localStorage.getItem(LAST_PROJECT_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function useStudioData(notify: NotifyFn) {
  const { locale } = useI18n();
  const prevLocaleRef = useRef(locale);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(() =>
    readStoredProjectId(),
  );
  const [characters, setCharacters] = useState<Character[]>([]);
  const [diagnostics, setDiagnostics] = useState<DiagnosticsResponse | null>(null);

  useEffect(() => {
    try {
      if (selectedProjectId) {
        localStorage.setItem(LAST_PROJECT_STORAGE_KEY, selectedProjectId);
      } else {
        localStorage.removeItem(LAST_PROJECT_STORAGE_KEY);
      }
    } catch {
      // ignore storage errors
    }
  }, [selectedProjectId]);

  const refreshProjects = useCallback(async () => {
    const list = await api.listProjects();
    setProjects(list);
    setSelectedProjectId((cur) => {
      if (cur && list.some((p) => p.id === cur)) return cur;
      const stored = readStoredProjectId();
      if (stored && list.some((p) => p.id === stored)) return stored;
      return list[0]?.id ?? null;
    });
  }, []);

  const refreshCharacters = useCallback(async () => {
    setCharacters(await api.listCharacters({ includeSystem: true }));
  }, []);

  const refreshDiagnostics = useCallback(async (probe = false) => {
    setDiagnostics(await api.getDiagnostics(probe));
  }, []);

  useEffect(() => {
    void Promise.all([refreshProjects(), refreshCharacters(), refreshDiagnostics(false)]).catch(
      (err) => notify(err instanceof Error ? err.message : String(err), true),
    );
  }, [notify, refreshProjects, refreshCharacters, refreshDiagnostics]);

  // Refresh diagnostics when user switches UI language so backend notes update in-place
  useEffect(() => {
    if (prevLocaleRef.current === locale) return;
    prevLocaleRef.current = locale;
    void refreshDiagnostics(false).catch(() => {});
  }, [locale, refreshDiagnostics]);

  const selectedProject = projects.find((p) => p.id === selectedProjectId) ?? null;

  return {
    projects,
    setProjects,
    selectedProjectId,
    setSelectedProjectId,
    selectedProject,
    characters,
    diagnostics,
    refreshProjects,
    refreshCharacters,
    refreshDiagnostics,
  };
}
