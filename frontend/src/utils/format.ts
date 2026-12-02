import { translate, translateDynamic, type Locale } from '../i18n';
import type { AppliedReplacement, FilenamePlaceholderInfo } from '../types/api';

export function formatDurationMs(
  ms: number | null | undefined,
  locale: Locale = 'ja',
): string {
  if (!ms || ms <= 0) return '-';
  const unit = locale === 'en' ? 's' : '秒';
  return `${(ms / 1000).toFixed(2)}${unit}`;
}

export function getGenerationStatusMeta(
  status: string,
  locale: Locale = 'ja',
): { label: string; badgeClass: string; symbol: string } {
  const base = GENERATION_STATUS_META[status] ?? {
    label: status,
    badgeClass: 'badge-muted',
    symbol: '・',
  };
  return {
    ...base,
    label: translateDynamic(locale, `status.gen.${status}`, base.label),
  };
}

export function getReviewStatusMeta(
  status: string,
  locale: Locale = 'ja',
): { label: string; badgeClass: string; symbol: string } {
  const base = REVIEW_STATUS_META[status] ?? {
    label: status,
    badgeClass: 'badge-muted',
    symbol: '・',
  };
  return {
    ...base,
    label: translateDynamic(locale, `status.review.${status}`, base.label),
  };
}

export function getStalenessFlagMeta(
  flag: string,
  locale: Locale = 'ja',
): { label: string; shortLabel: string; badgeClass: string; description: string } {
  const base = STALENESS_FLAG_META[flag] ?? {
    label: flag,
    shortLabel: flag,
    badgeClass: 'badge-warn',
    description: '',
  };
  return {
    ...base,
    label: translateDynamic(locale, `staleness.${flag}.label`, base.label),
    shortLabel: translateDynamic(locale, `staleness.${flag}.short`, base.shortLabel),
    description: translateDynamic(locale, `staleness.${flag}.desc`, base.description),
  };
}

export function getSpeakerModeLabel(mode: string, locale: Locale = 'ja'): string {
  const fallback = SPEAKER_MODE_LABELS[mode] ?? mode;
  return translateDynamic(locale, `speakerMode.${mode}`, fallback);
}

export function getIssueTagLabel(tag: string, locale: Locale = 'ja'): string {
  if (tag.startsWith('その他: ')) {
    const rest = tag.slice('その他: '.length);
    return `${translate(locale, 'issueTag.otherPrefix')}${rest}`;
  }
  if (tag.startsWith('Other: ')) {
    const rest = tag.slice('Other: '.length);
    return `${translate(locale, 'issueTag.otherPrefix')}${rest}`;
  }
  return translateDynamic(locale, `issueTag.${tag}`, tag);
}

export function getModelPresetLabel(
  modelId: string,
  fallbackLabel: string,
  locale: Locale = 'ja',
): string {
  return translateDynamic(locale, `model.${modelId}`, fallbackLabel);
}

export function localizeFilenamePlaceholders(
  placeholders: FilenamePlaceholderInfo[],
  locale: Locale = 'ja',
): FilenamePlaceholderInfo[] {
  return placeholders.map((p) => ({
    ...p,
    label: translateDynamic(locale, `placeholder.${p.token}.label`, p.label),
    description: translateDynamic(locale, `placeholder.${p.token}.desc`, p.description),
    example:
      p.token === '{text}'
        ? translateDynamic(locale, 'placeholder.{text}.example', p.example)
        : p.example,
  }));
}

export function speedToDurationScale(speed: number): number {
  if (!Number.isFinite(speed) || speed <= 0) return 1.0;
  return Number((1.0 / speed).toFixed(4));
}

export const GENERATION_STATUS_META: Record<
  string,
  { label: string; badgeClass: string; symbol: string }
> = {
  not_generated: { label: '未生成', badgeClass: 'badge-muted', symbol: '○' },
  queued: { label: '待機中', badgeClass: 'badge-info', symbol: '◷' },
  running: { label: '生成中', badgeClass: 'badge-running', symbol: '▶' },
  generated: { label: '生成済み', badgeClass: 'badge-ok', symbol: '●' },
  failed: { label: '生成失敗', badgeClass: 'badge-danger', symbol: '✕' },
  interrupted: { label: '中断', badgeClass: 'badge-warn', symbol: '!' },
  cancelled: { label: '取り消し', badgeClass: 'badge-muted', symbol: '−' },
  completed: { label: '完了', badgeClass: 'badge-ok', symbol: '✓' },
};

export const REVIEW_STATUS_META: Record<
  string,
  { label: string; badgeClass: string; symbol: string }
