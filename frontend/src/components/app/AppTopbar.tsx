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
  Pencil,
  Plus,
  Settings,
  Trash2,
  Upload,
  Users,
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

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="topbar-brand">
          <span className="brand-mark" aria-hidden="true">
            <Mic2 size={13} />
          </span>
          <span>{diagnostics?.app_name ?? 'GochamazeVox'}</span>
          {queueSummary?.engine?.is_mock && (
            <span className="badge badge-warn">MOCK</span>
          )}
        </div>

        {/* Integrated Project Switcher + Rename / Export / Import in Topbar */}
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
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.editProject')}
            aria-label={t('topbar.editProject')}
            onClick={onOpenEditProject}
          >
            <Pencil size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.duplicateProjectTitle')}
            aria-label={t('topbar.duplicateProjectAria')}
            onClick={onOpenDuplicateProject}
          >
            <Copy size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.openOutputFolderTitle')}
            aria-label={t('topbar.openOutputFolderAria')}
            onClick={onOpenOutputFolder}
          >
            <FolderOpen size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.backupProjectTitle')}
            aria-label={t('topbar.backupProjectAria')}
            onClick={onOpenBackupProject}
          >
            <Archive size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.exportProjectTitle')}
            aria-label={t('topbar.exportProjectAria')}
            onClick={onExportProject}
          >
            <Download size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            title={t('topbar.importProjectTitle')}
            aria-label={t('topbar.importProjectAria')}
            onClick={onOpenImportProject}
          >
            <Upload size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title={t('topbar.deleteProjectTitle')}
            aria-label={t('topbar.deleteProjectAria')}
            onClick={onOpenDeleteProject}
          >
            <Trash2 size={12} />
          </button>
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
        <div className="telemetry-pill" title={t('topbar.telemetryTitle')}>
          <span
            className={`status-dot ${queueSummary?.engine?.worker_running ? 'online' : ''}`}
            aria-hidden="true"
          />
          <Cpu size={12} />
          <span>
            {queueSummary?.engine?.loaded_model
              ? queueSummary.engine.loaded_model.split('/').pop()
              : t('topbar.engineIdle')}
          </span>
          {vram?.cuda_available && vram.allocated_mib != null && (
            <span className="mono muted">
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
