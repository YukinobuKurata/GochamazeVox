import { useMemo, useState } from 'react';
import { DictionaryView } from './components/DictionaryView';
import { LibraryView } from './components/LibraryView';
import { PresetsView } from './components/PresetsView';
import { QueueView } from './components/QueueView';
import { SettingsView } from './components/SettingsView';
import { WorkspaceView } from './components/WorkspaceView';
import { AppTopbar, type TabKey } from './components/app/AppTopbar';
import { ProjectModals } from './components/app/ProjectModals';
import { ToastBanner } from './components/app/ToastBanner';
import { QuickSynthesizeModal } from './components/ui/QuickSynthesizeModal';
import { useProjectModals } from './hooks/useProjectModals';
import { useStudioData } from './hooks/useStudioData';
import { useStudioEvents } from './hooks/useStudioEvents';
import { useThemePreference } from './hooks/useThemePreference';
import { useToast } from './hooks/useToast';
import { EnsureI18nProvider } from './i18n';
import { splitCharacters } from './utils/characters';

function AppShell() {
  const [tab, setTab] = useState<TabKey>('workspace');
  const [showQuickModal, setShowQuickModal] = useState(false);
  const [quickRevision, setQuickRevision] = useState(0);
  const { toast, notify, dismissToast } = useToast();
  const {
    themePref,
    systemTheme,
    resolvedTheme,
    handleSetTheme,
    handleQuickToggleTheme,
  } = useThemePreference();
  const { queueSummary, queueRevision, activeJobs, sessionTotal, sessionCurrent } =
    useStudioEvents();
  const {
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
  } = useStudioData(notify);

  const projectModals = useProjectModals({
    selectedProject,
    setProjects,
    setSelectedProjectId,
    refreshProjects,
    refreshCharacters,
    onSelectWorkspaceTab: () => setTab('workspace'),
    notify,
  });

  const { userCharacters } = useMemo(() => splitCharacters(characters), [characters]);

  return (
    <div className="app-shell">
      <AppTopbar
        tab={tab}
        onChangeTab={setTab}
        projects={projects}
        selectedProjectId={selectedProjectId}
        selectedProject={selectedProject}
        onSelectProject={setSelectedProjectId}
        characterCount={userCharacters.length}
        diagnostics={diagnostics}
        queueSummary={queueSummary}
        activeJobs={activeJobs}
        sessionCurrent={sessionCurrent}
        sessionTotal={sessionTotal}
        themePref={themePref}
        resolvedTheme={resolvedTheme}
        onQuickToggleTheme={handleQuickToggleTheme}
        onOpenQuickGen={() => setShowQuickModal(true)}
        onOpenNewProject={() => projectModals.setShowNewProjModal(true)}
        onOpenEditProject={projectModals.openEditProjectModal}
        onOpenDuplicateProject={projectModals.openDuplicateProjectModal}
        onOpenOutputFolder={() => void projectModals.handleOpenProjectOutputFolder()}
        onOpenBackupProject={projectModals.openBackupProjectModal}
        onExportProject={() => void projectModals.handleExportProject()}
        onOpenImportProject={() => void projectModals.handleOpenImportProjectDialog()}
        onOpenDeleteProject={() => projectModals.setShowDeleteProjModal(true)}
      />

      <ToastBanner toast={toast} onDismiss={dismissToast} />

      <main className="main-area">
        {tab === 'workspace' && (
          <WorkspaceView
            projects={projects}
            selectedProjectId={selectedProjectId}
            onSelectProject={setSelectedProjectId}
            onRefreshProjects={refreshProjects}
            onRefreshCharacters={refreshCharacters}
            onGoPresets={() => setTab('presets')}
            onGoSettings={() => setTab('settings')}
            characters={characters}
            diagnostics={diagnostics}
            queueSummary={queueSummary}
            queueRevision={queueRevision + quickRevision}
            onNotify={notify}
          />
        )}
        {tab === 'library' && (
          <LibraryView
            projects={projects}
            characters={characters}
            onRefreshCharacters={refreshCharacters}
            onNotify={notify}
          />
        )}
        {tab === 'presets' && (
          <PresetsView
            characters={characters}
            diagnostics={diagnostics}
            onRefreshCharacters={refreshCharacters}
            onNotify={notify}
          />
        )}
        {tab === 'dictionary' && (
          <DictionaryView
            characters={characters}
            projects={projects}
            selectedProjectId={selectedProjectId}
            onNotify={notify}
          />
        )}
        {tab === 'queue' && (
          <QueueView summary={queueSummary} queueRevision={queueRevision} onNotify={notify} />
        )}
        {tab === 'settings' && (
          <SettingsView
            diagnostics={diagnostics}
            activeJobsCount={activeJobs}
            themePref={themePref}
            systemTheme={systemTheme}
            onChangeTheme={handleSetTheme}
            onRefreshDiagnostics={refreshDiagnostics}
            onDataRestored={async (newProjectId) => {
              await Promise.all([refreshProjects(), refreshCharacters()]);
              if (newProjectId) {
                setSelectedProjectId(newProjectId);
              }
            }}
            onNotify={notify}
          />
        )}
      </main>

      <ProjectModals selectedProject={selectedProject} modals={projectModals} />
      <QuickSynthesizeModal
        open={showQuickModal}
        projects={projects}
        selectedProjectId={selectedProjectId}
        characters={characters}
        diagnostics={diagnostics}
        onClose={() => setShowQuickModal(false)}
        onPromotedToProject={async (projectId) => {
          await refreshProjects();
          setSelectedProjectId(projectId);
          setQuickRevision((n) => n + 1);
        }}
        onPromotedToReference={async () => {
          await refreshCharacters();
        }}
        onNotify={notify}
      />
    </div>
  );
}

export function App() {
  return (
    <EnsureI18nProvider>
      <AppShell />
    </EnsureI18nProvider>
  );
}
