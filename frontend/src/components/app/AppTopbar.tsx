import { useEffect, useRef, useState } from 'react';
import {
  Archive,
  BookOpen,
  Copy,
  Cpu,
  Download,
  FolderOpen,
  Library,
  ListOrdered,
  Mic2,
  MoreHorizontal,
  Pencil,
  Plus,
  Settings,
  Trash2,
  Upload,
  Users,
  Zap,
} from 'lucide-react';
import { useI18n } from '../../i18n';
import type { DiagnosticsResponse, Project, QueueSummary } from '../../types/api';
import type { ResolvedTheme, ThemePreference } from '../../utils/theme';
import { QuickLanguageToggle } from '../ui/LanguageToggle';
import { QuickThemeToggle } from '../ui/ThemeToggle';

export type TabKey = 'workspace' | 'library' | 'presets' | 'dictionary' | 'queue' | 'settings';

interface AppTopbarProps {
  tab: TabKey;
  onChangeTab: (tab: TabKey) => void;
  projects: Project[];
  selectedProjectId: string | null;
  selectedProject: Project | null;
  onSelectProject: (projectId: string) => void;
  characterCount: number;
  diagnostics: DiagnosticsResponse | null;
  queueSummary: QueueSummary | null;
  activeJobs: number;
  sessionCurrent: number;
  sessionTotal: number;
  themePref: ThemePreference;
  resolvedTheme: ResolvedTheme;
  onQuickToggleTheme: () => void;
  onOpenQuickGen: () => void;
  onOpenNewProject: () => void;
  onOpenEditProject: () => void;
  onOpenDuplicateProject: () => void;
  onOpenOutputFolder: () => void;
  onOpenBackupProject: () => void;
  onExportProject: () => void;
  onOpenImportProject: () => void;
  onOpenDeleteProject: () => void;
}

