import type { DragEvent, RefObject } from 'react';
import {
  Download,
  FileSpreadsheet,
  FileText,
  RefreshCw,
  Settings,
  Upload,
} from 'lucide-react';
import { useI18n } from '../../../i18n';
import type {
  GoogleSheetsInspectResponse,
  GoogleSheetsStatus,
  ImportSourceRecord,
} from '../../../types/api';
import type { CsvEncoding, SourceTab } from './types';

interface ImportStepSourceProps {
  sourceTab: SourceTab;
  onChangeSourceTab: (tab: SourceTab) => void;
  csvFileInputRef: RefObject<HTMLInputElement | null>;
  csvFileName: string;
  csvEncoding: CsvEncoding;
  onChangeCsvEncoding: (enc: CsvEncoding) => void;
  csvDragOver: boolean;
  onSetCsvDragOver: (over: boolean) => void;
  onCsvDrop: (e: DragEvent<HTMLDivElement>) => void;
  tsvText: string;
  onChangeTsvText: (text: string) => void;
  sheetsStatus: GoogleSheetsStatus | null;
  sheetsUrl: string;
  onChangeSheetsUrl: (url: string) => void;
  sheetsInspect: GoogleSheetsInspectResponse | null;
  selectedSheetName: string;
  onChangeSelectedSheetName: (name: string) => void;
  cellRange: string;
  onChangeCellRange: (range: string) => void;
  inspectingSheet: boolean;
  fetchingSheet: boolean;
  sheetsHistory: ImportSourceRecord[];
  onInspectSheet: () => Promise<void>;
  onLoadFromHistory: (rec: ImportSourceRecord) => Promise<void>;
  onClose: () => void;
  onGoSettings?: () => void;
}

