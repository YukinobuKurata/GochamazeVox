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
import type { DiagnosticsResponse, Project, QueueSummary } from '../../types/api';
import type { ResolvedTheme, ThemePreference } from '../../utils/theme';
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
            aria-label="プロジェクト切替"
            value={selectedProjectId ?? ''}
            onChange={(e) => {
              onSelectProject(e.target.value);
              if (tab !== 'workspace') onChangeTab('workspace');
            }}
          >
            {projects.length === 0 ? (
              <option value="">プロジェクトなし</option>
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
            title="新規プロジェクト作成"
            aria-label="新規プロジェクト作成"
            onClick={onOpenNewProject}
          >
            <Plus size={13} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="プロジェクト名・情報を変更"
            aria-label="プロジェクト名・情報を変更"
            onClick={onOpenEditProject}
          >
            <Pencil size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="このプロジェクトを複製（セリフ・設定を引き継いで新規作成）"
            aria-label="プロジェクトを複製"
            onClick={onOpenDuplicateProject}
          >
            <Copy size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="このプロジェクトの音声出力フォルダをエクスプローラーで開く"
            aria-label="プロジェクトの音声出力フォルダを開く"
            onClick={onOpenOutputFolder}
          >
            <FolderOpen size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="このプロジェクトを ZIP バックアップ（メタデータ／生成 WAV 選択可）"
            aria-label="プロジェクトを ZIP バックアップ"
            onClick={onOpenBackupProject}
          >
            <Archive size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="このプロジェクトを JSON エクスポート"
            aria-label="プロジェクトをエクスポート"
            onClick={onExportProject}
          >
            <Download size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            title="JSON ファイルからプロジェクトをインポート"
            aria-label="プロジェクトをインポート"
            onClick={onOpenImportProject}
          >
            <Upload size={12} />
          </button>
          <button
            type="button"
            className="small icon-btn"
            disabled={!selectedProject}
            title="このプロジェクトを削除（生成済み音声ファイルは保持されます）"
            aria-label="プロジェクトを削除"
            onClick={onOpenDeleteProject}
          >
            <Trash2 size={12} />
          </button>
        </div>
      </div>

      <nav className="nav-tabs" aria-label="メインナビゲーション">
        <button
          type="button"
          className={`nav-tab ${tab === 'workspace' ? 'active' : ''}`}
          onClick={() => onChangeTab('workspace')}
        >
          <Mic2 size={13} /> セリフ・音声生成
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'library' ? 'active' : ''}`}
          onClick={() => onChangeTab('library')}
        >
          <Library size={13} /> 素材ライブラリ
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'presets' ? 'active' : ''}`}
          onClick={() => onChangeTab('presets')}
        >
          <Users size={13} /> プリセット ({characterCount})
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'dictionary' ? 'active' : ''}`}
          onClick={() => onChangeTab('dictionary')}
        >
          <BookOpen size={13} /> 読み上げ辞書
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === 'queue' ? 'active' : ''}`}
          onClick={() => onChangeTab('queue')}
        >
          <ListOrdered size={13} /> キュー
          {activeJobs > 0 && (
            <span
              className="badge badge-running"
              title={`現在の進捗: ${sessionCurrent} / ${sessionTotal} 件（生成中 ${queueSummary?.running ?? 0}・待機 ${queueSummary?.queued ?? 0}）`}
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
          <Settings size={13} /> 設定・診断
        </button>
      </nav>

      <div className="status-strip">
        <div className="telemetry-pill" title="音声生成エンジン・VRAM状態">
          <span
            className={`status-dot ${queueSummary?.engine?.worker_running ? 'online' : ''}`}
            aria-hidden="true"
          />
          <Cpu size={12} />
          <span>
            {queueSummary?.engine?.loaded_model
              ? queueSummary.engine.loaded_model.split('/').pop()
              : '待機中'}
          </span>
          {vram?.cuda_available && vram.allocated_mib != null && (
            <span className="mono muted">
              {Math.round(vram.allocated_mib)}/{Math.round(vram.total_mib ?? 0)}M
            </span>
          )}
        </div>
        <QuickThemeToggle
          preference={themePref}
          resolved={resolvedTheme}
          onQuickToggle={onQuickToggleTheme}
        />
      </div>
    </header>
  );
}