export function AppTopbar({
  tab,
  onChangeTab,
  projects,
  selectedProjectId,
  selectedProject,
  onSelectProject,
  characterCount,
  diagnostics,
  queueSummary,
  activeJobs,
  sessionCurrent,
  sessionTotal,
  themePref,
  resolvedTheme,
  onQuickToggleTheme,
  onOpenQuickGen,
  onOpenNewProject,
  onOpenEditProject,
  onOpenDuplicateProject,
  onOpenOutputFolder,
  onOpenBackupProject,
  onExportProject,
  onOpenImportProject,
  onOpenDeleteProject,
}: AppTopbarProps) {
  const { t } = useI18n();
  const vram = queueSummary?.engine?.vram;
  const [projMenuOpen, setProjMenuOpen] = useState(false);
  const projMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!projMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (projMenuRef.current && !projMenuRef.current.contains(e.target as Node)) {
        setProjMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setProjMenuOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [projMenuOpen]);

  const runMenuAction = (fn: () => void) => {
    setProjMenuOpen(false);
    fn();
  };

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="topbar-brand">
          <span className="brand-mark" aria-hidden="true">
            <Mic2 size={13} />
          </span>
          <span>{diagnostics?.app_name ?? 'GochamazeVox'}</span>
          {queueSummary?.engine?.is_mock && <span className="badge badge-warn">MOCK</span>}
        </div>

        {/* Integrated Project Switcher + Compact Actions Menu */}
        <div className="topbar-project">
          <select
            aria-label={t('topbar.projectSwitcherAria')}
            value={selectedProjectId ?? ''}
            onChange={(e) => {
              onSelectProject(e.target.value);
              if (tab !== 'workspace') onChangeTab('workspace');
            }}
          >
            {projects.length === 0 ? (
              <option value="">{t('topbar.noProjects')}</option>
            ) : (
              projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))
            )}
          </select>
          <button
            type="button"
            className="small icon-btn"
            title={t('topbar.newProject')}
            aria-label={t('topbar.newProject')}
            onClick={onOpenNewProject}
          >
            <Plus size={13} />
          </button>

          <div className="popover-anchor topbar-project-actions" ref={projMenuRef}>
            <button
              type="button"
              className="small icon-btn"
              title={t('topbar.projectActionsMenuTitle')}
              aria-label={t('topbar.projectActionsMenuAria')}
              aria-expanded={projMenuOpen}
              onClick={() => setProjMenuOpen((v) => !v)}
            >
              <MoreHorizontal size={13} />
            </button>
            {projMenuOpen && (
              <div className="studio-menu-dropdown topbar-project-menu">
                <button
                  type="button"
                  className="studio-menu-item"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onOpenEditProject)}
                >
                  <Pencil size={12} /> {t('topbar.editProject')}
                </button>
                <button
                  type="button"
                  className="studio-menu-item"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onOpenDuplicateProject)}
                >
                  <Copy size={12} /> {t('topbar.duplicateProjectAria')}
                </button>
                <button
                  type="button"
                  className="studio-menu-item"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onOpenOutputFolder)}
                >
                  <FolderOpen size={12} /> {t('topbar.openOutputFolderAria')}
                </button>
                <button
                  type="button"
                  className="studio-menu-item"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onOpenBackupProject)}
                >
                  <Archive size={12} /> {t('topbar.backupProjectAria')}
                </button>
                <button
                  type="button"
                  className="studio-menu-item"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onExportProject)}
                >
                  <Download size={12} /> {t('topbar.exportProjectAria')}
                </button>
                <button
                  type="button"
                  className="studio-menu-item"
                  onClick={() => runMenuAction(onOpenImportProject)}
                >
                  <Upload size={12} /> {t('topbar.importProjectAria')}
                </button>
                <div className="topbar-project-menu-divider" aria-hidden="true" />
                <button
                  type="button"
                  className="studio-menu-item danger"
                  disabled={!selectedProject}
                  onClick={() => runMenuAction(onOpenDeleteProject)}
                >
                  <Trash2 size={12} /> {t('topbar.deleteProjectAria')}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <nav className="nav-tabs" aria-label={t('topbar.mainNavAria')}>
        <button
          type="button"
          className={`nav-tab ${tab === 'workspace' ? 'active' : ''}`}
          onClick={() => onChangeTab('workspace')}
        >
          <Mic2 size={13} /> {t('topbar.tab.workspace')}
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'library' ? 'active' : ''}`}
          onClick={() => onChangeTab('library')}
        >
          <Library size={13} /> {t('topbar.tab.library')}
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'presets' ? 'active' : ''}`}
          onClick={() => onChangeTab('presets')}
        >
          <Users size={13} /> {t('topbar.tab.presets', { count: characterCount })}
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'dictionary' ? 'active' : ''}`}
          onClick={() => onChangeTab('dictionary')}
        >
          <BookOpen size={13} /> {t('topbar.tab.dictionary')}
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'queue' ? 'active' : ''}`}
          onClick={() => onChangeTab('queue')}
        >
          <ListOrdered size={13} /> {t('topbar.tab.queue')}
          {activeJobs > 0 && (
            <span
              className="badge badge-running"
              title={t('topbar.queueProgressTitle', {
                current: sessionCurrent,
                total: sessionTotal,
                running: queueSummary?.running ?? 0,
                queued: queueSummary?.queued ?? 0,
              })}
            >
              {sessionCurrent}/{sessionTotal}
            </span>
          )}
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'settings' ? 'active' : ''}`}
          onClick={() => onChangeTab('settings')}
        >
          <Settings size={13} /> {t('topbar.tab.settings')}
        </button>
      </nav>

      <div className="status-strip">
        <button
          type="button"
          className="small quick-gen-btn"
          title={t('topbar.quickGenTitle')}
          aria-label={t('topbar.quickGenLabel')}
          onClick={onOpenQuickGen}
        >
          <Zap size={12} />
          <span className="quick-gen-label">{t('topbar.quickGenLabel')}</span>
        </button>
        <div className="telemetry-pill" title={t('topbar.telemetryTitle')}>
          <span
            className={`status-dot ${queueSummary?.engine?.worker_running ? 'online' : ''}`}
            aria-hidden="true"
          />
          <Cpu size={12} />
          <span className="telemetry-model">
            {queueSummary?.engine?.loaded_model
              ? queueSummary.engine.loaded_model.split('/').pop()
              : t('topbar.engineIdle')}
          </span>
          {vram?.cuda_available && vram.allocated_mib != null && (
            <span className="mono muted telemetry-vram">
              {Math.round(vram.allocated_mib)}/{Math.round(vram.total_mib ?? 0)}M
            </span>
          )}
        </div>
        <QuickLanguageToggle />
        <QuickThemeToggle
          preference={themePref}
          resolved={resolvedTheme}
          onQuickToggle={onQuickToggleTheme}
        />
      </div>
    </header>
  );
}
