import { AlertTriangle, BookPlus, ChevronRight } from 'lucide-react';
import { api } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import type { EffectiveConfig, ReadingOverrideRecord } from '../../types/api';
import {
  buildDictionarySegments,
  getSpeakerModeLabel,
  getStalenessFlagMeta,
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
  const { locale, t } = useI18n();

  return (
    <details className="studio-details subtle" open>
      <summary>
        <span>
          {t('workspace.preview.summary', { count: effective.dictionary_result.applied.length })}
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
                  {t('workspace.generateWithoutLoraOnce')}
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
                const fMeta = getStalenessFlagMeta(flag, locale);
                return (
                  <span
                    key={flag}
                    className={`badge ${fMeta.badgeClass}`}
                    title={fMeta.description || flag}
                  >
                    {fMeta.label}
                  </span>
                );
              })}
            </div>
            <div className="row" style={{ gap: 4 }}>
              <button type="button" className="small" onClick={onOpenStalenessModal}>
                {t('workspace.staleness.checkDiff')}
              </button>
              <button
                type="button"
                className="small"
                onClick={async () => {
                  await api.acknowledgeStaleness(activeRow.assignment.id, 'all');
                  await loadDialogues(selectedProjectId);
                  onNotify(t('workspace.preview.acknowledgedToast'));
                }}
              >
                {t('workspace.preview.acknowledgeButton')}
              </button>
            </div>
          </div>
        )}
        {effective.dictionary_result.applied.filter((a) => a.tier >= 3).length > 0 && (
          <div style={{ marginBottom: 8 }}>
            <div className="muted" style={{ fontSize: 11, marginBottom: 4 }}>
              {t('workspace.preview.appliedDictEntries')}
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
                    title={t('workspace.preview.excludeDictEntryTitle', { surface: a.surface })}
                    onClick={async () => {
                      await api.createReadingOverride(activeRow.assignment.id, {
                        override_type: 'exclude_entry',
                        scope: 'dialogue_character',
                        excluded_entry_id: a.entry_id,
                      });
                      await loadInspector(activeRow.assignment.id);
                      onNotify(t('workspace.preview.excludedDictEntryToast', { surface: a.surface }));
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
              {t('workspace.preview.overridesHeading', { count: readingOverrides.length })}
            </div>
            <div className="row-wrap" style={{ gap: 4 }}>
              {readingOverrides.map((ov) => (
                <span key={ov.id} className="char-count-chip">
                  <span>
                    {ov.override_type === 'exclude_entry'
                      ? t('workspace.preview.overrideExcludeLabel', { surface: ov.surface })
                      : `${ov.surface}→${ov.reading}`}
                  </span>
                  <span className="muted" style={{ fontSize: 10 }}>
                    [
                    {ov.target_type === 'dialogue'
                      ? t('workspace.preview.scopeDialogue')
                      : t('workspace.preview.scopeCharacter')}
                    ]
                  </span>
                  <button
                    type="button"
                    className="char-count-chip-clear"
                    title={t('workspace.preview.deleteOverrideTitle')}
                    onClick={async () => {
                      await api.deleteReadingOverride(ov.id);
                      await loadInspector(activeRow.assignment.id);
                      onNotify(t('workspace.preview.deletedOverrideToast'));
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
              ? t('workspace.preview.rubyHint', { count: activeRowRubyPairsCount })
              : t('workspace.preview.misreadingHint')}
          </span>
          <button type="button" className="small" onClick={onOpenReadingModal}>
            <BookPlus size={12} />{' '}
            {activeRowRubyPairsCount > 0
              ? t('workspace.registerRubyToDict', { count: activeRowRubyPairsCount })
              : t('workspace.fixReadingAndRetake')}
          </button>
        </div>
        <div className="muted" style={{ fontSize: 11.5, display: 'grid', gap: 2 }}>
          <div>
            {t('workspace.preview.finalCaptionLabel')}{' '}
            <strong>{effective.caption ?? t('workspace.preview.noneParens')}</strong>{' '}
            <span className="mono">[{effective.provenance.caption}]</span>
          </div>
          <div>
            {t('workspace.preview.modelLabel')}{' '}
            <span className="mono">{effective.base_model.split('/').pop()}</span> /{' '}
            {t('workspace.preview.speakerLabel')}{' '}
            <span className="mono">{getSpeakerModeLabel(effective.speaker_mode, locale)}</span>
          </div>
          <div>
            LoRA:{' '}
            <strong>
              {effective.lora_enabled && effective.lora_adapter
                ? t('workspace.preview.loraActive', {
                    folder: loraFolderName(effective.lora_adapter),
                  })
                : effective.lora_adapter_configured
                  ? skipLoraOnce
                    ? t('workspace.preview.loraOffOnce')
                    : t('workspace.preview.loraOffKeepPath')
                  : t('common.none')}
            </strong>
          </div>
          <div>
            {t('workspace.preview.durationLabel')}{' '}
            <span className="mono">{effective.duration_mode}</span>
            {t('workspace.preview.durationDetail', {
              speed: effective.speed.toFixed(2),
              scale: effective.duration_scale,
              fixed:
                effective.seconds != null
                  ? t('workspace.preview.fixedSecondsSuffix', { seconds: effective.seconds })
                  : '',
            })}
          </div>
        </div>
      </div>
    </details>
  );
}
