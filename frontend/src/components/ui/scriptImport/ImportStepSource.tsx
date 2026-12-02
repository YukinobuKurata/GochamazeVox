import type { DragEvent, RefObject } from 'react';
import {
  Download,
  FileSpreadsheet,
  FileText,
  RefreshCw,
  Settings,
  Upload,
} from 'lucide-react';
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
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="row" style={{ gap: 6 }}>
        <button
          type="button"
          className={`small ${sourceTab === 'csv' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('csv')}
        >
          <Upload size={12} /> CSV ファイル
        </button>
        <button
          type="button"
          className={`small ${sourceTab === 'tsv' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('tsv')}
        >
          <FileText size={12} /> TSV コピペ
        </button>
        <button
          type="button"
          className={`small ${sourceTab === 'google_sheets' ? 'primary' : ''}`}
          onClick={() => onChangeSourceTab('google_sheets')}
        >
          <FileSpreadsheet size={12} /> Google スプレッドシート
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
                ? `選択中: ${csvFileName}`
                : 'CSV / TSV ファイルをドラッグ＆ドロップ、またはクリックして選択'}
            </div>
            <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
              UTF-8（BOMあり／なし）・Shift_JIS (CP932) 自動判定・セル内改行や先頭ゼロID（0001等）もそのまま保持します
            </div>
          </div>

          <div className="row-wrap" style={{ gap: 12, alignItems: 'center' }}>
            <label className="row" style={{ gap: 6, fontSize: 12.5 }}>
              <span className="muted">文字コード:</span>
              <select
                value={csvEncoding}
                onChange={(e) => onChangeCsvEncoding(e.target.value as CsvEncoding)}
              >
                <option value="auto">自動判定（UTF-8 / CP932）</option>
                <option value="utf-8-sig">UTF-8 (BOM付き)</option>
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
                <Download size={12} /> 横持ちテンプレート (A〜P)
              </a>
              <a
                className="button small"
                href="/api/v1/import/csv-template?format=long"
                download="irodori_script_template_long.csv"
                style={{ textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 4 }}
              >
                <Download size={12} /> 縦持ちテンプレート (Long)
              </a>
            </div>
          </div>
        </div>
      )}

      {sourceTab === 'tsv' && (
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="muted" style={{ fontSize: 12 }}>
            Excel や Google スプレッドシートのセル範囲をコピー（Ctrl+C）して、そのまま貼り付けてください（タブ区切り・ヘッダー付き推奨）。
          </div>
          <textarea
            rows={11}
            className="mono"
            style={{ width: '100%', fontSize: 12 }}
            placeholder={
              'id\tcategory\ttext\tspeaker_a_caption（声の生成用のプロンプト）\n0001\t導入\tこんにちは！今日は良い天気だね。\t明るく元気な声で'
            }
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
                <span className="badge badge-warn">未連携</span>
                <strong>Google スプレッドシートとの読み取り専用 OAuth2 連携が必要です</strong>
              </div>
              <div className="muted" style={{ fontSize: 12 }}>
                設定画面から Google Cloud のデスクトップ OAuth クライアント JSON を登録し、読み取り専用（spreadsheets.readonly）でログインすると、URL から直接シートを取り込めます。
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
                    <Settings size={12} /> 設定画面で Google 連携を設定する
                  </button>
                </div>
              )}
            </div>
          ) : (
            <>
              <div className="row" style={{ gap: 8 }}>
                <span className="badge badge-ok">✓ Google 連携済（読み取り専用）</span>
                <span className="muted" style={{ fontSize: 11.5 }}>
                  スプレッドシートへ書き込む操作は一切行いません。
                </span>
              </div>

              <div className="form-grid">
                <span className="form-label">スプレッドシート URL / ID</span>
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
                    <RefreshCw size={12} /> {inspectingSheet ? '取得中...' : 'シート一覧を取得'}
                  </button>
                </div>

                {sheetsInspect && (
                  <>
                    <span className="form-label">スプレッドシート名</span>
                    <span style={{ fontWeight: 600 }}>{sheetsInspect.title}</span>

                    <span className="form-label">シート選択</span>
                    <select
                      value={selectedSheetName}
                      onChange={(e) => onChangeSelectedSheetName(e.target.value)}
                    >
                      {sheetsInspect.sheets.map((s) => (
                        <option key={s.sheet_id} value={s.title}>
                          {s.title}（gid={s.sheet_id} / {s.row_count}行×{s.column_count}列）
                        </option>
                      ))}
                    </select>
                  </>
                )}

                <span className="form-label">セル範囲（任意）</span>
                <input
                  placeholder="空欄でシート全体（例: A1:P200）"
                  value={cellRange}
                  onChange={(e) => onChangeCellRange(e.target.value)}
                />
              </div>

              {sheetsHistory.length > 0 && (
                <div style={{ display: 'grid', gap: 6 }}>
                  <div className="muted" style={{ fontSize: 12, fontWeight: 600 }}>
                    過去のインポート元（1クリックで再読込）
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