export function ImportStepSource({
  sourceTab,
  onChangeSourceTab,
  csvFileInputRef,
  csvFileName,
  csvEncoding,
  onChangeCsvEncoding,
  csvDragOver,
  onSetCsvDragOver,
  onCsvDrop,
  tsvText,
  onChangeTsvText,
  sheetsStatus,
  sheetsUrl,
  onChangeSheetsUrl,
  sheetsInspect,
  selectedSheetName,
  onChangeSelectedSheetName,
  cellRange,
  onChangeCellRange,
  inspectingSheet,
  fetchingSheet,
  sheetsHistory,
  onInspectSheet,
  onLoadFromHistory,
  onClose,
  onGoSettings,
}: ImportStepSourceProps) {
  const { t } = useI18n();
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="row" style={{ gap: 6 }}>
        <button
          type="button"
          className={`small ${sourceTab === 'csv' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('csv')}
        >
          <Upload size={12} /> {t('modal.scriptImport.source.tabCsv')}
        </button>
        <button
          type="button"
          className={`small ${sourceTab === 'tsv' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('tsv')}
        >
          <FileText size={12} /> {t('modal.scriptImport.source.tabTsv')}
        </button>
        <button
          type="button"
          className={`small ${sourceTab === 'google_sheets' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('google_sheets')}
        >
          <FileSpreadsheet size={12} /> {t('modal.scriptImport.source.tabSheets')}
        </button>
      </div>

      {sourceTab === 'csv' && (
        <div style={{ display: 'grid', gap: 12 }}>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              onSetCsvDragOver(true);
            }}
            onDragLeave={() => onSetCsvDragOver(false)}
            onDrop={onCsvDrop}
            onClick={() => csvFileInputRef.current?.click()}
            style={{
              border: `2px dashed ${csvDragOver ? 'var(--accent)' : 'var(--border)'}`,
              borderRadius: 8,
              padding: '28px 16px',
              textAlign: 'center',
              cursor: 'pointer',
              background: csvDragOver ? 'var(--inset)' : 'transparent',
            }}
          >
            <Upload size={22} style={{ marginBottom: 6, opacity: 0.8 }} />
            <div style={{ fontWeight: 600 }}>
              {csvFileName
                ? t('modal.scriptImport.source.selectedFile', { filename: csvFileName })
                : t('modal.scriptImport.source.dropzonePrompt')}
            </div>
            <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
              {t('modal.scriptImport.source.dropzoneHint')}
            </div>
          </div>

          <div className="row-wrap" style={{ gap: 12, alignItems: 'center' }}>
            <label className="row" style={{ gap: 6, fontSize: 12.5 }}>
              <span className="muted">{t('modal.scriptImport.source.encodingLabel')}</span>
              <select
                value={csvEncoding}
                onChange={(e) => onChangeCsvEncoding(e.target.value as CsvEncoding)}
              >
                <option value="auto">{t('modal.scriptImport.source.encodingAuto')}</option>
                <option value="utf-8-sig">{t('modal.scriptImport.source.encodingUtf8Sig')}</option>
                <option value="utf-8">UTF-8</option>
                <option value="cp932">Shift_JIS (CP932)</option>
              </select>
            </label>

            <div className="row" style={{ gap: 6, marginLeft: 'auto' }}>
              <a
                className="button small"
                href="/api/v1/import/csv-template?format=wide"
                download="irodori_script_template_wide.csv"
                style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 4 }}
              >
                <Download size={12} /> {t('modal.scriptImport.source.templateWide')}
              </a>
              <a
                className="button small"
                href="/api/v1/import/csv-template?format=long"
                download="irodori_script_template_long.csv"
                style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 4 }}
              >
                <Download size={12} /> {t('modal.scriptImport.source.templateLong')}
              </a>
            </div>
          </div>
        </div>
      )}

      {sourceTab === 'tsv' && (
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="muted" style={{ fontSize: 12 }}>
            {t('modal.scriptImport.source.tsvHint')}
          </div>
          <textarea
            rows={11}
            className="mono"
            style={{ width: '100%', fontSize: 12 }}
            placeholder={t('modal.scriptImport.source.tsvPlaceholder')}
            value={tsvText}
            onChange={(e) => onChangeTsvText(e.target.value)}
          />
        </div>
      )}

      {sourceTab === 'google_sheets' && (
        <div style={{ display: 'grid', gap: 12 }}>
          {sheetsStatus && !sheetsStatus.connected ? (
            <div className="card-subtle" style={{ padding: 14, display: 'grid', gap: 8 }}>
              <div className="row" style={{ gap: 8 }}>
                <span className="badge badge-warn">
                  {t('modal.scriptImport.source.sheetsDisconnectedBadge')}
                </span>
                <strong>{t('modal.scriptImport.source.sheetsDisconnectedTitle')}</strong>
              </div>
              <div className="muted" style={{ fontSize: 12 }}>
                {t('modal.scriptImport.source.sheetsDisconnectedDesc')}
              </div>
              {onGoSettings && (
                <div>
                  <button
                    type="button"
                    className="primary small"
                    onClick={() => {
                      onClose();
                      onGoSettings();
                    }}
                  >
                    <Settings size={12} /> {t('modal.scriptImport.source.goSettingsBtn')}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <>
              <div className="row" style={{ gap: 8 }}>
                <span className="badge badge-ok">
                  {t('modal.scriptImport.source.sheetsConnectedBadge')}
                </span>
                <span className="muted" style={{ fontSize: 11.5 }}>
                  {t('modal.scriptImport.source.sheetsReadonlyNote')}
                </span>
              </div>

              <div className="form-grid">
                <span className="form-label">{t('modal.scriptImport.source.sheetsUrlLabel')}</span>
                <div className="row" style={{ gap: 6 }}>
                  <input
                    style={{ flex: 1 }}
                    placeholder="https://docs.google.com/spreadsheets/d/.../edit#gid=0"
                    value={sheetsUrl}
                    onChange={(e) => onChangeSheetsUrl(e.target.value)}
                  />
                  <button
                    type="button"
                    className="small"
                    disabled={inspectingSheet || !sheetsUrl.trim()}
                    onClick={() => void onInspectSheet()}
                  >
                    <RefreshCw size={12} />{' '}
                    {inspectingSheet
                      ? t('modal.scriptImport.source.inspectingSheets')
                      : t('modal.scriptImport.source.inspectSheetsBtn')}
                  </button>
                </div>

                {sheetsInspect && (
                  <>
                    <span className="form-label">
                      {t('modal.scriptImport.source.spreadsheetNameLabel')}
                    </span>
                    <span style={{ fontWeight: 600 }}>{sheetsInspect.title}</span>

                    <span className="form-label">
                      {t('modal.scriptImport.source.sheetSelectLabel')}
                    </span>
                    <select
                      value={selectedSheetName}
                      onChange={(e) => onChangeSelectedSheetName(e.target.value)}
                    >
                      {sheetsInspect.sheets.map((s) => (
                        <option key={s.sheet_id} value={s.title}>
                          {t('modal.scriptImport.source.sheetOption', {
                            title: s.title,
                            gid: s.sheet_id,
                            rows: s.row_count,
                            cols: s.column_count,
                          })}
                        </option>
                      ))}
                    </select>
                  </>
                )}

                <span className="form-label">{t('modal.scriptImport.source.cellRangeLabel')}</span>
                <input
                  placeholder={t('modal.scriptImport.source.cellRangePlaceholder')}
                  value={cellRange}
                  onChange={(e) => onChangeCellRange(e.target.value)}
                />
              </div>

              {sheetsHistory.length > 0 && (
                <div style={{ display: 'grid', gap: 6 }}>
                  <div className="muted" style={{ fontSize: 12, fontWeight: 600 }}>
                    {t('modal.scriptImport.source.historyLabel')}
                  </div>
                  <div className="row-wrap" style={{ gap: 6 }}>
                    {sheetsHistory.map((h) => (
                      <button
                        key={h.id}
                        type="button"
                        className="small"
                        disabled={fetchingSheet}
                        onClick={() => void onLoadFromHistory(h)}
                      >
                        <FileSpreadsheet size={12} />{' '}
                        {String(h.metadata?.title || h.source_identifier.slice(0, 14))}
                        {h.sheet_name ? ` / ${h.sheet_name}` : ''}
                        {h.cell_range ? ` (${h.cell_range})` : ''}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
