import type { jaSettings } from '../ja/settings';

export const enSettings: Record<keyof typeof jaSettings, string> = {
  // Appearance & Theme / Language
  'settings.appearance.title': 'Appearance & Theme (Dark / Light & Language)',
  'settings.appearance.colorTheme': 'Color Theme',
  'settings.appearance.themeHint':
    'You can also toggle with one click from the sun/moon icon in the top-right header. Automatically synced across browser tabs.',
  'settings.appearance.language': 'Display Language',
  'settings.appearance.languageHint':
    'You can also switch with one click from the JA / EN button in the top-right header. Automatically synced across browser tabs.',

  // Diagnostics
  'settings.diag.title': 'Environment Diagnostics, GPU & TTS Engine Status',
  'settings.diag.probing': 'Probing...',
  'settings.diag.probeButton': 'Probe Worker & GPU',
  'settings.diag.notifyProbeDone': 'Completed Irodori-TTS worker connection and GPU diagnostics.',
  'settings.diag.unloadVramButton': 'Unload VRAM Model',
  'settings.diag.notifyVramUnloaded': 'Unloaded model from VRAM.',
  'settings.diag.restartTitle':
    'Safely restart the local server and GPU worker, then reload the page',
  'settings.diag.restartButton': 'Restart App',
  'settings.diag.appVersion': 'App / Version',
  'settings.diag.userDataDir': 'User Data Directory',
  'settings.diag.sqliteDb': 'SQLite DB',
  'settings.diag.ffmpegAvailable': '✓ Available',
  'settings.diag.ffmpegMissing': '✕ Not Found',
  'settings.diag.irodoriEnv': 'Irodori-TTS Environment',
  'settings.diag.pathOk': '✓ OK',
  'settings.diag.pathMissing': '! Unset / Not Found',
  'settings.diag.pathUnset': '(Not set)',
  'settings.diag.capabilities': 'Engine Capabilities',
  'settings.diag.workerProbeResult': 'Worker Probe Result',

  // Paths, Naming & Engine Settings
  'settings.paths.title': 'Paths, File Naming & Engine Settings',
  'settings.paths.exportTitle':
    'Save current settings (naming, paths, engine, theme) as JSON (default: user-data/exports/settings)',
  'settings.paths.importTitle': 'Import settings from a JSON file',
  'settings.paths.saveButton': 'Save Settings',
  'settings.paths.irodoriDir': 'Irodori-TTS Folder',
  'settings.paths.pickIrodoriDir': 'Select Irodori-TTS Folder',
  'settings.paths.pickButton': 'Browse...',
  'settings.paths.pythonPath': 'Irodori Python Executable',
  'settings.paths.speakerInversionDir': 'Speaker Inversion Folder',
  'settings.paths.pickSpeakerInversionDir': 'Select Speaker Inversion Folder',
  'settings.paths.loraDir': 'LoRA Folder',
  'settings.paths.pickLoraDir': 'Select LoRA Folder',

  'settings.naming.takeTemplate': 'Take Filename Template',
  'settings.naming.exportTemplate': 'Adopted Audio Export Template',
  'settings.naming.previewLabel': 'Preview:',
  'settings.naming.placeholderTooltip': '{label} (e.g. {example}) — {description}',
  'settings.naming.helpSummary': 'Available Filename Placeholders & Recommended Usage',
  'settings.naming.colPlaceholder': 'Placeholder',
  'settings.naming.colMeaning': 'Meaning',
  'settings.naming.colExample': 'Example',
  'settings.naming.colDescription': 'Description',
  'settings.naming.notePrefix': 'Note: ',
  'settings.naming.tipUsageHeading': 'Recommended usage: ',
  'settings.naming.tipUsagePart1':
    'For "Take Filename Template", files are locked to their ID at generation time and never overwritten or renamed, so',
  'settings.naming.tipUsagePart2':
    'is stable. For final export in "Adopted Audio Export Template", specifying',
  'settings.naming.tipUsagePart3':
    'produces clean sequential filenames matching your drag-and-drop line order.',
  'settings.naming.tipConditionalHeadingBefore': 'Conditional tags (',
  'settings.naming.tipConditionalHeadingAfter': ', etc.): ',
  'settings.naming.tipConditionalPart1':
    'Only when generated in "Target Duration (s)" speed mode is',
  'settings.naming.tipConditionalPart2': ' (or',
  'settings.naming.tipConditionalPart3':
    ' for integers) inserted; nothing is inserted in multiplier mode or when unset. Placing it without a leading "_" like',
  'settings.naming.tipConditionalPart4':
    'avoids consecutive double underscores "__" when unused.',

  // Settings Save / Export / Import
  'settings.notifySaved': 'Settings saved.',
  'settings.exportDialogTitle': 'Save App Settings JSON',
  'settings.notifyExportSaved': 'Settings saved ({path}).',
  'settings.notifyExported': 'Settings exported ({filename}).',
  'settings.importDialogTitle': 'Select Settings JSON to Import',
  'settings.import.invalidFormat': 'This is not a valid Irodori settings JSON file.',
  'settings.import.unchanged': '(Unchanged)',
  'settings.import.jsonReadError': 'JSON read error: {error}',
  'settings.import.notifySuccess': 'Settings imported ({count} items applied).',
  'settings.importModal.title': 'Import Settings JSON',
  'settings.importModal.importing': 'Importing...',
  'settings.importModal.confirmButton': 'Apply Selected Items',
  'settings.importModal.takeTemplateLabel': 'Take Naming Template: ',
  'settings.importModal.exportTemplateLabel': 'Adopted Export Template: ',
  'settings.importModal.pathCount': 'Folder / Path Settings: {count} items',
  'settings.importModal.hasTheme': ' · Includes color theme',
  'settings.importModal.itemsToImport': 'Items to Import',
  'settings.importModal.includeNamingTitle': 'File Naming Rules',
  'settings.importModal.includeNamingDesc': ' (Take naming & adopted audio export naming)',
  'settings.importModal.includeEngineTitle': 'Engine, Default Generation Settings & Color Theme',
  'settings.importModal.includePathsTitle': 'Folder & Path Settings',
  'settings.importModal.includePathsDesc':
    ' (Uncheck when migrating to another PC to preserve your current paths)',

  // Google Sheets Read-Only OAuth2
  'settings.gs.title': 'Google Sheets Integration (Read-Only OAuth2)',
  'settings.gs.registerSecretButton': 'Register client_secret.json',
  'settings.gs.disconnectButton': 'Disconnect',
  'settings.gs.waitingAuthButton': 'Waiting for browser auth...',
  'settings.gs.loginButton': 'Sign in with Google (Read-Only)',
  'settings.gs.connectionStatus': 'Connection Status',
  'settings.gs.statusConnected': '✓ Connected (Read-Only)',
  'settings.gs.statusPending': '▶ Authenticating in browser...',
  'settings.gs.statusDisconnected': 'Not Connected',
  'settings.gs.scopeBadge': 'Scope: spreadsheets.readonly only (no write access)',
  'settings.gs.oauthClient': 'OAuth Client',
  'settings.gs.secretRegistered': '✓ Registered ({type})',
  'settings.gs.secretMissing': '! Not Registered',
  'settings.gs.credentialsLocation': 'Credentials Storage',
  'settings.gs.credentialsHint':
    'Stored only in a local directory outside Git and never included in settings JSON exports or logs.',
  'settings.gs.setupSummary': 'Initial Setup Guide (Create Desktop OAuth in Google Cloud Console)',
  'settings.gs.setupStep1Before':
    'Create a personal project in Google Cloud Console and enable the ',
  'settings.gs.setupStep1After': '.',
  'settings.gs.setupStep2':
    'Set the OAuth consent screen to "External (Testing)" and add your Google account as a test user.',
  'settings.gs.setupStep3Before': 'Go to "Credentials" -> "Create OAuth client ID", select ',
  'settings.gs.setupStep3Type': 'Desktop app',
  'settings.gs.setupStep3After': ' as the application type, and download the JSON file.',
  'settings.gs.setupStep4Before': 'Click ',
  'settings.gs.setupStep4Mid': ' above to select the downloaded JSON, then click ',
  'settings.gs.setupStep4Login': 'Sign in with Google',
  'settings.gs.setupStep4After': '.',
  'settings.gs.setupDocsBefore': 'Note: See ',
  'settings.gs.setupDocsAfter': ' in the repository for detailed instructions.',
  'settings.gs.notifyConnected': 'Read-only Google Sheets integration is now connected.',
  'settings.gs.notifyAuthError': 'Google authentication error: {error}',
  'settings.gs.notifySecretRegistered': 'Registered Google OAuth client JSON (client_secret.json).',
  'settings.gs.notifyAuthOpened':
    'Opened Google sign-in in your browser (read-only permission only).',
  'settings.gs.notifyDisconnected': 'Disconnected Google Sheets integration.',

  // Restart Application Modal
  'settings.restart.statusRequesting': 'Requesting server shutdown and restart...',
  'settings.restart.statusWaiting': 'Waiting for the new server to start...',
  'settings.restart.statusDone': 'Restart complete. Reloading the page...',
  'settings.restart.notifyTimeout':
    'Could not confirm automatic server recovery. Reload your browser in a few seconds or run scripts/start.bat.',
  'settings.restartModal.title': 'Restart Application',
  'settings.restartModal.confirmButton': 'Restart Now',
  'settings.restartModal.restartingHeading': 'Restarting...',
  'settings.restartModal.pleaseWait': 'Please wait a moment.',
  'settings.restartModal.autoReloadHint':
    'The browser will reload automatically once the new server is running.',
  'settings.restartModal.description':
    'Safely shuts down the local server and persistent GPU inference worker, then restarts them on the same port. This page will reload automatically once the restart completes.',
  'settings.restartModal.activeJobsWarning':
    'Warning: {count} generation job(s) are currently running or queued.',
  'settings.restartModal.activeJobsDetail':
    'Restarting now will interrupt active jobs (they will be recovered as "Interrupted" on next startup).',

  // Backup & Restore Card
  'settings.backup.title': 'Backup & Restore (SQLite Online Backup)',
  'settings.backup.inspecting': 'Verifying...',
  'settings.backup.restoreFromZipButton': 'Restore from ZIP...',
  'settings.backup.manualLabel': 'Manual Backup',
  'settings.backup.includeAudio': 'Include generated audio (WAV) in ZIP',
  'settings.backup.estimateSummary':
    ' (Est.: DB only {dbOnly} / With WAV {withAudio} · {files} files)',
  'settings.backup.notePlaceholder': 'Optional note (e.g. Episode 5 generation completed)',
  'settings.backup.createFullWithAudio': 'Create Full Backup (with WAV)',
  'settings.backup.createFullDbOnly': 'Create Full Backup (DB only)',
  'settings.backup.securityNoticeBefore': 'Google OAuth credentials (',
  'settings.backup.securityNoticeAfter':
    '), logs, caches, and external models/LoRAs are always excluded for security and storage efficiency.',
  'settings.backup.autoLabel': 'Auto Backup',
  'settings.backup.autoEnabledLabel':
    'Automatically create a lightweight DB backup once per day on app startup',
  'settings.backup.retentionLabel': 'Keep generations:',
  'settings.backup.saveAutoButton': 'Save Auto Settings',
  'settings.backup.autoHint':
    'Note: Automatic safety backups are also created before DB migrations and full restores. Manual backups are never auto-deleted.',
  'settings.backup.savedListLabel': 'Saved Backups',
  'settings.backup.empty': 'No backups yet.',
  'settings.backup.colKind': 'Type',
  'settings.backup.colFileNote': 'Filename / Note',
  'settings.backup.colSize': 'Size',
  'settings.backup.colDate': 'Date',
  'settings.backup.colActions': 'Actions',
  'settings.backup.targetPrefix': 'Target: {name}',
  'settings.backup.verifyRestoreButton': 'Verify & Restore',
  'settings.backup.revealInExplorer': 'Reveal in Explorer',
  'settings.backup.kind.autoDaily': 'Auto Daily',
  'settings.backup.kind.projectWithAudio': 'Project (with WAV)',
  'settings.backup.kind.project': 'Project',
  'settings.backup.kind.fullWithAudio': 'Full (with WAV)',
  'settings.backup.kind.fullDbOnly': 'Full (DB only)',
  'settings.backup.kind.preRestore': 'Pre-Restore',
  'settings.backup.kind.preMigrate': 'Pre-Migrate DB',
  'settings.backup.notifyCreated': 'Backup created ({filename} / {size}).',
  'settings.backup.notifyAutoSaved': 'Auto-backup settings saved.',
  'settings.backup.restoredProjectName': '{name} (Restored)',
  'settings.backup.notifyFullRestored':
    'Full backup restored (safety backup: {dir}). Reloading the page to reflect the latest data.',
  'settings.backup.notifyProjectRestored':
    'Restored project "{name}" as a new project ({dialogues} dialogues / {takes} takes).',
  'settings.backup.confirmDelete': 'Delete backup "{filename}"? This cannot be undone.',
  'settings.backup.notifyDeleted': 'Backup deleted ({filename}).',
  'settings.backup.modal.titleProject': 'Confirm Project Backup Restore',
  'settings.backup.modal.titleFull': 'Confirm Full Backup Restore (Dry-Run Verification)',
  'settings.backup.modal.restoring': 'Restoring...',
  'settings.backup.modal.confirmProject': 'Restore as New Project',
  'settings.backup.modal.confirmFull': 'Backup & Run Full Restore',
  'settings.backup.modal.validBadge': '✓ Verified (SHA-256 Match)',
  'settings.backup.modal.invalidBadge': '✕ Verification Error',
  'settings.backup.modal.typeProject': 'Type: Project',
  'settings.backup.modal.typeFull': 'Type: Full App',
  'settings.backup.modal.schemaBadge': 'Schema v{schema} / App v{app}',
  'settings.backup.modal.fileSummary': '{filename} ({size} / {files} verified files)',
  'settings.backup.modal.createdWithAudio': 'Created: {date} · Includes {count} audio files',
  'settings.backup.modal.createdDbOnly': 'Created: {date} · DB & metadata only (no audio files)',
  'settings.backup.modal.newProjectNameLabel':
    'New Project Name (existing projects will not be overwritten)',
  'settings.backup.modal.newProjectNamePlaceholder': 'Leave blank for automatic naming',
  'settings.backup.modal.activeJobsWarning':
    '{count} generation job(s) are currently running or queued. Wait for them to finish or stop them first.',
  'settings.backup.modal.preRestoreNoticeBefore':
    'Right before restoring, your current database will be automatically backed up to ',
  'settings.backup.modal.preRestorePath': 'user-data/backups/pre-restore_<timestamp>/',
  'settings.backup.modal.preRestoreNoticeAfter':
    '. If an error occurs during restore, your original state will be restored automatically.',
  'settings.backup.modal.confirmCheckbox':
    'I agree to restore the current database from this backup',

  // Maintenance Card
  'settings.maint.title': 'Storage, DB & Audio Integrity, Cache Cleanup & Logs',
  'settings.maint.checking': 'Checking...',
  'settings.maint.runCheckButton': 'Run Integrity Check',
  'settings.maint.cleanCacheTitle':
    'Deletes only preview cache, waveform cache, and orphan .tmp files (generated Takes/Variants and DB are never deleted)',
  'settings.maint.cleaning': 'Cleaning...',
  'settings.maint.cleanCacheButton': 'Clean Cache ({size})',
  'settings.maint.exportingDiag': 'Exporting...',
  'settings.maint.exportDiagButton': 'Export Diagnostics',
  'settings.maint.integrityStatus': 'Integrity Status',
  'settings.maint.dbOk': '✓ SQLite DB OK',
  'settings.maint.dbError': '✕ DB Error Detected',
  'settings.maint.fkOk': '✓ Foreign Keys OK',
  'settings.maint.fkError': '! Foreign Key Violations ({count})',
  'settings.maint.audioOk': '✓ Audio Files OK (Takes {takes} / Variants {variants})',
  'settings.maint.audioIssues': '! Missing / Corrupted Audio ({count})',
  'settings.maint.diskFree': 'Free Space: {free} / {total}',
  'settings.maint.folderUsage': 'Folder Usage',
  'settings.maint.orphanTmp': 'Orphan Temp Files: {count} ({size})',
  'settings.maint.detectedAudioIssues': 'Detected Audio Issues',
  'settings.maint.missingIncompleteNotice':
    'Missing or incomplete files (not deleted automatically):',
  'settings.maint.logsSummary': 'Recent Backend Logs (Secrets Auto-Masked)',
  'settings.maint.logLevelAll': 'All Levels',
  'settings.maint.logLevelWarning': 'WARNING Only',
  'settings.maint.logLevelError': 'ERROR Only',
  'settings.maint.loadingLogs': 'Loading...',
  'settings.maint.refreshLogsButton': 'Refresh Logs',
  'settings.maint.logLinesInfo': '{path} ({returned} / {total} lines)',
  'settings.maint.noLogEntries': 'No log entries.',
  'settings.maint.dbStatusOk': 'OK',
  'settings.maint.dbStatusCheck': 'Needs Check',
  'settings.maint.notifyCheckOk': 'Database and audio integrity check passed with no issues.',
  'settings.maint.notifyCheckIssues':
    'Integrity check complete: DB={dbStatus} / Audio issues={issues}',
  'settings.maint.notifyCacheCleaned':
    'Cleaned cache and temporary files ({files} files / {size} freed). Generated audio and DB are protected.',
  'settings.maint.notifyDiagExported':
    'Exported diagnostics JSON ({filename}). OAuth credentials and script text are excluded.',
  'settings.maint.storage.database': 'SQLite DB',
  'settings.maint.storage.outputs_takes': 'Generated Audio (Takes)',
  'settings.maint.storage.outputs_variants': 'Processed Audio (Variants)',
  'settings.maint.storage.assets': 'Managed Audio Assets',
  'settings.maint.storage.exports': 'Exports',
  'settings.maint.storage.backups': 'Backups',
  'settings.maint.storage.cache_previews': 'Preview Cache',
  'settings.maint.storage.cache_waveforms': 'Waveform Cache',
  'settings.maint.storage.logs': 'Logs',
};
