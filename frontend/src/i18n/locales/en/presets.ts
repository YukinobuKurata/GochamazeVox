import type { jaPresets } from '../ja/presets';

export const enPresets: Record<keyof typeof jaPresets, string> = {
  // Toasts & notifications
  'presets.toast.bootstrapLocal':
    'Registered local default assets (Created: {created} / Skipped existing: {skipped}).',
  'presets.toast.charRequired': 'Please enter both a Character ID (alphanumeric) and a Display Name.',
  'presets.toast.charCreated': 'Registered character "{name}".',
  'presets.toast.presetNameRequired': 'Please enter a preset name.',
  'presets.toast.presetCreated': 'Created preset "{name}".',
  'presets.toast.presetDeleted': 'Deleted preset "{name}".',
  'presets.toast.presetDuplicated': 'Duplicated preset: {name}',
  'presets.toast.exportSingleSaved': 'Saved preset "{name}" ({path}).',
  'presets.toast.exportSingleDownloaded': 'Exported preset "{name}" ({filename}).',
  'presets.toast.exportAllSaved': 'Saved all presets for {charName} ({count}) ({path}).',
  'presets.toast.exportAllDownloaded': 'Exported all presets for {charName} ({count}) ({filename}).',
  'presets.toast.imported': 'Imported {count} preset(s) into {charName} ({names}).',
  'presets.toast.importError': 'Preset import error: {message}',
  'presets.toast.thumbnailUpdated': 'Updated character thumbnail.',
  'presets.toast.explorerError':
    'File Explorer launch error: {message} (you can also use the in-app browser on the right)',
  'presets.toast.saved': 'Saved preset settings (existing Takes are unaffected).',
  'presets.toast.previewGenerated': 'Generated audition preview audio.',
  'presets.toast.refAssetSelected': 'Set reference audio to "{filename}" (click Save to apply).',

  // Native file dialogs
  'presets.dialog.saveSingleJson': 'Save Preset JSON',
  'presets.dialog.saveAllJson': 'Save All Presets JSON',
  'presets.dialog.openImportJson': 'Select Preset JSON to Import',
  'presets.dialog.pickRefAudioMulti': 'Select Reference Audio Files (Multiple)',
  'presets.dialog.pickRefAudio': 'Select Reference Audio File',
  'presets.dialog.pickSpeakerInversion': 'Select Speaker Inversion (.speaker.safetensors)',
  'presets.dialog.pickLoraFolder': 'Select PEFT LoRA Adapter Folder',
  'presets.dialog.pickLoraDir': 'Select PEFT LoRA Adapter Directory',
  'presets.dialog.pickThumbnail': 'Select Character Thumbnail Image',

  // Empty states & resizer
  'presets.empty.noCharacter':
    'Select a character, or click "Add" or "Register Local Defaults" in the top-left.',
  'presets.empty.noPreset': '"{name}" does not have any presets yet.',
  'presets.empty.createPresetBtn': 'Create New Preset',
  'presets.empty.importJsonBtn': 'Import from JSON',
  'presets.defaultNewPresetName': 'Standard Preset',
  'presets.resizer.aria': 'Resize Audition & Reference Comparison Bench',
  'presets.resizer.titleVertical': 'Drag vertically to adjust Audition Bench height',
  'presets.resizer.titleHorizontal': 'Drag horizontally to adjust Audition Bench width',

  // Character Sidebar
  'presets.sidebar.heading': 'Characters ({count})',
  'presets.sidebar.bootstrapLocal': 'Register Local Defaults',
  'presets.sidebar.orderUpdated': 'Updated character order.',
  'presets.sidebar.dragTitle': 'Drag to reorder characters',
  'presets.sidebar.dragAria': 'Drag to reorder {name}',
  'presets.sidebar.presetCountMeta': '{slug} · {count} presets',
  'presets.sidebar.moveUpTitle': 'Move up',
  'presets.sidebar.moveUpAria': 'Move {name} up',
  'presets.sidebar.moveDownTitle': 'Move down',
  'presets.sidebar.moveDownAria': 'Move {name} down',

  // Preset Toolbar
  'presets.toolbar.thumbnail': 'Thumbnail',
  'presets.toolbar.selectPresetAria': 'Select preset',
  'presets.toolbar.defaultBadge': '★Default',
  'presets.toolbar.newPresetTitle': 'Create new preset',
  'presets.toolbar.new': 'New',
  'presets.toolbar.duplicateTitle': 'Duplicate selected preset',
  'presets.toolbar.deleteTitle': 'Delete selected preset',
  'presets.toolbar.export': 'Export',
  'presets.toolbar.exportSingle': 'Export selected preset',
  'presets.toolbar.exportAll': 'Export all presets for this character ({count})',
  'presets.toolbar.importTitle': 'Import an exported preset JSON into this character',

  // Preset Form Body
  'presets.form.basicCardTitle': 'Basic Info & Base Model',
  'presets.form.presetName': 'Preset Name',
  'presets.form.baseModel': 'Base Model',
  'presets.form.modelOption': '{label} ({id} / est. {vram}GiB)',
  'presets.form.precisionFp32': 'FP32 (Recommended for Standard)',
  'presets.form.precisionBf16': 'BF16 (Recommended for INT8)',
  'presets.form.voiceCardTitle': 'Voice & Performance Settings (Base Caption & Speed)',
  'presets.form.baseCaption': 'Base Caption',
  'presets.form.baseCaptionPlaceholder':
    'e.g., Bright, friendly voice. Intelligent and natural delivery.',
  'presets.form.emojiTitle': '{label} ({desc})',
  'presets.form.durationMode': 'Default Duration Control',
  'presets.form.durationModeAuto': 'Auto (Model-estimated, recommended)',
  'presets.form.durationModeSpeed': 'Generation Speed Ratio (duration_scale)',
  'presets.form.durationModeSeconds': 'Target Audio Duration (fixed seconds)',
  'presets.form.durationModeNote':
    'Note: Generation speed ratio and target duration are mutually exclusive (managed separately from post-generation FFmpeg speed processing).',
  'presets.form.defaultSpeed': 'Default Speed Ratio',
  'presets.form.defaultSpeedHint': '(1.00 = normal / 1.15 = slightly faster)',
  'presets.form.targetSeconds': 'Default Target Duration (s)',
  'presets.form.targetSecondsPlaceholder': 'e.g. 3.5',
  'presets.form.targetSecondsHint':
    's (extremely short or long values may cause skipped or repeated words)',
  'presets.form.dictCardTitle': 'Pronunciation Dictionaries for This Preset (Character / Domain)',
  'presets.form.dictNote':
    'Note: The global dictionary is always active. Checked dictionaries are additionally applied when generating with this preset.',
  'presets.form.dictEmpty':
    'No assignable character or domain dictionaries yet (you can create them in the Dictionary tab).',
  'presets.form.dictScopeCharacter': 'Character',
  'presets.form.dictScopeDomain': 'Domain',
  'presets.form.advancedSummary': 'Advanced Settings (CFG, Steps, Schedule)',
  'presets.form.scheduleLinear': 'linear (Standard)',
  'presets.form.scheduleSway': 'sway (For low steps)',

  // Speaker Mode & Reference Assets
  'presets.assets.speakerCardTitle':
    'Speaker Mode & Reference Assets (Windows File Explorer supported)',
  'presets.assets.speakerModeNote':
    'Note: Per the official Irodori-TTS specification, Reference Audio, Speaker Inversion, Latent, and No Reference are mutually exclusive (toggle LoRA independently in the card below).',
  'presets.assets.siMismatchTitle': 'Speaker Inversion does not match the base model family.',
  'presets.assets.siMismatchDetail':
    'Small SI (768-dim) cannot be combined with a Large model (1280-dim).',
  'presets.assets.fixSwitchToSmall': 'Switch Base Model to v4.1 Small',
  'presets.assets.fixSwitchToRefWav': 'Switch Speaker Mode to Reference Audio (Single WAV)',
  'presets.assets.refAudioLabel': 'Reference Audio',
  'presets.assets.refAudioPlaceholder':
    'Path to reference WAV/FLAC file(s) (semicolon-separated for multiple)',
  'presets.assets.pickRefAudioTitle': 'Select reference audio in Windows File Explorer',
  'presets.assets.picking': 'Selecting...',
  'presets.assets.browseEllipsis': 'Browse...',
  'presets.assets.pickFromLedgerTitle': 'Select reference audio from Audio Assets library',
  'presets.assets.pickFromLedger': 'From Library',
  'presets.assets.inAppBrowserTitle': 'Select with in-app file browser',
  'presets.assets.inAppRefAudioAria': 'Select reference audio with in-app file browser',
  'presets.assets.siPlaceholder': 'Optional: path to .speaker.safetensors file',
  'presets.assets.pickSiTitle': 'Select .speaker.safetensors in Windows File Explorer',
  'presets.assets.inAppSiAria': 'Select Speaker Inversion with in-app file browser',
  'presets.assets.clearSettingTitle': 'Clear setting',
  'presets.assets.clearSiAria': 'Clear Speaker Inversion',
  'presets.assets.loraCardTitle': 'LoRA Adapter (Optional, combinable independently with speaker mode)',
  'presets.assets.useLoraLabel': 'Use LoRA with this preset',
  'presets.assets.loraMismatchTitle': 'Base model and LoRA family (Small / Large) do not match.',
  'presets.assets.loraMismatchDetail': 'Generation will fail with this combination.',
  'presets.assets.fixDisableLora': 'Disable LoRA (keep path)',
  'presets.assets.loraFolderLabel': 'LoRA Folder',
  'presets.assets.loraPlaceholder': 'Optional: PEFT LoRA folder (containing adapter_config.json)',
  'presets.assets.pickLoraTitle': 'Select LoRA folder in Windows folder dialog',
  'presets.assets.folderEllipsis': 'Folder...',
  'presets.assets.inAppLoraAria': 'Select LoRA folder with in-app file browser',
  'presets.assets.clearLoraAria': 'Clear LoRA adapter',
  'presets.assets.loraNote':
    'Note: When LoRA is enabled, it is combined with Reference Audio or Speaker Inversion. Turning it off keeps the path saved while generating with only the base model and speaker mode.',

  // Speaker mode cards & asset status badges
  'presets.modeCard.ref_wav.title': 'Reference Audio (Single WAV)',
  'presets.modeCard.ref_wav.desc': 'Clone voice from a single reference clip',
  'presets.modeCard.ref_wavs.title': 'Multiple Reference Audio',
  'presets.modeCard.ref_wavs.desc': 'Concatenate multiple WAV files in order',
  'presets.modeCard.ref_embed.title': 'Speaker Inversion',
  'presets.modeCard.ref_embed.desc': 'Use .speaker.safetensors',
  'presets.modeCard.no_ref.title': 'No Reference (Caption only)',
  'presets.modeCard.no_ref.desc': 'Generate from Caption only (toggle LoRA below)',
  'presets.modeCard.ref_latent.title': 'Reference Latent',
  'presets.modeCard.ref_latent.desc': 'Use pre-extracted .pt',
  'presets.modeCard.ref_latents.title': 'Multiple Latents',
  'presets.modeCard.ref_latents.desc': 'Use multiple .pt files',
  'presets.badge.unsetTipLora': 'LoRA adapter is not set (leave blank if unused)',
  'presets.badge.unsetTipSi':
    'Speaker Inversion file is not set (leave blank when using reference audio mode, etc.)',
  'presets.badge.unsetTipAudio': 'Reference audio file is not set',
  'presets.badge.unsavedTip': 'Path changed. Save the preset to refresh file verification',
  'presets.badge.unsaved': '● Unsaved',
  'presets.badge.okLora': '✓ LoRA Verified',
  'presets.badge.okFile': '✓ File Verified',
  'presets.badge.okTipLora': 'Verified that adapter_config.json exists in the specified folder',
  'presets.badge.okTipFile': 'Verified that the file exists at the specified path',
  'presets.badge.invalidFormatTip':
    'Folder exists, but adapter_config.json was not found (select a PEFT LoRA folder)',
  'presets.badge.invalidFormat': '✕ Missing Config',
  'presets.badge.missingTip': 'Specified path not found. Check whether it was moved or deleted',
  'presets.badge.missing': '✕ Not Found',
  'presets.badge.loraOffTip': 'Path is kept saved, but LoRA will not be used during generation',
  'presets.badge.loraOff': 'Off (Path kept)',
  'presets.badge.loraUnsavedTip':
    'Path changed. Save to refresh file verification and compatibility check',
  'presets.badge.loraMismatchTip':
    'Base model and LoRA hidden dimensions (Small 1280 / Large 2048) do not match',
  'presets.badge.loraMismatch': '✕ Model Mismatch',

  // Audition Bench
  'presets.audition.defaultSampleText':
    'Hello. Today I will explain the structure of a traditional stage.',
  'presets.audition.meta': '{seconds}s / seed={seed} / elapsed {elapsed}s{mock}',
  'presets.audition.title': 'Audition & Reference Comparison Bench',
  'presets.audition.expandTitle': 'Expand Audition Bench',
  'presets.audition.collapseTitle': 'Minimize Audition Bench',
  'presets.audition.expand': 'Expand',
  'presets.audition.collapse': 'Minimize',
  'presets.audition.emptyState':
    'Select a character and preset to audition reference audio and generate test readings here.',
  'presets.audition.testGenTitle': 'Audition Test Generation (Ruby supported)',
  'presets.audition.textPlaceholder':
    'Enter a test line to audition... (supports inline ruby syntax)',
  'presets.audition.running': 'Saving & Generating...',
  'presets.audition.runBtn': 'Save Settings & Generate Preview',
  'presets.audition.openFileTitle': 'Reveal generated preview audio file in Explorer',
  'presets.audition.openFolderTitle': 'Open preview audio folder in Explorer',
  'presets.audition.cacheNote': 'Note: Saved in cache directory (cleared by Cache Cleanup in Settings).',
  'presets.audition.refCompareTitle': 'Compare Reference Audio',
  'presets.audition.refEmpty':
    'No reference audio set. Click "Browse..." in the center panel to select a WAV file and audition it here.',

  // Preset Modals
  'presets.modal.newChar.title': 'Register New Character',
  'presets.modal.newChar.submit': 'Register',
  'presets.modal.newChar.slugLabel': 'Character ID *',
  'presets.modal.newChar.slugPlaceholder': 'Alphanumeric (e.g. speaker_a)',
  'presets.modal.newChar.nameLabel': 'Display Name *',
  'presets.modal.newChar.namePlaceholder': 'e.g. Character A',
  'presets.toolbar.editCharTitle': 'Edit character ID and display name',
  'presets.toast.charUpdated': 'Updated character "{name}" (ID: {slug}).',
  'presets.modal.editChar.title': 'Edit Character Info',
  'presets.modal.editChar.slugNote':
    'Note: Changing ID (slug) or display name will not break dialogue assignments or existing Takes. However, existing CSV/Sheets files referencing the old ID will require manual mapping on re-import.',
  'presets.modal.newPreset.title': 'Create New Preset ({name})',
  'presets.modal.newPreset.nameLabel': 'Preset Name *',
  'presets.modal.newPreset.namePlaceholder': 'e.g. Narration / Upbeat',
  'presets.modal.deletePreset.title': 'Delete this preset?',
  'presets.modal.deletePreset.confirm': 'Delete',
  'presets.modal.deletePreset.bodyPrefix': 'You are about to delete preset ',
  'presets.modal.deletePreset.bodyNameQuote': '"{name}"',
  'presets.modal.deletePreset.bodySuffix': '.',
  'presets.modal.deletePreset.noteBase':
    'Note: Previously generated audio Takes and snapshot history will not be deleted.',
  'presets.modal.deletePreset.noteDefaultTransfer':
    ' The default flag will automatically transfer to another remaining preset.',
  'presets.modal.refAsset.title': 'Select Reference Audio from Asset Library',
  'presets.modal.refAsset.loading': 'Loading asset library...',
  'presets.modal.refAsset.empty':
    'No selectable audio assets are registered yet. You can add them in the Audio Library tab.',
  'presets.modal.refAsset.colFile': 'Filename / Content',
  'presets.modal.refAsset.colChar': 'Character',
  'presets.modal.refAsset.colAction': 'Action',
  'presets.modal.refAsset.unassigned': 'Unassigned',
};
