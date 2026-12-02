import { AlertTriangle, Download, Save, Trash2, Upload } from 'lucide-react';
import { useI18n } from '../../../i18n';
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
  const { t, td } = useI18n();
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      {/* Top controls: format, header row, mapping presets */}
      <div className="card-subtle" style={{ padding: 10, display: 'grid', gap: 8 }}>
        <div className="row-wrap" style={{ gap: 10, alignItems: 'center' }}>
          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">{t('modal.scriptImport.mapping.formatLabel')}</span>
            <select
              value={formatType === 'long' ? 'long' : 'wide'}
              onChange={(e) => void onChangeFormat(e.target.value as 'wide' | 'long')}
            >
              <option value="wide">{t('modal.scriptImport.mapping.formatWide')}</option>
              <option value="long">{t('modal.scriptImport.mapping.formatLong')}</option>
            </select>
          </label>

          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">{t('modal.scriptImport.mapping.headerRowLabel')}</span>
            <select
              value={headerRowIndex === null ? 'none' : String(headerRowIndex)}
              onChange={(e) =>
                void onChangeHeaderRow(e.target.value === 'none' ? null : Number(e.target.value))
              }
            >
              <option value="0">{t('modal.scriptImport.mapping.headerRow1')}</option>
              <option value="1">{t('modal.scriptImport.mapping.headerRow2')}</option>
              <option value="2">{t('modal.scriptImport.mapping.headerRow3')}</option>
              <option value="none">{t('modal.scriptImport.mapping.headerRowNone')}</option>
            </select>
          </label>

          <label className="row" style={{ gap: 6, fontSize: 12 }}>
            <span className="muted">{t('modal.scriptImport.mapping.duplicatePolicyLabel')}</span>
            <select
              value={duplicatePolicy}
              onChange={(e) => void onChangeDuplicatePolicy(e.target.value as DuplicatePolicy)}
            >
              <option value="skip_existing">{t('modal.scriptImport.mapping.dupSkip')}</option>
              <option value="update_existing">{t('modal.scriptImport.mapping.dupUpdate')}</option>
              <option value="append_new">{t('modal.scriptImport.mapping.dupAppend')}</option>
            </select>
          </label>

          <label
            className="row"
            style={{ gap: 5, fontSize: 12, cursor: 'pointer' }}
            title={t('modal.scriptImport.mapping.zeroPadTitle')}
          >
            <input
              type="checkbox"
              checked={zeroPadNumericIds}
              onChange={(e) => onChangeZeroPadNumericIds(e.target.checked)}
            />
            <span>{t('modal.scriptImport.mapping.zeroPadLabel')}</span>
          </label>

          {importSources.length > 0 && (
            <>
              <label className="row" style={{ gap: 6, fontSize: 12 }}>
                <span className="muted">{t('modal.scriptImport.mapping.sourceMatchLabel')}</span>
                <select
                  value={sourceMatchMode}
                  onChange={(e) => onChangeSourceMatchMode(e.target.value as SourceMatchMode)}
                >
                  <option value="prefer_same_source">
                    {t('modal.scriptImport.mapping.sourceMatchPreferSame')}
                  </option>
                  <option value="strict_source">
                    {t('modal.scriptImport.mapping.sourceMatchStrict')}
                  </option>
                  <option value="any_in_project">
                    {t('modal.scriptImport.mapping.sourceMatchAny')}
                  </option>
                </select>
              </label>
              <label className="row" style={{ gap: 6, fontSize: 12 }}>
                <span className="muted">{t('modal.scriptImport.mapping.matchSourceLabel')}</span>
                <select
                  value={matchImportSourceId}
                  onChange={(e) => onChangeMatchImportSourceId(e.target.value)}
                >
                  <option value="">{t('modal.scriptImport.mapping.autoDetectOption')}</option>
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
            {t('modal.scriptImport.mapping.presetLabel')}
          </span>
          <select
            style={{ minWidth: 240 }}
            value={selectedPresetId}
            onChange={(e) => void onApplyPreset(e.target.value)}
          >
            <option value="">{t('modal.scriptImport.mapping.autoDetectOption')}</option>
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
              title={t('modal.scriptImport.mapping.deletePresetTitle')}
              onClick={() => void onDeletePreset(selectedPreset.id)}
            >
              <Trash2 size={12} />
            </button>
          )}

          <input
            style={{ width: 170 }}
            placeholder={t('modal.scriptImport.mapping.newPresetPlaceholder')}
            value={newPresetName}
            onChange={(e) => onChangeNewPresetName(e.target.value)}
          />
          <button
            type="button"
            className="small"
            disabled={savingPreset || !newPresetName.trim()}
            onClick={() => void onSavePreset()}
          >
            <Save size={12} /> {t('common.save')}
          </button>

          <div className="row" style={{ gap: 4, marginLeft: 'auto' }}>
            <button
              type="button"
              className="small"
              title={t('modal.scriptImport.mapping.exportJsonTitle')}
              onClick={() => void onExportMappingJson()}
            >
              <Download size={12} /> {t('modal.scriptImport.mapping.exportJsonBtn')}
            </button>
            <button
              type="button"
              className="small"
              title={t('modal.scriptImport.mapping.importJsonTitle')}
              onClick={() => void onImportMappingJson()}
            >
              <Upload size={12} /> {t('modal.scriptImport.mapping.importJsonBtn')}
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
            <AlertTriangle size={14} />{' '}
            {t('modal.scriptImport.mapping.unknownCharsTitle', {
              count: preview.unknown_characters.length,
            })}
          </div>
          {preview.unknown_characters.map((uc) => {
            const curAct = unknownCharActions[uc.ref] ?? {};
            const actType = String(curAct.action ?? '');
            return (
              <div key={uc.ref} className="row-wrap" style={{ gap: 8, fontSize: 12 }}>
                <span className="mono" style={{ minWidth: 110, fontWeight: 600 }}>
                  {uc.ref}
                </span>
                <span className="muted">
                  {t('modal.scriptImport.mapping.unknownCharRows', { count: uc.row_count })}
                </span>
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
                  <option value="">{t('modal.scriptImport.mapping.unknownCharSelect')}</option>
                  <option value="map_existing">
                    {t('modal.scriptImport.mapping.unknownCharMapExisting')}
                  </option>
                  <option value="create_new">
                    {t('modal.scriptImport.mapping.unknownCharCreateNew')}
                  </option>
                  <option value="ignore">{t('modal.scriptImport.mapping.unknownCharIgnore')}</option>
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
                    {t('modal.scriptImport.mapping.unknownCharNewSlug', {
                      slug: String(curAct.slug ?? uc.suggested_slug),
                    })}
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
            {t('modal.scriptImport.mapping.defaultCharTitle')}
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
              <th style={{ width: 44 }}>{t('modal.scriptImport.mapping.colNum')}</th>
              <th style={{ width: 220 }}>{t('modal.scriptImport.mapping.colHeader')}</th>
              <th>{t('modal.scriptImport.mapping.colSample')}</th>
              <th style={{ width: 280 }}>{t('modal.scriptImport.mapping.colTarget')}</th>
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
                    {col.header || (
                      <span className="muted">{t('modal.scriptImport.mapping.emptyHeader')}</span>
                    )}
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
                      <optgroup label={t('modal.scriptImport.mapping.groupDialogue')}>
                        {Object.entries(preview.available_targets.dialogue_fields).map(
                          ([key, label]) => (
                            <option key={key} value={key}>
                              {td(`importField.dialogue.${key}`, label)}
                            </option>
                          ),
                        )}
                      </optgroup>

                      {preview.format_type === 'long' && (
                        <optgroup label={t('modal.scriptImport.mapping.groupLong')}>
                          {Object.entries(preview.available_targets.long_fields).map(
                            ([key, label]) => (
                              <option key={key} value={key}>
                                {td(`importField.long.${key}`, label)}
                              </option>
                            ),
                          )}
                        </optgroup>
                      )}

                      {preview.format_type === 'wide' &&
                        availableCharacterSlugs.map(([slug, slugLabel]) => (
                          <optgroup
                            key={slug}
                            label={t('modal.scriptImport.mapping.groupChar', { label: slugLabel })}
                          >
                            {Object.entries(preview.available_targets.character_fields).map(
                              ([fkey, flabel]) => (
                                <option key={`${slug}:${fkey}`} value={`char:${slug}:${fkey}`}>
                                  {t('modal.scriptImport.mapping.charFieldOption', {
                                    slug,
                                    field: td(`importField.char.${fkey}`, flabel),
                                  })}
                                </option>
                              ),
                            )}
                          </optgroup>
                        ))}

                      <optgroup label={t('modal.scriptImport.mapping.groupOther')}>
                        <option value="extra_metadata">
                          {t('modal.scriptImport.mapping.extraMetadata')}
                        </option>
                        <option value="ignore">
                          {t('modal.scriptImport.mapping.ignoreColumn')}
                        </option>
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
