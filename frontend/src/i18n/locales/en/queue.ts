import type { jaQueue } from '../ja/queue';

export const enQueue: Record<keyof typeof jaQueue, string> = {
  'queue.title': 'Generation Queue',
  'queue.pausedBadge': 'Paused',
  'queue.action.resume': 'Resume Queue',
  'queue.action.pause': 'Pause',
  'queue.action.cancel': 'Cancel',
  'queue.action.moveUpTitle': 'Move up one position in queue',
  'queue.action.moveUpAria': 'Move up one position',
  'queue.action.moveDownTitle': 'Move down one position in queue',
  'queue.action.moveDownAria': 'Move down one position',

  'queue.toast.resumed': 'Resumed the generation queue.',
  'queue.toast.pausing': 'Queue will pause after the current job completes.',

  'queue.kpi.queued': 'Queued',
  'queue.kpi.running': 'Running',
  'queue.kpi.completed': 'Completed',
  'queue.kpi.failed': 'Failed',
  'queue.kpi.interrupted': 'Interrupted',
  'queue.kpi.estimatedRemaining': 'Est. Remaining',

  'queue.table.status': 'Status',
  'queue.table.priority': 'Priority',
  'queue.table.id': 'ID',
  'queue.table.character': 'Character',
  'queue.table.ttsText': 'TTS Reading Text (Frozen Snapshot)',
  'queue.table.modelLoraOrder': 'Model / LoRA / Order',
  'queue.table.errorNotes': 'Error / Notes',
  'queue.table.actions': 'Actions',
  'queue.table.empty': 'No generation jobs yet.',

  'queue.priority.aria': 'Job priority',
  'queue.priority.high': 'High (10)',
  'queue.priority.normal': 'Normal (100)',
  'queue.priority.low': 'Low (200)',

  'queue.candidatesBadge': '{count} candidates',
  'queue.mismatchRetryNote':
    'Note: "Retry" repeats the exact settings from when the job was queued. After fixing the preset, start a new generation from the Workspace tab.',

  'queue.strategy.script_order': 'Script Order',
  'queue.strategy.optimize_model_lora': 'Model/LoRA Optimized',
  'queue.strategy.by_character': 'By Character',
};