> = {
  unreviewed: { label: '未確認', badgeClass: 'badge-muted', symbol: '・' },
  adopted: { label: '採用', badgeClass: 'badge-adopted', symbol: '★' },
  rejected: { label: '不採用', badgeClass: 'badge-muted', symbol: '×' },
  hold: { label: '保留', badgeClass: 'badge-warn', symbol: '△' },
  needs_retake: { label: '要リテイク', badgeClass: 'badge-danger', symbol: '↻' },
};

export const STALENESS_FLAG_META: Record<
  string,
  { label: string; shortLabel: string; badgeClass: string; description: string }
> = {
  script_changed: {
    label: '台本変更あり',
    shortLabel: '台本変更',
    badgeClass: 'badge-warn',
    description: 'セリフ本文または読み上げテキストが生成時から変化しています（再生成推奨）',
  },
  dictionary_changed: {
    label: '辞書変更あり',
    shortLabel: '辞書変更',
    badgeClass: 'badge-warn',
    description: '読み上げ辞書の変更により実際の読み上げ文が変化しています（再生成推奨）',
  },
  settings_changed: {
    label: '設定変更あり',
    shortLabel: '設定変更',
    badgeClass: 'badge-warn',
    description: 'Caption・話速・目標秒数・モデル等の生成設定が変化しています（再生成推奨）',
  },
  asset_changed: {
    label: '参照素材変更あり',
    shortLabel: '素材変更',
    badgeClass: 'badge-danger',
    description: '参照音声・Speaker Inversion・LoRA が変更または更新・欠損しています（再生成推奨）',
  },
  post_process_changed: {
    label: '再加工推奨',
    shortLabel: '再加工推奨',
    badgeClass: 'badge-info',
    description: '後処理の話速設定が現在の採用音声と異なります（元Takeからの再加工推奨）',
  },
};

export const ISSUE_TAG_OPTIONS: string[] = [
  '読み間違い',
  '発音の問題',
  'アクセントの問題',
  'イントネーションの問題',
  '声質の不一致',
  '感情・演技の不一致',
  '話速が速すぎる',
  '話速が遅すぎる',
  '音声の途中切れ',
  '読み飛ばし',
  '発話の繰り返し',
  'ノイズ',
];

export const SPEAKER_MODE_LABELS: Record<string, string> = {
  no_ref: '参照なし（Caption のみ）',
  ref_wav: '参照音声（単一 WAV）',
  ref_wavs: '複数参照音声（順序付き結合）',
  ref_embed: 'Speaker Inversion（.speaker.safetensors）',
  ref_latent: 'Reference Latent（.pt）',
  ref_latents: '複数 Reference Latent',
};

export const RECOMMENDED_SMALL_MODEL = 'Aratako/Irodori-TTS-v4.1-Small';

export function inferIrodoriModelFamily(baseModel: string | null | undefined): 'small' | 'large' | 'unknown' {
  const s = (baseModel ?? '').trim();
  if (!s) return 'unknown';
  if (s.includes('v4-Large') || s.includes('v4.1-Large')) return 'large';
  if (s.includes('v4.1-Small') || s.includes('v4-Small') || s.includes('v4.1-Anime')) return 'small';
  return 'unknown';
}

export function loraFolderName(path: string | null | undefined): string {
  if (!path) return '';
  return path.split(/[\\/]/).filter(Boolean).pop() ?? path;
}

export interface HighlightSegment {
  text: string;
  replaced?: AppliedReplacement;
}

export function buildDictionarySegments(
  sourceText: string,
  applied: AppliedReplacement[],
): HighlightSegment[] {
  if (!applied.length) {
    return sourceText ? [{ text: sourceText }] : [];
  }
  const sorted = [...applied].sort((a, b) => a.start - b.start);
  const segments: HighlightSegment[] = [];
  let cursor = 0;
  for (const item of sorted) {
    if (item.start > cursor) {
      segments.push({ text: sourceText.slice(cursor, item.start) });
    }
    segments.push({ text: item.reading, replaced: item });
    cursor = item.end;
  }
  if (cursor < sourceText.length) {
    segments.push({ text: sourceText.slice(cursor) });
  }
  return segments;
}

export interface RubySegment {
  type: 'text' | 'ruby';
  text: string;
  reading?: string;
}

const RUBY_RE = /(?:[|｜]([^|｜《》\r\n]+?)|([一-龥々ヶ〆ヵ]+))《([^《》\r\n]+?)》/g;

