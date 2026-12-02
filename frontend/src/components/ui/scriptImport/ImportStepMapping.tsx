import { AlertTriangle, Download, Save, Trash2, Upload } from 'lucide-react';
import type {
  Character,
  ColumnMappingRule,
  ImportMappingPreset,
  ImportSourceRecord,
  TabularImportPreviewResponse,
} from '../../../types/api';
import {
  encodeMappingValue,
  type DuplicatePolicy,
  type FormatType,
  type SourceMatchMode,
} from './types';

interface ImportStepMappingProps {
  preview: TabularImportPreviewResponse;
  columnMappings: ColumnMappingRule[];
  characters: Character[];
  importSources: ImportSourceRecord[];
  presets: ImportMappingPreset[];
  selectedPresetId: string;
  selectedPreset: ImportMappingPreset | null;
  formatType: FormatType;
  headerRowIndex: number | null;
  duplicatePolicy: DuplicatePolicy;
  zeroPadNumericIds: boolean;
  sourceMatchMode: SourceMatchMode;
  matchImportSourceId: string;
  newPresetName: string;
  savingPreset: boolean;
  previewError: string | null;
  unknownCharActions: Record<string, Record<string, unknown>>;
  defaultCharIds: string[];
  hasWideCharColumns: boolean;
  availableCharacterSlugs: [string, string][];
  onChangeFormat: (fmt: 'wide' | 'long') => Promise<void>;
  onChangeHeaderRow: (hdr: number | null) => Promise<void>;
  onChangeDuplicatePolicy: (policy: DuplicatePolicy) => Promise<void>;
  onChangeZeroPadNumericIds: (next: boolean) => void;
  onChangeSourceMatchMode: (mode: SourceMatchMode) => void;
  onChangeMatchImportSourceId: (id: string) => void;
  onApplyPreset: (pid: string) => Promise<void>;
  onDeletePreset: (pid: string) => Promise<void>;
  onChangeNewPresetName: (name: string) => void;
  onSavePreset: () => Promise<void>;
  onExportMappingJson: () => Promise<void>;
  onImportMappingJson: () => Promise<void>;
  onChangeUnknownCharAction: (ref: string, payload: Record<string, unknown>) => Promise<void>;
  onToggleDefaultChar: (cid: string) => Promise<void>;
  onUpdateColumnMapping: (colIndex: number, encodedVal: string) => Promise<void>;
}

