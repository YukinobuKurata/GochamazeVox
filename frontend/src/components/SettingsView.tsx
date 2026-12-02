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
import { useI18n } from '../i18n';
import type { DiagnosticsResponse, GoogleSheetsStatus } from '../types/api';
import {
  FILENAME_PLACEHOLDER_FALLBACK,
  buildTimestampedExportFilename,
  downloadJsonFile,
  localizeFilenamePlaceholders,
  renderFilenameTemplatePreview,
} from '../utils/format';
import type { ResolvedTheme, ThemePreference } from '../utils/theme';
import { BackupRestoreCard } from './ui/BackupRestoreCard';
import { LanguagePreferenceSelector } from './ui/LanguageToggle';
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
  const { locale, t } = useI18n();
  const [settings, setSettings] = useState<Record<string, unknown>>({});
  const [probing, setProbing] = useState(false);
  const [showRestartModal, setShowRestartModal] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [restartPhase, setRestartPhase] = useState<'' | 'requesting' | 'waiting' | 'done'>('');
  const takeInputRef = useRef<HTMLInputElement | null>(null);
  const exportInputRef = useRef<HTMLInputElement | null>(null);
  const settingsImportInputRef = useRef<HTMLInputElement | null>(null);
  const [importPreview, setImportPreview] = useState<{
    payload: Record<string, unknown>;
    takeTemplate: string | null;
    exportTemplate: string | null;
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

  const rawPlaceholders = diagnostics?.filename_placeholders ?? FILENAME_PLACEHOLDER_FALLBACK;
  const placeholders = localizeFilenamePlaceholders(rawPlaceholders, locale);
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
            onNotify(t('settings.gs.notifyConnected'));
          } else if (next.auth_flow_status === 'error' && next.auth_flow_error) {
            onNotify(t('settings.gs.notifyAuthError', { error: next.auth_flow_error }), true);
          }
        })
        .catch(() => {
          // ignore transient poll errors
        });
    }, 1500);
    return () => window.clearInterval(timer);
  }, [gsStatus, onNotify, t]);

  const handleRegisterGoogleClientSecret = async () => {
    setGsBusy(true);
    try {
      const res = await api.registerGoogleSheetsCredentials({ use_native_dialog: true });
      setGsStatus(res.status);
      if (!res.cancelled) {
        onNotify(t('settings.gs.notifySecretRegistered'));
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
      onNotify(t('settings.gs.notifyAuthOpened'));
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
      onNotify(t('settings.gs.notifyDisconnected'));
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
      onNotify(t('settings.notifySaved'));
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
          t('settings.exportDialogTitle'),
        );
        if (res.cancelled) return;
        onNotify(
          t('settings.notifyExportSaved', { path: res.saved_path ?? '' }),
          false,
          res.saved_path
            ? {
                label: t('common.openFolder'),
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
        onNotify(t('settings.notifyExported', { filename }));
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
      onNotify(t('settings.import.invalidFormat'), true);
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
      takeTemplate: s.take_filename_template != null ? String(s.take_filename_template) : null,
      exportTemplate:
        s.export_filename_template != null ? String(s.export_filename_template) : null,
      hasTheme: parsed.ui_theme === 'system' || parsed.ui_theme === 'light' || parsed.ui_theme === 'dark',
      pathCount,
    });
  };

  const handleOpenImportSettings = async () => {
    try {
      const res = await api.openJsonDialog('settings', t('settings.importDialogTitle'));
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
      onNotify(
        t('settings.import.jsonReadError', {
          error: err instanceof Error ? err.message : String(err),
        }),
        true,
      );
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
      onNotify(t('settings.import.notifySuccess', { count: res.applied_keys.length }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setImportingSettings(false);
    }
  };

  const handleRestartApp = async () => {
    setRestarting(true);
    setRestartPhase('requesting');
    try {
      await api.restartServer();
    } catch {
      // Server may terminate immediately after responding
    }
    setRestartPhase('waiting');
    await new Promise((r) => window.setTimeout(r, 1200));
    const deadline = Date.now() + 30000;
    while (Date.now() < deadline) {
      const ok = await api.checkHealth();
      if (ok) {
        setRestartPhase('done');
        window.location.reload();
        return;
      }
      await new Promise((r) => window.setTimeout(r, 600));
    }
    setRestarting(false);
    setRestartPhase('');
    onNotify(t('settings.restart.notifyTimeout'), true);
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

  const restartStatusText =
    restartPhase === 'requesting'
      ? t('settings.restart.statusRequesting')
      : restartPhase === 'waiting'
        ? t('settings.restart.statusWaiting')
        : restartPhase === 'done'
          ? t('settings.restart.statusDone')
          : t('settings.restartModal.pleaseWait');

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
        <div className="card-title">{t('settings.appearance.title')}</div>
        <div className="form-grid">
          <span className="form-label">{t('settings.appearance.colorTheme')}</span>
          <div>
            <ThemePreferenceSelector
              preference={themePref}
              systemTheme={systemTheme}
              onChange={onChangeTheme}
            />
            <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
              {t('settings.appearance.themeHint')}
            </div>
          </div>

          <span className="form-label">{t('settings.appearance.language')}</span>
          <div>
            <LanguagePreferenceSelector />
            <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
              {t('settings.appearance.languageHint')}
            </div>
          </div>
        </div>
      </div>

      {/* Diagnostics */}
      <div className="card">
        <div className="card-title">
          <span>{t('settings.diag.title')}</span>
          <div className="row">
            <button
              type="button"
              className="small"
              disabled={probing}
              onClick={async () => {
                setProbing(true);
                try {
                  await onRefreshDiagnostics(true);
                  onNotify(t('settings.diag.notifyProbeDone'));
                } finally {
                  setProbing(false);
                }
              }}
            >
              <Activity size={12} />{' '}
              {probing ? t('settings.diag.probing') : t('settings.diag.probeButton')}
            </button>
            <button
              type="button"
              className="small"
              onClick={async () => {
                await api.unloadModel();
                await onRefreshDiagnostics(false);
                onNotify(t('settings.diag.notifyVramUnloaded'));
              }}
            >
              <Cpu size={12} /> {t('settings.diag.unloadVramButton')}
            </button>
            <button
              type="button"
              className="small"
              disabled={restarting}
              title={t('settings.diag.restartTitle')}
              onClick={() => setShowRestartModal(true)}
            >
              <RotateCw size={12} /> {t('settings.diag.restartButton')}
            </button>
          </div>
        </div>

        {diagnostics && (
          <div className="form-grid">
            <span className="form-label">{t('settings.diag.appVersion')}</span>
            <span className="mono">
              {diagnostics.app_name} v{diagnostics.version}
            </span>

            <span className="form-label">{t('settings.diag.userDataDir')}</span>
            <span className="mono">{diagnostics.user_data_dir}</span>

            <span className="form-label">{t('settings.diag.sqliteDb')}</span>
            <span className="mono">{diagnostics.db_path}</span>

            <span className="form-label">FFmpeg</span>
            <span>
              <span
                className={`badge ${diagnostics.ffmpeg.available ? 'badge-ok' : 'badge-danger'}`}
              >
                {diagnostics.ffmpeg.available
                  ? t('settings.diag.ffmpegAvailable')
                  : t('settings.diag.ffmpegMissing')}
              </span>{' '}
              <span className="mono muted">{diagnostics.ffmpeg.version ?? ''}</span>
            </span>

            <span className="form-label">{t('settings.diag.irodoriEnv')}</span>
            <div style={{ display: 'grid', gap: 4 }}>
              {Object.entries(diagnostics.paths_check).map(([key, val]) => (
                <div key={key} className="row-wrap">
                  <span className={`badge ${val.exists ? 'badge-ok' : 'badge-warn'}`}>
                    {val.exists ? t('settings.diag.pathOk') : t('settings.diag.pathMissing')}
                  </span>
                  <span className="mono">{key}:</span>
                  <span className="mono muted">{val.path || t('settings.diag.pathUnset')}</span>
                </div>
              ))}
            </div>

            <span className="form-label">{t('settings.diag.capabilities')}</span>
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
                <span className="form-label">{t('settings.diag.workerProbeResult')}</span>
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
          <span>{t('settings.paths.title')}</span>
          <div className="row" style={{ gap: 6 }}>
            <button
              type="button"
              className="small"
              title={t('settings.paths.exportTitle')}
              onClick={() => void handleExportSettings()}
            >
              <Download size={12} /> {t('common.export')}
            </button>
            <button
              type="button"
              className="small"
              title={t('settings.paths.importTitle')}
              onClick={() => void handleOpenImportSettings()}
            >
              <Upload size={12} /> {t('common.import')}
            </button>
            <button type="button" className="primary small" onClick={() => void handleSave()}>
              <Save size={12} /> {t('settings.paths.saveButton')}
            </button>
          </div>
        </div>
        <div className="form-grid">
          <span className="form-label">{t('settings.paths.irodoriDir')}</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={String(settings.irodori_tts_dir ?? '')}
              onChange={(e) => setSettings((s) => ({ ...s, irodori_tts_dir: e.target.value }))}
            />
            <button
              type="button"
              className="small"
              onClick={() =>
                void handlePickDir('irodori_tts_dir', t('settings.paths.pickIrodoriDir'))
              }
            >
              <FolderOpen size={12} /> {t('settings.paths.pickButton')}
            </button>
          </div>

          <span className="form-label">{t('settings.paths.pythonPath')}</span>
          <input
            value={String(settings.irodori_python_path ?? '')}
            onChange={(e) => setSettings((s) => ({ ...s, irodori_python_path: e.target.value }))}
          />

          <span className="form-label">{t('settings.paths.speakerInversionDir')}</span>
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
                void handlePickDir(
                  'speaker_inversion_dir',
                  t('settings.paths.pickSpeakerInversionDir'),
                )
              }
            >
              <FolderOpen size={12} /> {t('settings.paths.pickButton')}
            </button>
          </div>

          <span className="form-label">{t('settings.paths.loraDir')}</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={String(settings.lora_dir ?? '')}
              onChange={(e) => setSettings((s) => ({ ...s, lora_dir: e.target.value }))}
            />
            <button
              type="button"
              className="small"
              onClick={() => void handlePickDir('lora_dir', t('settings.paths.pickLoraDir'))}
            >
              <FolderOpen size={12} /> {t('settings.paths.pickButton')}
            </button>
          </div>

          <span className="form-label">{t('settings.naming.takeTemplate')}</span>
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
                {t('settings.naming.previewLabel')}{' '}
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
                  title={t('settings.naming.placeholderTooltip', {
                    label: p.label,
                    example: p.example,
                    description: p.description,
                  })}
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

          <span className="form-label">{t('settings.naming.exportTemplate')}</span>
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
                {t('settings.naming.previewLabel')}{' '}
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
                  title={t('settings.naming.placeholderTooltip', {
                    label: p.label,
                    example: p.example,
                    description: p.description,
                  })}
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
            <span>{t('settings.naming.helpSummary')}</span>
            <span className="details-chevron" aria-hidden="true">
              <ChevronRight size={14} />
            </span>
          </summary>
          <div className="studio-details-body" style={{ padding: '8px 12px' }}>
            <table className="data-table" style={{ marginBottom: 8 }}>
              <thead>
                <tr>
                  <th style={{ width: 120 }}>{t('settings.naming.colPlaceholder')}</th>
                  <th style={{ width: 165 }}>{t('settings.naming.colMeaning')}</th>
                  <th style={{ width: 85 }}>{t('settings.naming.colExample')}</th>
                  <th>{t('settings.naming.colDescription')}</th>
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
              {t('settings.naming.notePrefix')}
              <strong>{t('settings.naming.tipUsageHeading')}</strong>
              {t('settings.naming.tipUsagePart1')}{' '}
              <code className="mono">{'{line_id}_{character}_{take}.wav'}</code>{' '}
              {t('settings.naming.tipUsagePart2')}{' '}
              <code className="mono">{'{order}_{character}.wav'}</code>{' '}
              {t('settings.naming.tipUsagePart3')}
              <br />
              {t('settings.naming.notePrefix')}
              <strong>
                {t('settings.naming.tipConditionalHeadingBefore')}
                <code className="mono">{'{target_seconds}'}</code>
                {t('settings.naming.tipConditionalHeadingAfter')}
              </strong>
              {t('settings.naming.tipConditionalPart1')}{' '}
              <code className="mono">_3.5s</code>
              {t('settings.naming.tipConditionalPart2')}{' '}
              <code className="mono">_3s</code>
              {t('settings.naming.tipConditionalPart3')}{' '}
              <code className="mono">{'{character}{target_seconds}_{take}.wav'}</code>{' '}
              {t('settings.naming.tipConditionalPart4')}
            </div>
          </div>
        </details>
      </div>

      {/* Google Sheets Read-Only OAuth2 Card */}
      <div className="card">
        <div className="card-title">
          <span className="row" style={{ gap: 6 }}>
            <FileSpreadsheet size={14} /> {t('settings.gs.title')}
          </span>
          <div className="row" style={{ gap: 6 }}>
            <button
              type="button"
              className="small"
              disabled={gsBusy}
              onClick={() => void handleRegisterGoogleClientSecret()}
            >
              <KeyRound size={12} /> {t('settings.gs.registerSecretButton')}
            </button>
            {gsStatus?.connected ? (
              <button
                type="button"
                className="small"
                disabled={gsBusy}
                onClick={() => void handleDisconnectGoogle()}
              >
                <LogOut size={12} /> {t('settings.gs.disconnectButton')}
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
                  ? t('settings.gs.waitingAuthButton')
                  : t('settings.gs.loginButton')}
              </button>
            )}
          </div>
        </div>

        <div className="form-grid">
          <span className="form-label">{t('settings.gs.connectionStatus')}</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            {gsStatus?.connected ? (
              <span className="badge badge-ok">{t('settings.gs.statusConnected')}</span>
            ) : gsStatus?.auth_flow_status === 'pending' ? (
              <span className="badge badge-running">{t('settings.gs.statusPending')}</span>
            ) : (
              <span className="badge badge-muted">{t('settings.gs.statusDisconnected')}</span>
            )}
            <span className="badge badge-info">{t('settings.gs.scopeBadge')}</span>
          </div>

          <span className="form-label">{t('settings.gs.oauthClient')}</span>
          <div className="row-wrap" style={{ gap: 8 }}>
            <span className={`badge ${gsStatus?.has_client_secret ? 'badge-ok' : 'badge-warn'}`}>
              {gsStatus?.has_client_secret
                ? t('settings.gs.secretRegistered', { type: gsStatus.client_type ?? 'JSON' })
                : t('settings.gs.secretMissing')}
            </span>
            {gsStatus?.auth_flow_error && (
              <span className="badge badge-danger">{gsStatus.auth_flow_error}</span>
            )}
          </div>

          <span className="form-label">{t('settings.gs.credentialsLocation')}</span>
          <div>
            <div className="mono muted" style={{ fontSize: 11.5, wordBreak: 'break-all' }}>
              {gsStatus?.oauth_dir ?? 'user-data/config/google_oauth'}
            </div>
            <div className="muted" style={{ fontSize: 11.5, marginTop: 2 }}>
              {t('settings.gs.credentialsHint')}
            </div>
          </div>
        </div>

        <details className="studio-details subtle" style={{ marginTop: 10, marginBottom: 0 }}>
          <summary>
            <span>{t('settings.gs.setupSummary')}</span>
            <span className="details-chevron" aria-hidden="true">
              <ChevronRight size={14} />
            </span>
          </summary>
          <div className="studio-details-body" style={{ padding: '8px 12px', fontSize: 12, lineHeight: 1.6 }}>
            <ol style={{ margin: '0 0 6px 18px', padding: 0 }}>
              <li>
                {t('settings.gs.setupStep1Before')}
                <strong>Google Sheets API</strong>
                {t('settings.gs.setupStep1After')}
              </li>
              <li>{t('settings.gs.setupStep2')}</li>
              <li>
                {t('settings.gs.setupStep3Before')}
                <strong>{t('settings.gs.setupStep3Type')}</strong>
                {t('settings.gs.setupStep3After')}
              </li>
              <li>
                {t('settings.gs.setupStep4Before')}
                <strong>{t('settings.gs.registerSecretButton')}</strong>
                {t('settings.gs.setupStep4Mid')}
                <strong>{t('settings.gs.setupStep4Login')}</strong>
                {t('settings.gs.setupStep4After')}
              </li>
            </ol>
            <div className="muted" style={{ fontSize: 11.5 }}>
              {t('settings.gs.setupDocsBefore')}
              <code className="mono">docs/GOOGLE_SHEETS_SETUP.md</code>
              {t('settings.gs.setupDocsAfter')}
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
        title={t('settings.importModal.title')}
        onClose={() => setImportPreview(null)}
        maxWidth={520}
        footer={
          <>
            <button
              type="button"
              disabled={importingSettings}
              onClick={() => setImportPreview(null)}
            >
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={importingSettings || (!includeNaming && !includeEngine && !includePaths)}
              onClick={() => void handleConfirmImportSettings()}
            >
              <Upload size={12} />{' '}
              {importingSettings
                ? t('settings.importModal.importing')
                : t('settings.importModal.confirmButton')}
            </button>
          </>
        }
      >
        {importPreview && (
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12, display: 'grid', gap: 3 }}>
              <div>
                {t('settings.importModal.takeTemplateLabel')}
                <code className="mono">
                  {importPreview.takeTemplate ?? t('settings.import.unchanged')}
                </code>
              </div>
              <div>
                {t('settings.importModal.exportTemplateLabel')}
                <code className="mono">
                  {importPreview.exportTemplate ?? t('settings.import.unchanged')}
                </code>
              </div>
              <div className="muted">
                {t('settings.importModal.pathCount', { count: importPreview.pathCount })}
                {importPreview.hasTheme ? t('settings.importModal.hasTheme') : ''}
              </div>
            </div>
            <div style={{ display: 'grid', gap: 6 }}>
              <span className="form-label">{t('settings.importModal.itemsToImport')}</span>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeNaming}
                  onChange={(e) => setIncludeNaming(e.target.checked)}
                />
                <span>
                  <strong>{t('settings.importModal.includeNamingTitle')}</strong>
                  {t('settings.importModal.includeNamingDesc')}
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includeEngine}
                  onChange={(e) => setIncludeEngine(e.target.checked)}
                />
                <span>
                  <strong>{t('settings.importModal.includeEngineTitle')}</strong>
                </span>
              </label>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={includePaths}
                  onChange={(e) => setIncludePaths(e.target.checked)}
                />
                <span>
                  <strong>{t('settings.importModal.includePathsTitle')}</strong>
                  {t('settings.importModal.includePathsDesc')}
                </span>
              </label>
            </div>
          </div>
        )}
      </ModalDialog>

      <ModalDialog
        open={showRestartModal}
        title={t('settings.restartModal.title')}
        onClose={() => {
          if (!restarting) setShowRestartModal(false);
        }}
        maxWidth={500}
        footer={
          restarting ? undefined : (
            <>
              <button type="button" onClick={() => setShowRestartModal(false)}>
                {t('common.cancel')}
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => void handleRestartApp()}
              >
                <RotateCw size={12} /> {t('settings.restartModal.confirmButton')}
              </button>
            </>
          )
        }
      >
        <div style={{ display: 'grid', gap: 10 }}>
          {restarting ? (
            <div className="callout-info">
              <strong>{t('settings.restartModal.restartingHeading')}</strong>
              <div style={{ marginTop: 4 }}>{restartStatusText}</div>
              <div className="muted" style={{ fontSize: 11.5, marginTop: 6 }}>
                {t('settings.restartModal.autoReloadHint')}
              </div>
            </div>
          ) : (
            <>
              <p style={{ margin: 0, fontSize: 13 }}>{t('settings.restartModal.description')}</p>
              {activeJobsCount > 0 && (
                <div className="callout-danger" role="alert">
                  <strong>
                    {t('settings.restartModal.activeJobsWarning', { count: activeJobsCount })}
                  </strong>
                  <div style={{ marginTop: 4 }}>{t('settings.restartModal.activeJobsDetail')}</div>
                </div>
              )}
            </>
          )}
        </div>
      </ModalDialog>
    </div>
  );
}
