import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import {
  Activity,
  ChevronRight,
  Cpu,
  Download,
  FileSpreadsheet,
  FolderOpen,
  KeyRound,
  LogIn,
  LogOut,
  RotateCw,
  Save,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import type { DiagnosticsResponse, GoogleSheetsStatus } from '../types/api';
import {
  FILENAME_PLACEHOLDER_FALLBACK,
  buildTimestampedExportFilename,
  downloadJsonFile,
  renderFilenameTemplatePreview,
} from '../utils/format';
import type { ResolvedTheme, ThemePreference } from '../utils/theme';
import { BackupRestoreCard } from './ui/BackupRestoreCard';
import { MaintenanceCard } from './ui/MaintenanceCard';
import { ModalDialog } from './ui/ModalDialog';
import { ThemePreferenceSelector } from './ui/ThemeToggle';

interface SettingsViewProps {
  diagnostics: DiagnosticsResponse | null;
  activeJobsCount?: number;
  themePref: ThemePreference;
  systemTheme: ResolvedTheme;
  onChangeTheme: (pref: ThemePreference) => void;
  onRefreshDiagnostics: (probe?: boolean) => Promise<void>;
  onDataRestored?: (newProjectId?: string) => Promise<void> | void;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function SettingsView({
  diagnostics,
  activeJobsCount = 0,
  themePref,
  systemTheme,
  onChangeTheme,
  onRefreshDiagnostics,
  onDataRestored,
  onNotify,
}: SettingsViewProps) {
  const [settings, setSettings] = useState<Record<string, unknown>>({});
  const [probing, setProbing] = useState(false);
  const [showRestartModal, setShowRestartModal] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [restartStatusText, setRestartStatusText] = useState('');
  const takeInputRef = useRef<HTMLInputElement | null>(null);
  const exportInputRef = useRef<HTMLInputElement | null>(null);
  const settingsImportInputRef = useRef<HTMLInputElement | null>(null);
  const [importPreview, setImportPreview] = useState<{
    payload: Record<string, unknown>;
    takeTemplate: string;
    exportTemplate: string;
    hasTheme: boolean;
    pathCount: number;
  } | null>(null);
  const [includeNaming, setIncludeNaming] = useState(true);
  const [includeEngine, setIncludeEngine] = useState(true);
  const [includePaths, setIncludePaths] = useState(true);
  const [importingSettings, setImportingSettings] = useState(false);

  // Google Sheets Read-Only OAuth2 integration state
  const [gsStatus, setGsStatus] = useState<GoogleSheetsStatus | null>(null);
  const [gsBusy, setGsBusy] = useState(false);

  const placeholders = diagnostics?.filename_placeholders ?? FILENAME_PLACEHOLDER_FALLBACK;
  const takePlaceholders = placeholders.filter((p) => p.targets.includes('take'));
  const exportPlaceholders = placeholders.filter((p) => p.targets.includes('export'));

  const insertPlaceholder = (
    field: 'take_filename_template' | 'export_filename_template',
    token: string,
    inputEl: HTMLInputElement | null,
    fallbackDefault: string,
  ) => {
    const current = String(settings[field] ?? fallbackDefault);
    const start = inputEl?.selectionStart ?? current.length;
    const end = inputEl?.selectionEnd ?? current.length;
    const next = current.slice(0, start) + token + current.slice(end);
    setSettings((s) => ({ ...s, [field]: next }));
    window.requestAnimationFrame(() => {
      if (inputEl) {
        inputEl.focus();
        const pos = start + token.length;
        inputEl.setSelectionRange(pos, pos);
      }
    });
  };

  useEffect(() => {
    void (async () => {
      const [s, gs] = await Promise.all([
        api.getSettings(),
        api.getGoogleSheetsStatus().catch(() => null),
      ]);
      setSettings(s);
      if (gs) setGsStatus(gs);
    })();
  }, []);

  // Poll Google OAuth flow status while browser login is pending
  useEffect(() => {
    if (!gsStatus || gsStatus.auth_flow_status !== 'pending') return;
    const timer = window.setInterval(() => {
      void api
        .getGoogleSheetsStatus()
        .then((next) => {
          setGsStatus(next);
          if (next.auth_flow_status === 'completed' && next.connected) {
            onNotify('Google スプレッドシートとの読み取り専用連携が完了しました。');
          } else if (next.auth_flow_status === 'error' && next.auth_flow_error) {
            onNotify(`Google 認証エラー: ${next.auth_flow_error}`, true);
          }
        })
        .catch(() => {
          // ignore transient poll errors
        });
    }, 1500);
    return () => window.clearInterval(timer);
  }, [gsStatus, onNotify]);

  const handleRegisterGoogleClientSecret = async () => {
    setGsBusy(true);
    try {
      const res = await api.registerGoogleSheetsCredentials({ use_native_dialog: true });
      setGsStatus(res.status);
      if (!res.cancelled) {
        onNotify('Google OAuth クライアント JSON（client_secret.json）を登録しました。');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setGsBusy(false);
    }
  };

  const handleStartGoogleAuth = async () => {
    setGsBusy(true);
    try {
      const next = await api.startGoogleSheetsAuth();
      setGsStatus(next);
      onNotify('ブラウザで Google ログイン画面を開きました（読み取り専用権限のみ）。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setGsBusy(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    setGsBusy(true);
    try {
      const next = await api.disconnectGoogleSheets();
      setGsStatus(next);
      onNotify('Google スプレッドシート連携を解除しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setGsBusy(false);
    }
  };

  const handleSave = async () => {
    try {
      const updated = await api.updateSettings(settings);
      setSettings(updated);
      await onRefreshDiagnostics(false);
      onNotify('設定を保存しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleExportSettings = async () => {
    try {
      const saved = await api.updateSettings(settings);
      setSettings(saved);
      const exported = await api.exportSettings();
      const payload = { ...exported, ui_theme: themePref };
      const filename = buildTimestampedExportFilename(
        'irodori-settings',
        '.irodori-settings.json',
        'irodori-settings',
      );
      try {
        const res = await api.saveJsonDialog(
          'settings',
          filename,
          payload,
          'アプリ設定 JSON を保存',
        );
        if (res.cancelled) return;
        onNotify(
          `設定を保存しました（${res.saved_path}）。`,
          false,
          res.saved_path
            ? {
                label: 'フォルダを開く',
                onClick: () => {
                  void api.openFolder(res.saved_path!).catch((err) => {
                    onNotify(err instanceof Error ? err.message : String(err), true);
                  });
                },
              }
            : undefined,
        );
      } catch {
        downloadJsonFile(payload, filename);
        onNotify(`設定をエクスポートしました（${filename}）。`);
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const prepareSettingsImport = (parsed: Record<string, unknown>) => {
    if (
      parsed.export_type !== 'irodori_settings' ||
      typeof parsed.settings !== 'object' ||
      !parsed.settings
    ) {
      onNotify('Irodori 設定形式の JSON ファイルではありません。', true);
      return;
    }
    const s = parsed.settings as Record<string, unknown>;
    const pathKeys = [
      'irodori_tts_dir',
      'irodori_python_path',
      'speaker_inversion_dir',
      'lora_dir',
      'reference_audio_dirs',
      'character_image_dirs',
      'allowed_asset_roots',
    ];
    const pathCount = pathKeys.filter((k) => {
      const v = s[k];
      return Array.isArray(v) ? v.length > 0 : Boolean(v);
    }).length;
    setIncludeNaming(true);
    setIncludeEngine(true);
    setIncludePaths(true);
    setImportPreview({
      payload: parsed,
      takeTemplate: String(s.take_filename_template ?? '（変更なし）'),
      exportTemplate: String(s.export_filename_template ?? '（変更なし）'),
      hasTheme: parsed.ui_theme === 'system' || parsed.ui_theme === 'light' || parsed.ui_theme === 'dark',
      pathCount,
    });
  };

  const handleOpenImportSettings = async () => {
    try {
      const res = await api.openJsonDialog('settings', 'インポートする設定 JSON を選択');
      if (res.cancelled || !res.payload) return;
      prepareSettingsImport(res.payload);
    } catch {
      settingsImportInputRef.current?.click();
    }
  };

  const handleSettingsFilePicked = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
      prepareSettingsImport(parsed);
    } catch (err) {
      onNotify(`JSON 読込エラー: ${err instanceof Error ? err.message : String(err)}`, true);
    }
  };

  const handleConfirmImportSettings = async () => {
    if (!importPreview) return;
    setImportingSettings(true);
    try {
      const res = await api.importSettings(importPreview.payload, {
        include_naming: includeNaming,
        include_engine: includeEngine,
        include_paths: includePaths,
      });
      setSettings(res.settings);
      if (includeEngine && res.ui_theme) {
        onChangeTheme(res.ui_theme);
      }
      await onRefreshDiagnostics(false);
      setImportPreview(null);
      onNotify(`設定をインポートしました（反映項目: ${res.applied_keys.length} 件）。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setImportingSettings(false);
    }
  };

  const handleRestartApp = async () => {
    setRestarting(true);
    setRestartStatusText('サーバーの終了と再起動を要求しています...');
    try {
      await api.restartServer();
    } catch {
      // Server may terminate immediately after responding
    }
    setRestartStatusText('新しいサーバーの起動を待機しています...');
    await new Promise((r) => window.setTimeout(r, 1200));
    const deadline = Date.now() + 30000;
    while (Date.now() < deadline) {
      const ok = await api.checkHealth();
      if (ok) {
        setRestartStatusText('再起動が完了しました。画面を再読み込みします...');
        window.location.reload();
        return;
      }
      await new Promise((r) => window.setTimeout(r, 600));
    }
    setRestarting(false);
    setRestartStatusText('');
    onNotify(
      'サーバーの自動復帰を確認できませんでした。数秒後にブラウザを再読み込みするか、scripts/start.bat で起動してください。',
      true,
    );
  };

  const handlePickDir = async (field: string, title: string) => {
    try {
      const current = String(settings[field] ?? '') || null;
      const res = await api.nativePick('directory', current, title);
      if (!res.cancelled && res.path) {
        setSettings((s) => ({ ...s, [field]: res.path }));
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  return (
    <div className="scroll-area" style={{ flex: 1 }}>
      <input
        ref={settingsImportInputRef}
        type="file"
        accept=".json,application/json"
        className="visually-hidden"
        onChange={(e) => void handleSettingsFilePicked(e)}
      />
      {/* Appearance & Theme */}
      <div className="card">
        <div className="card-title">外観・テーマ設定（ダーク / ライト両方切替）</div>
        <div className="form-grid">
          <span className="form-label">カラーテーマ</span>
          <div>
            <ThemePreferenceSelector
              preference={themePref}
              systemTheme={systemTheme}
              onChange={onChangeTheme}
            />
            <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
              ヘッダー右上の太陽／月アイコンからもワンクリックで切替できます。ブラウザの複数タブ間で自動同期されます。
            </div>
          </div>
        </div>
      </div>

      {/* Diagnostics */}
      <div className="card">
        <div className="card-title">
          <span>環境診断・GPU / 音声生成エンジン状態</span>
          <div className="row">
            <button
              type="button"
              className="small"
              disabled={probing}
              onClick={async () => {
                setProbing(true);
                try {
                  await onRefreshDiagnostics(true);
                  onNotify('Irodori-TTS ワーカーの接続・GPU診断を完了しました。');
                } finally {
                  setProbing(false);
                }
              }}
            >
              <Activity size={12} /> {probing ? '診断中...' : 'ワーカー＆GPU実測診断'}
            </button>
            <button
              type="button"
              className="small"
              onClick={async () => {
                await api.unloadModel();
                await onRefreshDiagnostics(false);
                onNotify('VRAM 上のモデルを解放しました。');
              }}
            >
              <Cpu size={12} /> VRAMモデル解放
            </button>
            <button
              type="button"
              className="small"
              disabled={restarting}
              title="ローカルサーバーと GPU ワーカーを安全に再起動して画面を再読み込みします"
              onClick={() => setShowRestartModal(true)}
            >
              <RotateCw size={12} /> アプリを再起動
            </button>
          </div>
        </div>

        {diagnostics && (
          <div className="form-grid">
            <span className="form-label">アプリ / 版数</span>
            <span className="mono">
              {diagnostics.app_name} v{diagnostics.version}
            </span>

            <span className="form-label">ユーザーデータ領域</span>
            <span className="mono">{diagnostics.user_data_dir}</span>

            <span className="form-label">SQLite DB</span>
            <span className="mono">{diagnostics.db_path}</span>

            <span className="form-label">FFmpeg</span>
            <span>
              <span
                className={`badge ${diagnostics.ffmpeg.available ? 'badge-ok' : 'badge-danger'}`}
              >
                {diagnostics.ffmpeg.available ? '✓ 利用可能' : '✕ 未検出'}
              </span>{' '}
              <span className="mono muted">{diagnostics.ffmpeg.version ?? ''}</span>
            </span>

            <span className="form-label">Irodori-TTS 環境</span>
            <div style={{ display: 'grid', gap: 4 }}>
              {Object.entries(diagnostics.paths_check).map(([key, val]) => (
                <div key={key} className="row-wrap">
                  <span className={`badge ${val.exists ? 'badge-ok' : 'badge-warn'}`}>
                    {val.exists ? '✓ OK' : '! 未設定/未検出'}
                  </span>
                  <span className="mono">{key}:</span>
                  <span className="mono muted">{val.path || '（未設定）'}</span>
                </div>
              ))}
            </div>

            <span className="form-label">対応機能プローブ</span>
            <div className="row-wrap">
              {Object.entries(diagnostics.engine_capabilities)
                .filter(([k]) => k.startsWith('supports_'))
                .map(([k, v]) => (
                  <span key={k} className={`badge ${v ? 'badge-ok' : 'badge-muted'}`}>
                    {v ? '✓' : '−'} {k.replace('supports_', '')}
                  </span>
                ))}
            </div>

            {diagnostics.worker_probe && (
              <>
                <span className="form-label">ワーカー診断結果</span>
                <pre
                  className="mono"
                  style={{
                    margin: 0,
                    padding: 10,
                    background: 'var(--inset)',
                    border: '1px solid var(--border)',
                    borderRadius: 6,
                    overflow: 'auto',
                  }}
                >
                  {JSON.stringify(
                    {
                      torch: diagnostics.worker_probe.torch,
                      cuda: diagnostics.worker_probe.cuda,
                      has_length_check: diagnostics.worker_probe.has_length_check,
                      vram: diagnostics.worker_probe.vram,
                    },
                    null,
                    2,
                  )}
                </pre>
              </>
            )}
          </div>
        )}
      </div>

      {/* Path & Naming Settings */}
      <div className="card">
        <div className="card-title">
          <span>パス・ファイル命名・エンジン設定</span>
          <div className="row" style={{ gap: 6 }}>
            <button
              type="button"
              className="small"
              title="現在の設定（命名規則・パス・エンジン・テーマ）を JSON で保存（既定先: user-data/exports/settings）"
              onClick={() => void handleExportSettings()}
            >
              <Download size={12} /> エクスポート
            </button>
            <button
              type="button"
              className="small"
              title="JSON ファイルから設定をインポート"
              onClick={() => void handleOpenImportSettings()}
            >
              <Upload size={12} /> インポート
            </button>
            <button type="button" className="primary small" onClick={() => void handleSave()}>
              <Save size={12} /> 設定を保存
            </button>
          </div>
        </div>
        <div className="form-grid">
          <span className="form-label">Irodori-TTS フォルダ</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={String(settings.irodori_tts_dir ?? '')}
              onChange={(e) => setSettings((s) => ({ ...s, irodori_tts_dir: e.target.value }))}
            />
            <button
              type="button"
              className="small"
              onClick={() => void handlePickDir('irodori_tts_dir', 'Irodori-TTS フォルダを選択')}
            >
              <FolderOpen size={12} /> 選択...
            </button>
          </div>

          <span className="form-label">Irodori Python 実行ファイル</span>
          <input
            value={String(settings.irodori_python_path ?? '')}
            onChange={(e) => setSettings((s) => ({ ...s, irodori_python_path: e.target.value }))}
          />

          <span className="form-label">Speaker Inversion フォルダ</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={String(settings.speaker_inversion_dir ?? '')}
              onChange={(e) =>
                setSettings((s) => ({ ...s, speaker_inversion_dir: e.target.value }))
              }
            />
            <button
              type="button"
              className="small"
              onClick={() =>
                void handlePickDir('speaker_inversion_dir', 'Speaker Inversion フォルダを選択')
              }
            >
              <FolderOpen size={12} /> 選択...
            </button>
          </div>

          <span className="form-label">LoRA フォルダ</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={String(settings.lora_dir ?? '')}
              onChange={(e) => setSettings((s) => ({ ...s, lora_dir: e.target.value }))}
            />
            <button
              type="button"
              className="small"
              onClick={() => void handlePickDir('lora_dir', 'LoRA フォルダを選択')}
            >
              <FolderOpen size={12} /> 選択...
            </button>
          </div>

          <span className="form-label">Take ファイル命名規則</span>
          <div>
            <input
              ref={takeInputRef}
              style={{ width: '100%' }}
              value={String(settings.take_filename_template ?? '{line_id}_{character}_{take}.wav')}
              onChange={(e) =>
                setSettings((s) => ({ ...s, take_filename_template: e.target.value }))
              }
            />
            <div className="row-wrap" style={{ marginTop: 4, gap: 4 }}>
              <span className="mono muted" style={{ fontSize: 11 }}>
                出力例:{' '}
                <strong>
                  {renderFilenameTemplatePreview(
                    String(settings.take_filename_template ?? '{line_id}_{character}_{take}.wav'),
                    placeholders,
                  )}
                </strong>
              </span>
            </div>
            <div className="emoji-strip" style={{ marginTop: 4 }}>
              {takePlaceholders.map((p) => (
                <button
                  key={p.token}
                  type="button"
                  className="emoji-btn mono"
                  title={`${p.label}（例: ${p.example}）— ${p.description}`}
                  onClick={() =>
                    insertPlaceholder(
                      'take_filename_template',
                      p.token,
                      takeInputRef.current,
                      '{line_id}_{character}_{take}.wav',
                    )
                  }
                >
                  + {p.token}
                </button>
              ))}
            </div>
          </div>

          <span className="form-label">採用音声エクスポート命名</span>
          <div>
            <input
              ref={exportInputRef}
              style={{ width: '100%' }}
              value={String(settings.export_filename_template ?? '{line_id}_{character}.wav')}
              onChange={(e) =>
                setSettings((s) => ({ ...s, export_filename_template: e.target.value }))
              }
            />
            <div className="row-wrap" style={{ marginTop: 4, gap: 4 }}>
              <span className="mono muted" style={{ fontSize: 11 }}>
                出力例:{' '}
                <strong>
                  {renderFilenameTemplatePreview(
                    String(settings.export_filename_template ?? '{line_id}_{character}.wav'),
                    placeholders,
                  )}
                </strong>
              </span>
            </div>
            <div className="emoji-strip" style={{ marginTop: 4 }}>
              {exportPlaceholders.map((p) => (
                <button
                  key={p.token}
                  type="button"
                  className="emoji-btn mono"
                  title={`${p.label}（例: ${p.example}）— ${p.description}`}
                  onClick={() =>
                    insertPlaceholder(
                      'export_filename_template',
                      p.token,
                      exportInputRef.current,
                      '{line_id}_{character}.wav',
                    )
                  }
                >
                  + {p.token}
                </button>
              ))}
            </div>
          </div>
        </div>

        <details className="studio-details subtle" style={{ marginTop: 12, marginBottom: 0 }}>
          <summary>
            <span>ファイル命名規則で使用できるプレースホルダー一覧と使い分け</span>
            <span className="details-chevron" aria-hidden="true">
              <ChevronRight size={14} />
            </span>
          </summary>
          <div className="studio-details-body" style={{ padding: '8px 12px' }}>
            <table className="data-table" style={{ marginBottom: 8 }}>
              <thead>
                <tr>
                  <th style={{ width: 120 }}>プレースホルダー</th>
                  <th style={{ width: 165 }}>意味</th>
                  <th style={{ width: 85 }}>出力例</th>
                  <th>説明</th>
                </tr>
              </thead>
              <tbody>
                {placeholders.map((p) => (
                  <tr key={p.token}>
                    <td className="mono">
                      <strong>{p.token}</strong>
                    </td>
                    <td>{p.label}</td>
                    <td className="mono muted">{p.example}</td>
                    <td className="muted" style={{ fontSize: 11.5 }}>
                      {p.description}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="muted" style={{ fontSize: 11.5, lineHeight: 1.5 }}>
              ※ <strong>おすすめの使い分け：</strong>
              「Take ファイル命名規則」は生成時点の番号で確定し既存ファイルは上書き・リネームされないため{' '}
              <code className="mono">{'{line_id}_{character}_{take}.wav'}</code> が安定します。
              最終書き出しの「採用音声エクスポート命名」で{' '}
              <code className="mono">{'{order}_{character}.wav'}</code>{' '}
              を指定すると、ドラッグ＆ドロップで確定した並び順どおりの綺麗な連番ファイル名になります。
              <br />※ <strong>条件付きタグ（<code className="mono">{'{target_seconds}'}</code> 等）：</strong>
              話速モードを「目標音声長（秒）」にして生成したときだけ <code className="mono">_3.5s</code>（整数時は <code className="mono">_3s</code>）が挿入され、倍率モードや未指定時は何も挿入されません。
              <code className="mono">{'{character}{target_seconds}_{take}.wav'}</code> のように直前の「_」を入れずに配置すると、未使用時にも「__」が連続せず綺麗に出力されます。
            </div>
          </div>
        </details>
      </div>

      {/* Google Sheets Read-Only OAuth2 Card */}
      <div className="card">
        <div className="card-title">
          <span className="row" style={{ gap: 6 }}>
            <FileSpreadsheet size={14} /> Google スプレッドシート連携（読み取り専用 OAuth2）
          </span>
          <div className="row" style={{ gap: 6 }}>
            <button
              type="button"
              className="small"
              disabled={gsBusy}
              onClick={() => void handleRegisterGoogleClientSecret()}
            >
              <KeyRound size={12} /> client_secret.json を登録
            </button>
            {gsStatus?.connected ? (
              <button
                type="button"
                className="small"
                disabled={gsBusy}
                onClick={() => void handleDisconnectGoogle()}
              >
                <LogOut size={12} /> 連携を解除
              </button>
            ) : (
              <button
                type="button"
                className="primary small"
                disabled={gsBusy || !gsStatus?.has_client_secret || gsStatus?.auth_flow_status === 'pending'}
                onClick={() => void handleStartGoogleAuth()}
              >
                <LogIn size={12} />{' '}
                {gsStatus?.auth_flow_status === 'pending'
                  ? 'ブラウザ認証待ち...'
                  : 'Google でログイン（読み取り専用）'}
              </button>
            )}
          </div>
        </div>

        <div className="form-grid">
          <span className="form-label">接続ステータス</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            {gsStatus?.connected ? (
              <span className="badge badge-ok">✓ 連携済み（読み取り専用）</span>
            ) : gsStatus?.auth_flow_status === 'pending' ? (
              <span className="badge badge-running">▶ ブラウザで認証中...</span>
            ) : (
              <span className="badge badge-muted">未連携</span>
            )}
            <span className="badge badge-info">
              スコープ: spreadsheets.readonly のみ（書き込み不可）
            </span>
          </div>

          <span className="form-label">OAuth クライアント</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            <span className={`badge ${gsStatus?.has_client_secret ? 'badge-ok' : 'badge-warn'}`}>
              {gsStatus?.has_client_secret
                ? `✓ 登録済み（${gsStatus.client_type ?? 'JSON'}）`
                : '! 未登録'}
            </span>
            {gsStatus?.auth_flow_error && (
              <span className="badge badge-danger">{gsStatus.auth_flow_error}</span>
            )}
          </div>

          <span className="form-label">認証情報の保存先</span>
          <div>
            <div className="mono muted" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
              {gsStatus?.oauth_dir ?? 'user-data/config/google_oauth'}
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
              Git 管理外のローカル領域のみに保存され、通常の設定 JSON エクスポートやログには一切含まれません。
            </div>
          </div>
        </div>

        <details className="studio-details subtle" style={{ marginTop: 10, marginBottom: 0 }}>
          <summary>
            <span>初回セットアップ手順（Google Cloud Console でのデスクトップ OAuth 作成）</span>
            <span className="details-chevron" aria-hidden="true">
              <ChevronRight size={14} />
            </span>
          </summary>
          <div className="studio-details-body" style={{ padding: '8px 12px', fontSize: 12, lineHeight: 1.6 }}>
            <ol style={{ margin: '0 0 6px 18px', padding: 0 }}>
              <li>Google Cloud Console で個人用プロジェクトを作成し、<strong>Google Sheets API</strong> を有効化します。</li>
              <li>OAuth 同意画面で「外部（テスト）」を設定し、ご自身の Google アカウントをテストユーザーに追加します。</li>
              <li>「認証情報」→「OAuth クライアント ID を作成」→ 種類を <strong>デスクトップ アプリ</strong> にして JSON をダウンロードします。</li>
              <li>上の <strong>client_secret.json を登録</strong> ボタンからダウンロードした JSON を選び、<strong>Google でログイン</strong> をクリックします。</li>
            </ol>
            <div className="muted" style={{ fontSize: 11.5 }}>
              ※ 詳細手順はリポジトリ内の <code className="mono">docs/GOOGLE_SHEETS_SETUP.md</code> もご参照ください。
            </div>
          </div>
        </details>
      </div>

      {/* Backups & Restore (Phase 5A) */}
      <BackupRestoreCard
        activeJobsCount={activeJobsCount}
        onDataRestored={onDataRestored}
        onNotify={onNotify}
      />

      {/* Storage, Integrity & Logs (Phase 5B) */}
      <MaintenanceCard onNotify={onNotify} />

      <ModalDialog
        open={Boolean(importPreview)}
        title="設定 JSON をインポート"
        onClose={() => setImportPreview(null)}
        maxWidth={520}
        footer={
          <>
            <button
              type="button"
              disabled={importingSettings}
              onClick={() => setImportPreview(null)}
            >
              キャンセル
            </button>
            <button
              type="button"
              className="primary"
              disabled={importingSettings || (!includeNaming && !includeEngine && !includePaths)}
              onClick={() => void handleConfirmImportSettings()}
            >
              <Upload size={12} /> {importingSettings ? 'インポート中...' : '選択項目を反映'}
            </button>
          </>
        }
      >
        {importPreview && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12, display: 'grid', gap: 3 }}>
              <div>
                Take 命名規則：<code className="mono">{importPreview.takeTemplate}</code>
              </div>
              <div>
                採用エクスポート命名：<code className="mono">{importPreview.exportTemplate}</code>
              </div>
              <div className="muted">
                フォルダ／パス設定：{importPreview.pathCount} 項目
                {importPreview.hasTheme ? ' ・ カラーテーマ設定あり' : ''}
              </div>
            </div>
            <div style={{ display: 'grid', gap: 6 }}>
              <span className="form-label">取り込む項目</span>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeNaming}
                  onChange={(e) => setIncludeNaming(e.target.checked)}
                />
                <span>
                  <strong>ファイル命名規則</strong>（Take 命名・採用音声エクスポート命名）
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeEngine}
                  onChange={(e) => setIncludeEngine(e.target.checked)}
                />
                <span>
                  <strong>エンジン・既定生成設定・カラーテーマ</strong>
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includePaths}
                  onChange={(e) => setIncludePaths(e.target.checked)}
                />
                <span>
                  <strong>フォルダ・パス設定</strong>（別 PC へ移行する場合はチェックを外すと現在のパスを維持できます）
                </span>
              </label>
            </div>
          </div>
        )}
      </ModalDialog>

      <ModalDialog
        open={showRestartModal}
        title="アプリケーションの再起動"
        onClose={() => {
          if (!restarting) setShowRestartModal(false);
        }}
        maxWidth={500}
        footer={
          restarting ? undefined : (
            <>
              <button type="button" onClick={() => setShowRestartModal(false)}>
                キャンセル
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => void handleRestartApp()}
              >
                <RotateCw size={12} /> 今すぐ再起動
              </button>
            </>
          )
        }
      >
        <div style={{ display: 'grid', gap: 10 }}>
          {restarting ? (
            <div className="callout-info">
              <strong>再起動しています...</strong>
              <div style={{ marginTop: 4 }}>{restartStatusText || 'しばらくお待ちください。'}</div>
              <div className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>
                新しいサーバーの起動を確認しだい、ブラウザを自動で再読み込みします。
              </div>
            </div>
          ) : (
            <>
              <p style={{ margin: 0, fontSize: 13 }}>
                ローカルサーバーと常駐 GPU 推論ワーカーを安全に終了し、同じポートで再起動します。再起動が完了するとこの画面は自動で再読み込みされます。
              </p>
              {activeJobsCount > 0 && (
                <div className="callout-danger" role="alert">
                  <strong>注意：現在 {activeJobsCount} 件の生成ジョブが実行中または待機中です。</strong>
                  <div style={{ marginTop: 4 }}>
                    このまま再起動すると進行中のジョブは中断されます（次回起動時に「中断」として復旧されます）。
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </ModalDialog>
    </div>
  );
}
