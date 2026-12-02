import type { jaLibrary } from '../ja/library';

export const enLibrary: Record<keyof typeof jaLibrary, string> = {
  // Header & tabs
  'library.title': 'Audio Asset Library',
  'library.tabListAria': 'Library type',
  'library.tab.generated': 'Generated Audio (All Projects)',
  'library.tab.assets': 'External & Reference Ledger ({count})',
  'library.action.reload': 'Reload',
  'library.action.registerSingle': 'Register Single File',
  'library.action.scanFolder': 'Bulk Register Folder',
  'library.action.verifyAssets': 'Check Missing & Duplicates',
  'library.action.promote': 'Use as Reference',

  // Asset types & storage modes
  'library.assetType.reference': 'Reference Audio',
  'library.assetType.external_voice': 'External Voice',
  'library.assetType.sfx': 'SFX / Sound Effect',
  'library.assetType.other': 'Other',
  'library.storage.managed': 'Managed Copy',
  'library.storage.reference': 'Reference Only',

  // Shared filter / column / field labels
  'library.filter.characterAria': 'Filter by character',
  'library.filter.allCharacters': 'All Characters',
  'library.filter.projectAria': 'Filter by project',
  'library.filter.allProjects': 'All Projects',
  'library.filter.categoryAria': 'Filter by category',
  'library.filter.allCategories': 'All Categories',
  'library.filter.audioKindAria': 'Audio kind',
  'library.filter.kindAll': 'Takes + Variants',
  'library.filter.kindTake': 'Original Takes Only',
  'library.filter.kindVariant': 'Variants Only',
  'library.filter.reviewStatusAria': 'Review status',
  'library.filter.allStatuses': 'All Statuses',
  'library.filter.adoptedOnly': 'Adopted (★) only',
  'library.filter.durationLabel': 'Length (s):',
  'library.filter.minSecPlaceholder': 'Min',
  'library.filter.rangeSep': '–',
  'library.filter.maxSecPlaceholder': 'Max',

  'library.col.audition': 'Play',
  'library.col.characterKind': 'Character / Type',
  'library.col.projectId': 'Project / ID',
  'library.col.textNotes': 'Dialogue / Caption & Notes',
  'library.col.durationSpeed': 'Length / Speed',
  'library.col.statusReuse': 'Status / Reuse',
  'library.col.actions': 'Actions',

  'library.field.storageMode': 'Storage Mode',
  'library.field.character': 'Character',
  'library.field.characterOptional': 'Character (Optional)',
  'library.field.unassigned': 'Unassigned',
  'library.field.assetType': 'Asset Type',
  'library.field.content': 'Spoken Content',
  'library.field.category': 'Category',
  'library.field.categoryOptional': 'Category (Optional)',
  'library.field.emotion': 'Emotion',
  'library.field.notes': 'Notes',
  'library.field.notesOptional': 'Notes (Optional)',

  // Generated audio sub-tab
  'library.gen.searchPlaceholder': 'Search dialogue, Caption, emotion, project…',
  'library.gen.searching': 'Searching…',
  'library.gen.countSummary': '{shown} / {total} items',
  'library.gen.loading': 'Loading audio library…',
  'library.gen.emptyAdopted':
    'No adopted audio matches your filters. Uncheck "Adopted (★) only" to view all Takes and Variants.',
  'library.gen.emptyAll': 'No generated audio matches your filters.',
  'library.gen.noId': '(No ID)',
  'library.gen.notesPrefix': 'Notes: {notes}',

  // Badges & tooltips
  'library.badge.variant': 'Variant',
  'library.badge.variantSpeed': 'Variant {speed}x',
  'library.badge.takeNum': 'Take #{num}',
  'library.badge.fileMissing': 'Missing File',
  'library.badge.reuseCount': 'Reused {count}x',
  'library.badge.missing': 'Missing',
  'library.badge.ok': 'OK',
  'library.badge.duplicateCount': '{count} Duplicates',
  'library.tooltip.fileNotFoundDisk': 'Audio file not found on disk',
  'library.tooltip.fileNotFound': 'File not found',
  'library.tooltip.promote': 'Register this audio as a reference asset or apply to a preset',
  'library.tooltip.relinkEdit': 'Relink path / Edit',
  'library.tooltip.editMeta': 'Edit metadata',
  'library.tooltip.deleteAsset': 'Remove from ledger (original file will not be deleted)',

  // External & reference assets sub-tab
  'library.verify.summary':
    'Total: {total} · Missing: {missing} · SHA-256 Duplicate Groups: {groups}',
  'library.assets.searchPlaceholder': 'Search filename, dialogue, notes…',
  'library.assets.typeFilterAria': 'Filter by asset type',
  'library.assets.allTypes': 'All Types',
  'library.assets.missingOnly': 'Missing files only',
  'library.assets.loading': 'Loading…',
  'library.assets.empty':
    'No external or reference audio assets registered yet. Use "Register Single File" or "Bulk Register Folder" to track existing WAV files (original files are never moved or deleted).',
  'library.assets.col.filePath': 'Filename / Path',
  'library.assets.col.contentNotes': 'Content / Category / Notes',
  'library.assets.col.durationFormat': 'Length / Format',
  'library.assets.col.status': 'Status',
  'library.assets.unassignedParen': '(Unassigned)',
  'library.assets.categoryPrefix': 'Category: {category} · ',

  // Promote modal
  'library.promote.title': 'Promote Generated Audio to Reference',
  'library.promote.storageManaged':
    'Managed Copy (safely copy into user-data/assets/reference-audio/ — recommended)',
  'library.promote.storageReference': 'Reference Only (link path without copying original file)',
  'library.promote.presetLabel': 'Also Add to Character Preset (Optional)',
  'library.promote.presetNone': '(Register to ledger only — do not add to preset)',
  'library.promote.notesPlaceholder': 'e.g. Calm tone reference audio',
  'library.promote.submitting': 'Registering…',
  'library.promote.submit': 'Register as Reference',

  // Register single asset modal
  'library.register.title': 'Register External / Reference Audio File',
  'library.register.filePathLabel': 'Audio File Path (WAV / FLAC / MP3, etc.)',
  'library.register.filePathPlaceholder': 'e.g. C:\\VoiceAssets\\speaker_a_ref.wav',
  'library.register.pickFile': 'Choose File',
  'library.register.storageReference': 'Reference Only (record path without copying original file)',
  'library.register.storageManaged': 'Managed Copy (copy into user-data/assets/reference-audio/)',
  'library.register.contentLabel': 'Spoken Content / Description (Optional)',
  'library.register.contentPlaceholder': 'e.g. I see!',
  'library.register.categoryPlaceholder': 'e.g. Backchannel',
  'library.register.submitting': 'Registering…',
  'library.register.submit': 'Register to Ledger',

  // Scan folder modal
  'library.scan.title': 'Bulk Register Audio Files from Folder',
  'library.scan.desc':
    'Scans audio files (WAV / FLAC / MP3 / M4A / OGG / OPUS) in the selected folder and registers them to the ledger. Original files will not be modified or moved.',
  'library.scan.folderLabel': 'Target Folder',
  'library.scan.folderPlaceholder': 'e.g. C:\\VoiceAssets\\References',
  'library.scan.pickFolder': 'Choose Folder',
  'library.scan.recursive': 'Include subfolders',
  'library.scan.skipDup': 'Skip identical files (matching SHA-256)',
  'library.scan.submitting': 'Scanning…',
  'library.scan.submit': 'Run Bulk Register',

  // Edit / relink asset modal
  'library.edit.title': 'Edit Audio Asset Metadata / Relink Path',
  'library.edit.filePathLabel': 'File Path (reselect if missing)',
  'library.edit.relinkFile': 'Relink File',
  'library.edit.submitting': 'Saving…',
  'library.edit.submit': 'Save Changes',

  // Native dialogs, confirms & toasts
  'library.dialog.pickAudio': 'Select audio file to register',
  'library.dialog.pickFolder': 'Select audio assets folder',
  'library.dialog.relinkAudio': 'Select audio file to relink',
  'library.confirm.deleteAsset':
    'Remove "{filename}" from the ledger?\n(The audio file on disk will not be deleted.)',
  'library.toast.promotedWithPreset':
    'Registered as reference audio and added to preset "{preset}".',
  'library.toast.promotedAsset': 'Registered as reference audio asset "{filename}".',
  'library.toast.requireFilePath': 'Please specify an audio file path.',
  'library.toast.dupExistingNote': ' (Note: {count} existing asset(s) have the same SHA-256 hash)',
  'library.toast.registeredAsset': 'Registered audio asset "{filename}" to the ledger.{dupNote}',
  'library.toast.requireFolderPath': 'Please specify a folder path.',
  'library.toast.scanComplete':
    'Folder scan complete: {registered} registered / {skipped} skipped / {errors} errors ({scanned} files found)',
  'library.toast.verifyComplete':
    'Verification complete ({total} total): {missing} missing / {dupGroups} duplicate group(s)',
  'library.toast.metadataUpdated': 'Updated audio asset metadata.',
  'library.toast.assetDeleted': 'Removed "{filename}" from the ledger (original file was kept).',
};
