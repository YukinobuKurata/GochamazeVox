export const jaQueue = {
  'queue.title': '生成キュー',
  'queue.pausedBadge': '一時停止中',
  'queue.action.resume': 'キュー再開',
  'queue.action.pause': '一時停止',
  'queue.action.cancel': '取消',
  'queue.action.moveUpTitle': 'キュー内で1つ上へ移動',
  'queue.action.moveUpAria': '1つ上へ移動',
  'queue.action.moveDownTitle': 'キュー内で1つ下へ移動',
  'queue.action.moveDownAria': '1つ下へ移動',

  'queue.toast.resumed': '生成キューを再開しました。',
  'queue.toast.pausing': '現在のジョブ完了後にキューを一時停止します。',

  'queue.kpi.queued': '待機中',
  'queue.kpi.running': '実行中',
  'queue.kpi.completed': '完了',
  'queue.kpi.failed': '失敗',
  'queue.kpi.interrupted': '中断',
  'queue.kpi.estimatedRemaining': '推定残り',

  'queue.table.status': '状態',
  'queue.table.priority': '優先度',
  'queue.table.id': 'ID',
  'queue.table.character': 'キャラクター',
  'queue.table.ttsText': '読み上げテキスト（確定スナップショット）',
  'queue.table.modelLoraOrder': 'モデル / LoRA / 順',
  'queue.table.errorNotes': 'エラー / 備考',
  'queue.table.actions': '操作',
  'queue.table.empty': '生成ジョブはまだありません。',

  'queue.priority.aria': 'ジョブ優先度',
  'queue.priority.high': '高 (10)',
  'queue.priority.normal': '通常 (100)',
  'queue.priority.low': '低 (200)',

  'queue.candidatesBadge': '{count}候補',
  'queue.mismatchRetryNote':
    '※「再試行」は投入時と同じ条件を繰り返します。プリセット修正後は「セリフ・音声生成」画面から新規生成してください。',

  'queue.strategy.script_order': '台本順',
  'queue.strategy.optimize_model_lora': 'モデル/LoRA最適化',
  'queue.strategy.by_character': 'キャラ順',
} as const;
