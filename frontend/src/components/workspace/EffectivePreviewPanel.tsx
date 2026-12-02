import { AlertTriangle, BookPlus, ChevronRight } from 'lucide-react';
import { api } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import type { EffectiveConfig, ReadingOverrideRecord } from '../../types/api';
import {
  SPEAKER_MODE_LABELS,
  STALENESS_FLAG_META,
  buildDictionarySegments,
  loraFolderName,
} from '../../utils/format';
import type { FlatRow } from './types';

interface EffectivePreviewPanelProps {
  selectedProjectId: string | null;
  activeRow: FlatRow;
  activeRowRubyPairsCount: number;
  effective: EffectiveConfig;
  readingOverrides: ReadingOverrideRecord[];
  skipLoraOnce: boolean;
  onEnqueueSelected: (ids?: string[], opts?: { useLora?: boolean; numCandidates?: number }) => Promise<void>;
  onOpenStalenessModal: () => void;
  onOpenReadingModal: () => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function EffectivePreviewPanel({
  selectedProjectId,
  activeRow,
  activeRowRubyPairsCount,
  effective,
  readingOverrides,
  skipLoraOnce,
  onEnqueueSelected,
  onOpenStalenessModal,
  onOpenReadingModal,
  loadDialogues,
  loadInspector,
  onNotify,
}: EffectivePreviewPanelProps) {
  return (
    <details className="studio-details subtle" open>
      <summary>
        <span>
          Irodori-TTS 送信前プレビュー（辞書適用 {effective.dictionary_result.applied.length} 件）
        </span>
        <span className="details-chevron" aria-hidden="true">
          <ChevronRight size={14} />
        </span>
      </summary>
      <div className="studio-details-body">
        {effective.errors.length > 0 && (
          <div className="callout-danger" role="alert">
            <div>{effective.errors.join(' / ')}</div>
            {(effective.error_codes ?? []).includes('LORA_MODEL_MISMATCH') && (
              <div style={{ marginTop: 6 }}>
                <button
                  type="button"
                  className="small"
                  onClick={() =>
                    void onEnqueueSelected([activeRow.assignment.id], {
                      useLora: false,
                    })
                  }
                >
                  LoRA なしでこの回だけ生成
                </button>
              </div>
            )}
          </div>
        )}
        {effective.warnings.length > 0 && (
          <div
            className="badge badge-warn"
            style={{ display: 'block', marginBottom: 6, padding: 6 }}
          >
            {effective.warnings.join(' / ')}
          </div>
        )}
        <div className="dict-preview-box" style={{ marginBottom: 8 }}>
          {buildDictionarySegments(
            effective.input_text_before_dict,
            effective.dictionary_result.applied,
          ).map((seg, i) =>
            seg.replaced ? (
              <span
                key={i}
                className="dict-highlight"
                title={`${seg.replaced.surface} → ${seg.replaced.reading} (${seg.replaced.dictionary_name})`}
              >
                {seg.text}
              </span>
            ) : (
              <span key={i}>{seg.text}</span>
            ),
          )}
        </div>
        {(activeRow.assignment.staleness_flags?.length ?? 0) > 0 && (
          <div
            className="row-wrap"
            style={{
              justifyContent: 'space-between',
              marginBottom: 8,
              padding: '6px 8px',
              borderRadius: 6,
              border: '1px solid var(--warn)',
              fontSize: 11.5,
              gap: 6,
            }}
          >
            <div className="row-wrap" style={{ gap: 4, alignItems: 'center' }}>
              <AlertTriangle size={13} style={{ color: 'var(--warn)' }} />
              {activeRow.assignment.staleness_flags.map((flag) => {
                const fMeta = STALENESS_FLAG_META[flag];
                return (
                  <span
                    key={flag}
                    className={`badge ${fMeta?.badgeClass ?? 'badge-warn'}`}
                    title={fMeta?.description ?? flag}
                  >
                    {fMeta?.label ?? flag}
                  </span>
                );
              })}
            </div>
            <div className="row" style={{ gap: 4 }}>
              <button type="button" className="small" onClick={onOpenStalenessModal}>
                差分確認
              </button>
              <button
                type="button"
                className="small"
                onClick={async () => {
                  await api.acknowledgeStaleness(activeRow.assignment.id, 'all');
                  await loadDialogues(selectedProjectId);
                  onNotify('差分警告を確認済みにし、既存の採用音声を維持しました。');
                }}
              >
                確認済みにする
              </button>
            </div>
          </div>
        )}
        {effective.dictionary_result.applied.filter((a) => a.tier >= 3).length > 0 && (
          <div style={{ marginBottom: 8 }}>
            <div className="muted" style={{ fontSize: 11, marginBottom: 4 }}>
              適用中の辞書項目（× でこのセリフ×キャラのみ除外）：
            </div>
            <div className="row-wrap" style={{ gap: 4 }}>
              {Array.from(
                new Map(
                  effective.dictionary_result.applied
                    .filter((a) => a.tier >= 3)
                    .map((a) => [a.entry_id, a]),
                ).values(),
              ).map((a) => (
                <span key={a.entry_id} className="char-count-chip">
                  <span>
                    {a.surface}→{a.reading}
                  </span>
                  <span className="muted" style={{ fontSize: 10 }}>
                    ({a.dictionary_name})
                  </span>
                  <button
                    type="button"
                    className="char-count-chip-clear"
                    title={`「${a.surface}」の辞書項目をこのセリフ×キャラでは適用しない`}
                    onClick={async () => {
                      await api.createReadingOverride(activeRow.assignment.id, {
                        override_type: 'exclude_entry',
                        scope: 'dialogue_character',
                        excluded_entry_id: a.entry_id,
                      });
                      await loadInspector(activeRow.assignment.id);
                      onNotify(`「${a.surface}」の辞書適用をこのセリフから除外しました。`);
                    }}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}
        {readingOverrides.length > 0 && (
          <div style={{ marginBottom: 8 }}>
            <div className="muted" style={{ fontSize: 11, marginBottom: 4 }}>
              個別読み上書き・除外ルール（{readingOverrides.length}件）：
            </div>
            <div className="row-wrap" style={{ gap: 4 }}>
              {readingOverrides.map((ov) => (
                <span key={ov.id} className="char-count-chip">
                  <span>
                    {ov.override_type === 'exclude_entry'
                      ? `除外: ${ov.surface}`
                      : `${ov.surface}→${ov.reading}`}
                  </span>
                  <span className="muted" style={{ fontSize: 10 }}>
                    [{ov.target_type === 'dialogue' ? 'セリフ共通' : 'キャラ固有'}]
                  </span>
                  <button
                    type="button"
                    className="char-count-chip-clear"
                    title="この個別ルールを削除"
                    onClick={async () => {
                      await api.deleteReadingOverride(ov.id);
                      await loadInspector(activeRow.assignment.id);
                      onNotify('個別読み方ルールを解除しました。');
                    }}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}
        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
          <span className="muted" style={{ fontSize: 11.5 }}>
            {activeRowRubyPairsCount > 0
              ? `このセリフ内のルビ（${activeRowRubyPairsCount}件）を辞書へ登録できます:`
              : '誤読を見つけた場合はこちらから1クリック登録:'}
          </span>
          <button type="button" className="small" onClick={onOpenReadingModal}>
            <BookPlus size={12} />{' '}
            {activeRowRubyPairsCount > 0
              ? `ルビを辞書登録 (${activeRowRubyPairsCount}件)`
              : '読み修正＆リテイク'}
          </button>
        </div>
        <div className="muted" style={{ fontSize: 11.5, display: 'grid', gap: 2 }}>
          <div>
            最終Caption: <strong>{effective.caption ?? '（なし）'}</strong>{' '}
            <span className="mono">[{effective.provenance.caption}]</span>
          </div>
          <div>
            モデル: <span className="mono">{effective.base_model.split('/').pop()}</span> / 話者:{' '}
            <span className="mono">
              {SPEAKER_MODE_LABELS[effective.speaker_mode] ?? effective.speaker_mode}
            </span>
          </div>
          <div>
            LoRA:{' '}
            <strong>
              {effective.lora_enabled && effective.lora_adapter
                ? `使用中（${loraFolderName(effective.lora_adapter)}）`
                : effective.lora_adapter_configured
                  ? skipLoraOnce
                    ? 'オフ（今回のみ）'
                    : 'オフ（パス保持）'
                  : 'なし'}
            </strong>
          </div>
          <div>
            長さ: <span className="mono">{effective.duration_mode}</span>（
            {effective.speed.toFixed(2)}x / scale={effective.duration_scale}
            {effective.seconds != null ? ` / ${effective.seconds}s固定` : ''}）
          </div>
        </div>
      </div>
    </details>
  );
}
