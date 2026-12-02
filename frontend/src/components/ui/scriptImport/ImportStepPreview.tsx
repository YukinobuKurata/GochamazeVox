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
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      {/* Summary Badges */}
      <div className="row-wrap" style={{ gap: 8 }}>
        <span className="badge badge-ok">新規セリフ: {preview.summary.create_count} 件</span>
        <span className="badge badge-info">既存更新: {preview.summary.update_count} 件</span>
        <span className="badge badge-muted">スキップ: {preview.summary.skip_count} 件</span>
        <span className="badge badge-muted">
          キャラ割当: {preview.summary.assignment_count} 件
        </span>
        {preview.summary.error_count > 0 && (
          <span className="badge badge-danger">エラー: {preview.summary.error_count} 件</span>
        )}
        {preview.summary.warning_count > 0 && (
          <span className="badge badge-warn">警告・通知: {preview.summary.warning_count} 件</span>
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
              <strong>再インポート差分内訳:</strong>
              <span className="badge badge-ok">新規 {preview.summary.diff_counts.added}</span>
              {preview.summary.diff_counts.text_changed > 0 && (
                <span className="badge badge-warn">
                  本文変更 {preview.summary.diff_counts.text_changed}
                </span>
              )}
              {preview.summary.diff_counts.settings_changed > 0 && (
                <span className="badge badge-warn">
                  設定/Caption変更 {preview.summary.diff_counts.settings_changed}
                </span>
              )}
              {preview.summary.diff_counts.character_added > 0 && (
                <span className="badge badge-info">
                  キャラ追加 {preview.summary.diff_counts.character_added}
                </span>
              )}
              {preview.summary.diff_counts.metadata_only > 0 && (
                <span className="badge badge-muted">
                  メタデータのみ {preview.summary.diff_counts.metadata_only}
                </span>
              )}
              {preview.summary.diff_counts.unchanged > 0 && (
                <span className="badge badge-muted">
                  変更なし {preview.summary.diff_counts.unchanged}
                </span>
              )}
              {preview.summary.diff_counts.missing_in_source > 0 && (
                <span className="badge badge-danger">
                  元データから削除 {preview.summary.diff_counts.missing_in_source}（自動削除せず保持）
                </span>
              )}
            </div>
            {preview.missing_in_source && preview.missing_in_source.length > 0 && (
              <details>
                <summary style={{ cursor: 'pointer', color: 'var(--warn)' }}>
                  元データに含まれない既存セリフ（{preview.missing_in_source.length}件・保持されます）を確認
                </summary>
                <div style={{ maxHeight: 110, overflow: 'auto', marginTop: 4, display: 'grid', gap: 3 }}>
                  {preview.missing_in_source.map((m) => (
                    <div key={m.dialogue_id} className="muted">
                      <span className="mono">{m.external_id || `#${m.order_index}`}</span>:{' '}
                      {m.text.slice(0, 60)}
                      {m.has_takes ? '（生成済みTakeあり）' : ''}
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
          <strong>修正が必要なエラーがあります（エラーを解消するまで実行できません）</strong>
          {preview.errors.slice(0, 15).map((e, idx) => (
            <div key={idx}>• {e.message}</div>
          ))}
        </div>
      )}

      {/* Warnings */}
      {preview.warnings.length > 0 && (
        <div className="card-subtle" style={{ padding: 10, display: 'grid', gap: 4, fontSize: 12 }}>
          <strong>警告・確認事項</strong>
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
            ['all', `すべて (${preview.preview_rows.length})`],
            ['create', `新規 (${preview.summary.create_count})`],
            ['update', `更新 (${preview.summary.update_count})`],
            ['skip', `スキップ (${preview.summary.skip_count})`],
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
          placeholder="ID・本文・キャラで絞り込み..."
          value={previewSearch}
          onChange={(e) => onChangePreviewSearch(e.target.value)}
        />
        <span className="muted mono" style={{ fontSize: 11.5 }}>
          {filteredPreviewRows.length} / {preview.total_preview_rows ?? preview.preview_rows.length} 件表示
          {preview.preview_truncated ? '（上限超過分省略）' : ''}
        </span>
      </div>

      {/* Transformed preview table */}
      <div style={{ maxHeight: 340, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: 64 }}>処理</th>
              <th style={{ width: 80 }}>ID</th>
              <th style={{ width: 90 }}>カテゴリ</th>
              <th>セリフ本文</th>
              <th style={{ width: 220 }}>割当キャラ / Caption</th>
              <th style={{ width: 110 }}>保持列</th>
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
                        ? '新規'
                        : r.action === 'update'
                          ? '更新'
                          : 'Skip'}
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
                          ? '本文変更'
                          : r.diff_status === 'settings_changed'
                            ? '設定変更'
                            : r.diff_status === 'character_added'
                              ? 'キャラ追加'
                              : r.diff_status === 'metadata_only'
                                ? 'メタのみ'
                                : '変更なし'}
                      </span>
                    )}
                    {r.source_mismatch && (
                      <span className="badge badge-danger" style={{ fontSize: 9.5 }}>
                        別ソースID
                      </span>
                    )}
                  </div>
                </td>
                <td className="mono">{r.external_id || '（自動）'}</td>
                <td className="muted">{r.category || '−'}</td>
                <td style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{r.text}</td>
                <td style={{ fontSize: 11.5 }}>
                  {r.assignments.length === 0 ? (
                    <span className="muted">（割当なし）</span>
                  ) : (
                    r.assignments.map((a, aIdx) => (
                      <div key={aIdx}>
                        <strong>{a.character_name}</strong>
                        {a.resolution === 'create_new' && (
                          <span className="badge badge-info" style={{ marginLeft: 4 }}>
                            新規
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
                            変更:{' '}
                            {r.changed_characters
                              .find((cc) => cc.character_slug === a.character_slug)
                              ?.changed_fields.join(',')}
                          </span>
                        )}
                      </div>
                    ))
                  )}
                </td>
                <td className="muted" style={{ fontSize: 11 }}>
                  {r.extra_metadata_keys.length > 0
                    ? `${r.extra_metadata_keys.length}列保持`
                    : '−'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="muted" style={{ fontSize: 11.5 }}>
        ※ インポートを実行しても音声生成は自動開始されません。取り込み後に一覧を確認してから生成を実行できます。
      </div>
    </div>
  );
}
