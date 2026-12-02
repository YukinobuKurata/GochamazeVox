import { useI18n } from '../../../i18n';
import type { TabularImportPreviewResponse } from '../../../types/api';
import type { PreviewActionFilter } from './types';

interface ImportStepPreviewProps {
  preview: TabularImportPreviewResponse;
  filteredPreviewRows: TabularImportPreviewResponse['preview_rows'];
  previewActionFilter: PreviewActionFilter;
  previewSearch: string;
  onChangePreviewActionFilter: (filter: PreviewActionFilter) => void;
  onChangePreviewSearch: (q: string) => void;
}

export function ImportStepPreview({
  preview,
  filteredPreviewRows,
  previewActionFilter,
  previewSearch,
  onChangePreviewActionFilter,
  onChangePreviewSearch,
}: ImportStepPreviewProps) {
  const { t } = useI18n();
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      {/* Summary Badges */}
      <div className="row-wrap" style={{ gap: 8 }}>
        <span className="badge badge-ok">
          {t('modal.scriptImport.preview.summaryCreate', { count: preview.summary.create_count })}
        </span>
        <span className="badge badge-info">
          {t('modal.scriptImport.preview.summaryUpdate', { count: preview.summary.update_count })}
        </span>
        <span className="badge badge-muted">
          {t('modal.scriptImport.preview.summarySkip', { count: preview.summary.skip_count })}
        </span>
        <span className="badge badge-muted">
          {t('modal.scriptImport.preview.summaryAssignments', {
            count: preview.summary.assignment_count,
          })}
        </span>
        {preview.summary.error_count > 0 && (
          <span className="badge badge-danger">
            {t('modal.scriptImport.preview.summaryErrors', { count: preview.summary.error_count })}
          </span>
        )}
        {preview.summary.warning_count > 0 && (
          <span className="badge badge-warn">
            {t('modal.scriptImport.preview.summaryWarnings', {
              count: preview.summary.warning_count,
            })}
          </span>
        )}
      </div>

      {/* Granular Re-import Diff Summary (Phase 4A / Req 22.3) */}
      {preview.summary.diff_counts &&
        (preview.summary.diff_counts.text_changed > 0 ||
          preview.summary.diff_counts.settings_changed > 0 ||
          preview.summary.diff_counts.character_added > 0 ||
          preview.summary.diff_counts.metadata_only > 0 ||
          preview.summary.diff_counts.unchanged > 0 ||
          preview.summary.diff_counts.missing_in_source > 0) && (
          <div className="card-subtle" style={{ padding: '8px 10px', display: 'grid', gap: 6, fontSize: 11.5 }}>
            <div className="row-wrap" style={{ gap: 6, alignItems: 'center' }}>
              <strong>{t('modal.scriptImport.preview.diffTitle')}</strong>
              <span className="badge badge-ok">
                {t('modal.scriptImport.preview.diffAdded', {
                  count: preview.summary.diff_counts.added,
                })}
              </span>
              {preview.summary.diff_counts.text_changed > 0 && (
                <span className="badge badge-warn">
                  {t('modal.scriptImport.preview.diffTextChanged', {
                    count: preview.summary.diff_counts.text_changed,
                  })}
                </span>
              )}
              {preview.summary.diff_counts.settings_changed > 0 && (
                <span className="badge badge-warn">
                  {t('modal.scriptImport.preview.diffSettingsChanged', {
                    count: preview.summary.diff_counts.settings_changed,
                  })}
                </span>
              )}
              {preview.summary.diff_counts.character_added > 0 && (
                <span className="badge badge-info">
                  {t('modal.scriptImport.preview.diffCharAdded', {
                    count: preview.summary.diff_counts.character_added,
                  })}
                </span>
              )}
              {preview.summary.diff_counts.metadata_only > 0 && (
                <span className="badge badge-muted">
                  {t('modal.scriptImport.preview.diffMetaOnly', {
                    count: preview.summary.diff_counts.metadata_only,
                  })}
                </span>
              )}
              {preview.summary.diff_counts.unchanged > 0 && (
                <span className="badge badge-muted">
                  {t('modal.scriptImport.preview.diffUnchanged', {
                    count: preview.summary.diff_counts.unchanged,
                  })}
                </span>
              )}
              {preview.summary.diff_counts.missing_in_source > 0 && (
                <span className="badge badge-danger">
                  {t('modal.scriptImport.preview.diffMissing', {
                    count: preview.summary.diff_counts.missing_in_source,
                  })}
                </span>
              )}
            </div>
            {preview.missing_in_source && preview.missing_in_source.length > 0 && (
              <details>
                <summary style={{ cursor: 'pointer', color: 'var(--warn)' }}>
                  {t('modal.scriptImport.preview.missingDetailsSummary', {
                    count: preview.missing_in_source.length,
                  })}
                </summary>
                <div style={{ maxHeight: 110, overflow: 'auto', marginTop: 4, display: 'grid', gap: 3 }}>
                  {preview.missing_in_source.map((m) => (
                    <div key={m.dialogue_id} className="muted">
                      <span className="mono">{m.external_id || `#${m.order_index}`}</span>:{' '}
                      {m.text.slice(0, 60)}
                      {m.has_takes ? t('modal.scriptImport.preview.hasTakesSuffix') : ''}
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>
        )}

      {/* Errors */}
      {preview.errors.length > 0 && (
        <div className="callout-danger" style={{ padding: 10, display: 'grid', gap: 4, fontSize: 12 }}>
          <strong>{t('modal.scriptImport.preview.errorsTitle')}</strong>
          {preview.errors.slice(0, 15).map((e, idx) => (
            <div key={idx}>• {e.message}</div>
          ))}
        </div>
      )}

      {/* Warnings */}
      {preview.warnings.length > 0 && (
        <div className="card-subtle" style={{ padding: 10, display: 'grid', gap: 4, fontSize: 12 }}>
          <strong>{t('modal.scriptImport.preview.warningsTitle')}</strong>
          {preview.warnings.slice(0, 15).map((w, idx) => (
            <div key={idx} className="muted">
              • {w.message}
            </div>
          ))}
        </div>
      )}

      {/* Filter & count bar for preview table */}
      <div className="row-wrap" style={{ gap: 6, alignItems: 'center' }}>
        {(
          [
            ['all', t('modal.scriptImport.preview.filterAll', { count: preview.preview_rows.length })],
            ['create', t('modal.scriptImport.preview.filterCreate', { count: preview.summary.create_count })],
            ['update', t('modal.scriptImport.preview.filterUpdate', { count: preview.summary.update_count })],
            ['skip', t('modal.scriptImport.preview.filterSkip', { count: preview.summary.skip_count })],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`small ${previewActionFilter === key ? 'primary' : ''}`}
            onClick={() => onChangePreviewActionFilter(key)}
          >
            {label}
          </button>
        ))}
        <input
          style={{ width: 200, marginLeft: 'auto' }}
          placeholder={t('modal.scriptImport.preview.searchPlaceholder')}
          value={previewSearch}
          onChange={(e) => onChangePreviewSearch(e.target.value)}
        />
        <span className="muted mono" style={{ fontSize: 11.5 }}>
          {t('modal.scriptImport.preview.shownCount', {
            shown: filteredPreviewRows.length,
            total: preview.total_preview_rows ?? preview.preview_rows.length,
          })}
          {preview.preview_truncated ? t('modal.scriptImport.preview.truncatedSuffix') : ''}
        </span>
      </div>

      {/* Transformed preview table */}
      <div style={{ maxHeight: 340, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: 64 }}>{t('modal.scriptImport.preview.colAction')}</th>
              <th style={{ width: 80 }}>{t('modal.scriptImport.preview.colId')}</th>
              <th style={{ width: 90 }}>{t('modal.scriptImport.preview.colCategory')}</th>
              <th>{t('modal.scriptImport.preview.colText')}</th>
              <th style={{ width: 220 }}>{t('modal.scriptImport.preview.colAssignments')}</th>
              <th style={{ width: 110 }}>{t('modal.scriptImport.preview.colKeptCols')}</th>
            </tr>
          </thead>
          <tbody>
            {filteredPreviewRows.map((r, idx) => (
              <tr key={idx}>
                <td>
                  <div style={{ display: 'grid', gap: 3 }}>
                    <span
                      className={`badge ${
                        r.action === 'create'
                          ? 'badge-ok'
                          : r.action === 'update'
                            ? 'badge-info'
                            : 'badge-muted'
                      }`}
                    >
                      {r.action === 'create'
                        ? t('modal.scriptImport.preview.badgeCreate')
                        : r.action === 'update'
                          ? t('modal.scriptImport.preview.badgeUpdate')
                          : t('modal.scriptImport.preview.badgeSkip')}
                    </span>
                    {r.diff_status && r.diff_status !== 'added' && (
                      <span
                        className={`badge ${
                          r.diff_status === 'text_changed' || r.diff_status === 'settings_changed'
                            ? 'badge-warn'
                            : r.diff_status === 'character_added'
                              ? 'badge-info'
                              : 'badge-muted'
                        }`}
                        style={{ fontSize: 10 }}
                      >
                        {r.diff_status === 'text_changed'
                          ? t('modal.scriptImport.preview.badgeDiffText')
                          : r.diff_status === 'settings_changed'
                            ? t('modal.scriptImport.preview.badgeDiffSettings')
                            : r.diff_status === 'character_added'
                              ? t('modal.scriptImport.preview.badgeDiffChar')
                              : r.diff_status === 'metadata_only'
                                ? t('modal.scriptImport.preview.badgeDiffMeta')
                                : t('modal.scriptImport.preview.badgeDiffUnchanged')}
                      </span>
                    )}
                    {r.source_mismatch && (
                      <span className="badge badge-danger" style={{ fontSize: 9.5 }}>
                        {t('modal.scriptImport.preview.badgeSourceMismatch')}
                      </span>
                    )}
                  </div>
                </td>
                <td className="mono">{r.external_id || t('modal.scriptImport.preview.autoId')}</td>
                <td className="muted">{r.category || '−'}</td>
                <td style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{r.text}</td>
                <td style={{ fontSize: 11.5 }}>
                  {r.assignments.length === 0 ? (
                    <span className="muted">{t('modal.scriptImport.preview.noAssignment')}</span>
                  ) : (
                    r.assignments.map((a, aIdx) => (
                      <div key={aIdx}>
                        <strong>{a.character_name}</strong>
                        {a.resolution === 'create_new' && (
                          <span className="badge badge-info" style={{ marginLeft: 4 }}>
                            {t('modal.scriptImport.preview.badgeCreate')}
                          </span>
                        )}
                        {a.caption && (
                          <span className="muted" style={{ marginLeft: 4 }}>
                            : {a.caption.slice(0, 26)}
                            {a.caption.length > 26 ? '…' : ''}
                          </span>
                        )}
                        {r.changed_characters?.some(
                          (cc) => cc.character_slug === a.character_slug,
                        ) && (
                          <span className="badge badge-warn" style={{ marginLeft: 4, fontSize: 9.5 }}>
                            {t('modal.scriptImport.preview.changedFields', {
                              fields:
                                r.changed_characters
                                  .find((cc) => cc.character_slug === a.character_slug)
                                  ?.changed_fields.join(',') ?? '',
                            })}
                          </span>
                        )}
                      </div>
                    ))
                  )}
                </td>
                <td className="muted" style={{ fontSize: 11 }}>
                  {r.extra_metadata_keys.length > 0
                    ? t('modal.scriptImport.preview.keptColsCount', {
                        count: r.extra_metadata_keys.length,
                      })
                    : '−'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="muted" style={{ fontSize: 11.5 }}>
        {t('modal.scriptImport.preview.noAutoGenNote')}
      </div>
    </div>
  );
}