export function ImportStepMapping({
  preview,
  columnMappings,
  characters,
  importSources,
  presets,
  selectedPresetId,
  selectedPreset,
  formatType,
  headerRowIndex,
  duplicatePolicy,
  zeroPadNumericIds,
  sourceMatchMode,
  matchImportSourceId,
  newPresetName,
  savingPreset,
  previewError,
  unknownCharActions,
  defaultCharIds,
  hasWideCharColumns,
  availableCharacterSlugs,
  onChangeFormat,
  onChangeHeaderRow,
  onChangeDuplicatePolicy,
  onChangeZeroPadNumericIds,
  onChangeSourceMatchMode,
  onChangeMatchImportSourceId,
  onApplyPreset,
  onDeletePreset,
  onChangeNewPresetName,
  onSavePreset,
  onExportMappingJson,
  onImportMappingJson,
  onChangeUnknownCharAction,
  onToggleDefaultChar,
  onUpdateColumnMapping,
}: ImportStepMappingProps) {
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      {/* Top controls: format, header row, mapping presets */}
      <div className="card-subtle" style={{ padding: 10, display: 'grid', gap: 8 }}>
        <div className="row-wrap" style={{ gap: 10, alignItems: 'center' }}>
          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">表形式:</span>
            <select
              value={formatType === 'long' ? 'long' : 'wide'}
              onChange={(e) => void onChangeFormat(e.target.value as 'wide' | 'long')}
            >
              <option value="wide">横持ち（Wide：1行1セリフ＋キャラ別列）</option>
              <option value="long">縦持ち（Long：1行1セリフ×1キャラ）</option>
            </select>
          </label>

          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">ヘッダー行:</span>
            <select
              value={headerRowIndex === null ? 'none' : String(headerRowIndex)}
              onChange={(e) =>
                void onChangeHeaderRow(e.target.value === 'none' ? null : Number(e.target.value))
              }
            >
              <option value="0">1行目（既定）</option>
              <option value="1">2行目</option>
              <option value="2">3行目</option>
              <option value="none">ヘッダーなし</option>
            </select>
          </label>

          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">重複IDの扱い:</span>
            <select
              value={duplicatePolicy}
              onChange={(e) => void onChangeDuplicatePolicy(e.target.value as DuplicatePolicy)}
            >
              <option value="skip_existing">既存をスキップ（安全・既定）</option>
              <option value="update_existing">既存を更新（既存Takeは保持）</option>
              <option value="append_new">新規セリフとして追加</option>
            </select>
          </label>

          <label
            className="row"
            style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}
            title="半角数字のみのIDを「セリフ追加」と同じ4桁ゼロ埋め形式（例: 5 → 0005）に揃えます。5桁以上や英字混じりIDはそのまま保持します。"
          >
            <input
              type="checkbox"
              checked={zeroPadNumericIds}
              onChange={(e) => onChangeZeroPadNumericIds(e.target.checked)}
            />
            <span>数値IDを4桁ゼロ埋めに統一（5 → 0005）</span>
          </label>

          {importSources.length > 0 && (
            <>
              <label className="row" style={{ gap: 6, fontSize: 12 }}>
                <span className="muted">再インポート照合:</span>
                <select
                  value={sourceMatchMode}
                  onChange={(e) => onChangeSourceMatchMode(e.target.value as SourceMatchMode)}
                >
                  <option value="prefer_same_source">同一ソース優先（別ソース一致時は警告）</option>
                  <option value="strict_source">厳格ソース分離（別ソース同IDは新規扱い）</option>
                  <option value="any_in_project">プロジェクト内IDで照合</option>
                </select>
              </label>
              <label className="row" style={{ gap: 6, fontSize: 12 }}>
                <span className="muted">改訂元ソース対応付:</span>
                <select
                  value={matchImportSourceId}
                  onChange={(e) => onChangeMatchImportSourceId(e.target.value)}
                >
                  <option value="">（自動判定）</option>
                  {importSources.map((s) => (
                    <option key={s.id} value={s.id}>
                      [{s.source_type}] {s.sheet_name || s.source_identifier}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
        </div>

        <div className="row-wrap" style={{ gap: 8, alignItems: 'center' }}>
          <span className="muted" style={{ fontSize: 12 }}>
            マッピングプリセット:
          </span>
          <select
            style={{ minWidth: 240 }}
            value={selectedPresetId}
            onChange={(e) => void onApplyPreset(e.target.value)}
          >
            <option value="">（自動判定）</option>
            {presets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.is_builtin ? '★ ' : ''}
                {p.name}
              </option>
            ))}
          </select>
          {selectedPreset && !selectedPreset.is_builtin && (
            <button
              type="button"
              className="small"
              title="選択中のカスタムプリセットを削除"
              onClick={() => void onDeletePreset(selectedPreset.id)}
            >
              <Trash2 size={12} />
            </button>
          )}

          <input
            style={{ width: 170 }}
            placeholder="現在の設定をプリセット保存..."
            value={newPresetName}
            onChange={(e) => onChangeNewPresetName(e.target.value)}
          />
          <button
            type="button"
            className="small"
            disabled={savingPreset || !newPresetName.trim()}
            onClick={() => void onSavePreset()}
          >
            <Save size={12} /> 保存
          </button>

          <div className="row" style={{ gap: 4, marginLeft: 'auto' }}>
            <button
              type="button"
              className="small"
              title="現在の列マッピングを JSON で保存（既定先: user-data/exports/mappings）"
              onClick={() => void onExportMappingJson()}
            >
              <Download size={12} /> JSON出力
            </button>
            <button
              type="button"
              className="small"
              title="列マッピング JSON を読み込み"
              onClick={() => void onImportMappingJson()}
            >
              <Upload size={12} /> JSON読込
            </button>
          </div>
        </div>
      </div>

      {previewError && (
        <div className="callout-danger" style={{ padding: 8, fontSize: 12 }}>
          {previewError}
        </div>
      )}

      {/* Unknown characters resolver */}
      {preview.unknown_characters.length > 0 && (
        <div
          className="card-subtle"
          style={{ padding: 10, borderColor: 'var(--warn)', display: 'grid', gap: 6 }}
        >
          <div className="row" style={{ gap: 6, fontWeight: 600, fontSize: 12.5 }}>
            <AlertTriangle size={14} /> 未登録キャラクターが {preview.unknown_characters.length} 件検出されました
          </div>
          {preview.unknown_characters.map((uc) => {
            const curAct = unknownCharActions[uc.ref] ?? {};
            const actType = String(curAct.action ?? '');
            return (
              <div key={uc.ref} className="row-wrap" style={{ gap: 8, fontSize: 12 }}>
                <span className="mono" style={{ minWidth: 110, fontWeight: 600 }}>
                  {uc.ref}
                </span>
                <span className="muted">({uc.row_count}行)</span>
                <select
                  value={actType}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (v === 'map_existing') {
                      void onChangeUnknownCharAction(uc.ref, {
                        action: 'map_existing',
                        character_id: characters[0]?.id ?? '',
                      });
                    } else if (v === 'create_new') {
                      void onChangeUnknownCharAction(uc.ref, {
                        action: 'create_new',
                        slug: uc.suggested_slug,
                        name: uc.ref,
                      });
                    } else if (v === 'ignore') {
                      void onChangeUnknownCharAction(uc.ref, { action: 'ignore' });
                    }
                  }}
                >
                  <option value="">-- 対応を選択 --</option>
                  <option value="map_existing">既存キャラへ割当</option>
                  <option value="create_new">新規キャラとして作成</option>
                  <option value="ignore">対象外（無視）</option>
                </select>
                {actType === 'map_existing' && (
                  <select
                    value={String(curAct.character_id ?? '')}
                    onChange={(e) =>
                      void onChangeUnknownCharAction(uc.ref, {
                        action: 'map_existing',
                        character_id: e.target.value,
                      })
                    }
                  >
                    {characters.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.slug})
                      </option>
                    ))}
                  </select>
                )}
                {actType === 'create_new' && (
                  <span className="muted mono">
                    新規 slug: {String(curAct.slug ?? uc.suggested_slug)}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Optional default character picker when Wide CSV has no per-character columns */}
      {preview.format_type === 'wide' && !hasWideCharColumns && characters.length > 0 && (
        <div className="card-subtle" style={{ padding: 10, display: 'grid', gap: 6 }}>
          <div style={{ fontSize: 12, fontWeight: 600 }}>
            キャラ別列が見つかりません — 取り込むセリフへ既定で割り当てるキャラクター（任意）
          </div>
          <div className="row-wrap" style={{ gap: 8 }}>
            {characters.map((c) => (
              <label key={c.id} className="row" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={defaultCharIds.includes(c.id)}
                  onChange={() => void onToggleDefaultChar(c.id)}
                />
                {c.name} ({c.slug})
              </label>
            ))}
          </div>
        </div>
      )}

      {/* Column Mapping Table */}
      <div style={{ maxHeight: 330, overflow: 'auto', border: '1px solid var(--border)', borderRadius: 6 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: 44 }}>列</th>
              <th style={{ width: 220 }}>元の列名</th>
              <th>サンプル値（先頭2行）</th>
              <th style={{ width: 280 }}>取り込み先項目</th>
            </tr>
          </thead>
          <tbody>
            {columnMappings.map((col) => {
              const s0 = preview.sample_raw_rows[0]?.[col.column_index] ?? '';
              const s1 = preview.sample_raw_rows[1]?.[col.column_index] ?? '';
              const sampleText = [s0, s1].filter((v) => v.trim() !== '').join(' / ');
              return (
                <tr key={col.column_index}>
                  <td className="mono muted">{col.column_index + 1}</td>
                  <td style={{ fontWeight: 500, wordBreak: 'break-word' }}>
                    {col.header || <span className="muted">（空）</span>}
                  </td>
                  <td
                    className="muted"
                    style={{
                      fontSize: 11.5,
                      maxWidth: 260,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                    title={sampleText}
                  >
                    {sampleText || '−'}
                  </td>
                  <td>
                    <select
                      style={{ width: '100%' }}
                      value={encodeMappingValue(col)}
                      onChange={(e) =>
                        void onUpdateColumnMapping(col.column_index, e.target.value)
                      }
                    >
                      <optgroup label="標準項目（セリフ共通）">
                        {Object.entries(preview.available_targets.dialogue_fields).map(
                          ([key, label]) => (
                            <option key={key} value={key}>
                              {label}
                            </option>
                          ),
                        )}
                      </optgroup>

                      {preview.format_type === 'long' && (
                        <optgroup label="縦持ち専用項目（キャラ割当）">
                          {Object.entries(preview.available_targets.long_fields).map(
                            ([key, label]) => (
                              <option key={key} value={key}>
                                {label}
                              </option>
                            ),
                          )}
                        </optgroup>
                      )}

                      {preview.format_type === 'wide' &&
                        availableCharacterSlugs.map(([slug, slugLabel]) => (
                          <optgroup key={slug} label={`キャラ別（${slugLabel}）`}>
                            {Object.entries(preview.available_targets.character_fields).map(
                              ([fkey, flabel]) => (
                                <option key={`${slug}:${fkey}`} value={`char:${slug}:${fkey}`}>
                                  {slug}：{flabel}
                                </option>
                              ),
                            )}
                          </optgroup>
                        ))}

                      <optgroup label="その他">
                        <option value="extra_metadata">
                          追加メタデータとして保持（CSV再出力可）
                        </option>
                        <option value="ignore">無視（取り込まない）</option>
                      </optgroup>
                    </select>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