/** Parse inline ruby notation (e.g. `|赤い花《レッドフラワー》` or `漢字《かんじ》`) for UI rendering. */
export function parseRubySegments(input: string): RubySegment[] {
  if (!input || !input.includes('《')) {
    return input ? [{ type: 'text', text: input }] : [];
  }
  const out: RubySegment[] = [];
  let cursor = 0;
  for (const m of input.matchAll(RUBY_RE)) {
    const start = m.index ?? 0;
    if (start > cursor) {
      out.push({ type: 'text', text: input.slice(cursor, start) });
    }
    const base = m[1] ?? m[2] ?? '';
    const reading = m[3] ?? '';
    out.push({ type: 'ruby', text: base, reading });
    cursor = start + m[0].length;
  }
  if (cursor < input.length) {
    out.push({ type: 'text', text: input.slice(cursor) });
  }
  return out;
}

/** Insert or wrap the current selection in an input/textarea with `|base《reading》`. */
export function extractRubyPairs(text: string): Array<{ surface: string; reading: string }> {
  const segs = parseRubySegments(text);
  const seen = new Set<string>();
  const out: Array<{ surface: string; reading: string }> = [];
  for (const s of segs) {
    if (s.type !== 'ruby') continue;
    const surface = s.text.trim();
    const reading = (s.reading ?? '').trim();
    if (!surface || !reading) continue;
    const key = `${surface}\0${reading}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ surface, reading });
  }
  return out;
}

export function insertTextAtCursor(
  el: HTMLInputElement | HTMLTextAreaElement | null,
  currentValue: string,
  snippet: string,
  onChange: (next: string) => void,
): void {
  if (!el) {
    onChange(`${currentValue}${snippet}`);
    return;
  }
  const start = el.selectionStart ?? currentValue.length;
  const end = el.selectionEnd ?? currentValue.length;
  const next = currentValue.slice(0, start) + snippet + currentValue.slice(end);
  onChange(next);
  window.requestAnimationFrame(() => {
    el.focus();
    const pos = start + snippet.length;
    el.setSelectionRange(pos, pos);
  });
}

export function insertRubyTemplate(
  el: HTMLInputElement | HTMLTextAreaElement | null,
  currentValue: string,
  onChange: (next: string) => void,
): void {
  if (!el) {
    onChange(`${currentValue}|語句《よみ》`);
    return;
  }
  const start = el.selectionStart ?? currentValue.length;
  const end = el.selectionEnd ?? currentValue.length;
  const selected = currentValue.slice(start, end);
  const base = selected || '語句';
  const reading = selected ? '' : 'よみ';
  const snippet = `|${base}《${reading}》`;
  const next = currentValue.slice(0, start) + snippet + currentValue.slice(end);
  onChange(next);
  window.requestAnimationFrame(() => {
    el.focus();
    const caretStart = start + 1 + base.length + 1;
    const caretEnd = caretStart + reading.length;
    el.setSelectionRange(caretStart, caretEnd);
  });
}

export function sanitizeExportFilename(name: string, fallback = 'export'): string {
  const cleaned = name
    .trim()
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, '_')
    .replace(/\s+/g, '_');
  return cleaned || fallback;
}

export function formatLocalTimestamp(date: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  const yy = pad(date.getFullYear() % 100);
  const mm = pad(date.getMonth() + 1);
  const dd = pad(date.getDate());
  const hh = pad(date.getHours());
  const mi = pad(date.getMinutes());
  const ss = pad(date.getSeconds());
  return `${yy}${mm}${dd}_${hh}${mi}${ss}`;
}

export function buildTimestampedExportFilename(
  baseName: string,
  ext: string,
  fallback = 'export',
  date: Date = new Date(),
): string {
  return `${sanitizeExportFilename(baseName, fallback)}_${formatLocalTimestamp(date)}${ext}`;
}

export function downloadJsonFile(data: unknown, filename: string): void {
  const json = JSON.stringify(data, null, 2);
  const blob = new Blob([json], { type: 'application/json;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const FILENAME_PLACEHOLDER_FALLBACK: FilenamePlaceholderInfo[] = [
  {
    token: '{YYMMDD}',
    label: '生成日（YYMMDD）',
    example: '261130',
    description: '音声の生成を実行したローカル日付の下2桁西暦＋月日（例: 2026年11月30日 → 261130）。',
    targets: ['take', 'export'],
  },
  {
    token: '{order}',
    label: '並び順（4桁ゼロ埋め）',
    example: '0001',
    description: 'プロジェクト内の現在の並び順（0001, 0002, ...）。採用音声エクスポートの連番出力に最適です。',
    targets: ['take', 'export'],
  },
  {
    token: '{order_num}',
    label: '並び順（数値）',
    example: '1',
    description: 'ゼロ埋めなしの並び順（1, 2, ...）。',
    targets: ['take', 'export'],
  },
  {
    token: '{line_id}',
    label: '台本ID（固定）',
    example: '0003',
    description: '各セリフ固有の固定ID（external_id）。並び替えても変わらないため Take 管理に安定しています。',
    targets: ['take', 'export'],
  },
  {
    token: '{character}',
    label: 'キャラクターID',
    example: 'speaker_a',
    description: 'キャラクターの英数字スラッグ（例: speaker_a, speaker_b, speaker_c）。',
    targets: ['take', 'export'],
  },
  {
    token: '{take}',
    label: 'Take番号',
    example: 'take001',
    description: '生成ごとの連番 Take 識別子（take001, take002, ...）。Take ファイル命名規則専用です。',
    targets: ['take'],
  },
  {
    token: '{scene_id}',
    label: 'シーンID',
    example: 'scene01',
    description: 'セリフに設定されたシーンID（未設定時は scene）。',
    targets: ['take', 'export'],
  },
  {
    token: '{cut_id}',
    label: 'カットID',
    example: 'cut01',
    description: 'セリフに設定されたカットID（未設定時は cut）。',
    targets: ['take', 'export'],
  },
  {
    token: '{project_id}',
    label: 'プロジェクトID（先頭8文字）',
    example: 'a1b2c3d4',
    description: 'プロジェクト固有IDの先頭8文字。',
    targets: ['take', 'export'],
  },
  {
    token: '{Speaker Inversion}',
    label: 'Speaker Inversion 使用時（_SI）',
    example: '_SI',
    description:
      'Speaker Inversion を使って生成したときだけ「_SI」を挿入します（未使用時は何も挿入されません）。直前の「_」を入れず {character}{Speaker Inversion} のように配置すると綺麗です。',
    targets: ['take', 'export'],
  },
  {
    token: '{LoRA}',
    label: 'LoRA アダプター使用時（_LoRA）',
    example: '_LoRA',
    description:
      'LoRA アダプターを有効にして生成したときだけ「_LoRA」を挿入します（未使用・オフ時は何も挿入されません）。直前の「_」を入れず {character}{LoRA} のように配置すると綺麗です。',
    targets: ['take', 'export'],
  },
  {
    token: '{text}',
    label: '字幕・表示本文の先頭（既定30文字・{text:N}で文字数指定可）',
    example: '逆にハイセンス',
    description:
      '「字幕・表示本文」の先頭30文字を挿入します（ルビ記法・改行・Windows禁止文字は自動整形）。文字数を変えたい場合は {text:12} や {text:20} のように指定できます（最大60文字）。',
    targets: ['take', 'export'],
  },
  {
    token: '{target_seconds}',
    label: '目標音声長（秒）指定時（_3.5s 等）',
    example: '_3.5s',
    description:
      '話速モードを「目標音声長（秒）」にして生成したときだけ「_3.5s」（整数時は「_3s」）を挿入します（倍率モードや未指定時は何も挿入されません）。直前の「_」を入れず {character}{target_seconds} のように配置すると綺麗です。',
    targets: ['take', 'export'],
  },
  {
    token: '{variant}',
    label: '話速加工派生音声時（_speed115 等）',
    example: '_speed115',
    description:
      '採用音声が FFmpeg 話速加工の派生音声（AudioVariant）のときだけ「_speed115」等を挿入します（元の生成 Take 時は何も挿入されません）。',
    targets: ['export'],
  },
];

export function renderFilenameTemplatePreview(
  template: string,
  placeholders: FilenamePlaceholderInfo[] = FILENAME_PLACEHOLDER_FALLBACK,
): string {
  let out = (template || '').trim();
  if (!out) return 'output.wav';
  const textPlaceholder = placeholders.find((p) => p.token === '{text}');
  const sampleText = textPlaceholder?.example || '逆にハイセンス';
  out = out.replace(/\{text(?::(\d+))?\}/gi, (_m, lenStr?: string) => {
    const width = lenStr ? Math.max(1, Math.min(Number(lenStr), 60)) : 30;
    return sampleText.slice(0, width);
  });
  for (const p of placeholders) {
    if (p.token === '{text}') continue;
    out = out.split(p.token).join(p.example);
    if (p.token === '{YYMMDD}') {
      out = out.split('{yymmdd}').join(p.example);
    } else if (p.token === '{Speaker Inversion}') {
      out = out.split('{speaker inversion}').join(p.example);
    } else if (p.token === '{LoRA}') {
      out = out.split('{lora}').join(p.example);
    }
  }
  out = out.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_');
  if (!/\.[a-z0-9]{2,5}$/i.test(out)) {
    out = `${out}.wav`;
  }
  return out;
}
