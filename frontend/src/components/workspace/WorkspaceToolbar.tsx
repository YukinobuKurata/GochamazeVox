import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  Columns,
  Download,
  FileSpreadsheet,
  FileText,
  Filter,
  Gauge,
  HelpCircle,
  LayoutGrid,
  List,
  Mic,
  Pencil,
  Plus,
  Upload,
} from 'lucide-react';
import type { Character, OrderStrategy } from '../../types/api';
import { AdvancedFiltersBar, SelectionMenuDropdown } from './WorkspaceToolbarMenus';
import type { FlatRow, VisibleCols, WorkspaceSortBy } from './types';

interface WorkspaceToolbarProps {
  selectedProjectId: string | null;
  characters: Character[];
  viewMode: 'list' | 'matrix';
  onSetViewMode: (mode: 'list' | 'matrix') => void;
  search: string;
  onSearchChange: (val: string) => void;
  charFilter: string;
  onCharFilterChange: (val: string) => void;
  availableCategories: string[];
  categoryFilter: string;
  onCategoryFilterChange: (val: string) => void;
  onOpenCategoryRename: () => void;
  statusFilter: string;
  onStatusFilterChange: (val: string) => void;
  showAdvancedFilters: boolean;
  onToggleAdvancedFilters: () => void;
  sceneFilter: string;
  onSceneFilterChange: (val: string) => void;
  tagFilter: string;
  onTagFilterChange: (val: string) => void;
  reviewFilter: string;
  onReviewFilterChange: (val: string) => void;
  dictEnabledFilter: 'all' | 'on' | 'off';
  onDictEnabledFilterChange: (val: 'all' | 'on' | 'off') => void;
  stalenessFlagFilter: string;
  onStalenessFlagFilterChange: (val: string) => void;
  onResetAdvancedFilters: () => void;
  sortBy: WorkspaceSortBy;
  onSortByChange: (val: WorkspaceSortBy) => void;
  colMenuOpen: boolean;
  onToggleColMenu: () => void;
  visibleCols: VisibleCols;
  onToggleVisibleCol: (key: keyof VisibleCols) => void;
  onOpenShortcutHelp: () => void;
  checkedCount: number;
  filteredRowsCount: number;
  flatRowsCount: number;
  ungeneratedCount: number;
  staleCount: number;
  onSelectByPredicate: (pred: (r: FlatRow) => boolean, scope?: 'filtered' | 'all') => void;
  onClearChecked: () => void;
  onOpenAddModal: () => void;
  onOpenBulkModal: () => void;
  onOpenImportModal: () => void;
  onExportCsv: (formatType: 'wide' | 'long') => void;
  onOpenAudioExportModal: () => void;
  onOpenStalenessModal: () => void;
  skipLoraOnce: boolean;
  onSkipLoraOnceChange: (val: boolean) => void;
  orderStrategy: OrderStrategy;
  onOrderStrategyChange: (val: OrderStrategy) => void;
  batchCandidates: number;
  onBatchCandidatesChange: (val: number) => void;
  onOpenBulkEditModal: () => void;
  onOpenBatchPostSpeedModal: () => void;
  onEnqueueSelected: () => void;
  onEnqueueUngenerated: () => void;
}

export function WorkspaceToolbar({
  selectedProjectId,
  characters,
  viewMode,
  onSetViewMode,
  search,
  onSearchChange,
  charFilter,
  onCharFilterChange,
  availableCategories,
  categoryFilter,
  onCategoryFilterChange,
  onOpenCategoryRename,
  statusFilter,
  onStatusFilterChange,
  showAdvancedFilters,
  onToggleAdvancedFilters,
  sceneFilter,
  onSceneFilterChange,
  tagFilter,
  onTagFilterChange,
  reviewFilter,
  onReviewFilterChange,
  dictEnabledFilter,
  onDictEnabledFilterChange,
  stalenessFlagFilter,
  onStalenessFlagFilterChange,
  onResetAdvancedFilters,
  sortBy,
  onSortByChange,
  colMenuOpen,
  onToggleColMenu,
  visibleCols,
  onToggleVisibleCol,
  onOpenShortcutHelp,
  checkedCount,
  filteredRowsCount,
  flatRowsCount,
  ungeneratedCount,
  staleCount,
  onSelectByPredicate,
  onClearChecked,
  onOpenAddModal,
  onOpenBulkModal,
  onOpenImportModal,
  onExportCsv,
  onOpenAudioExportModal,
  onOpenStalenessModal,
  skipLoraOnce,
  onSkipLoraOnceChange,
  orderStrategy,
  onOrderStrategyChange,
  batchCandidates,
  onBatchCandidatesChange,
  onOpenBulkEditModal,
  onOpenBatchPostSpeedModal,
  onEnqueueSelected,
  onEnqueueUngenerated,
}: WorkspaceToolbarProps) {
  const [csvExportMenuOpen, setCsvExportMenuOpen] = useState(false);
  const csvExportMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!csvExportMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (csvExportMenuRef.current && !csvExportMenuRef.current.contains(e.target as Node)) {
        setCsvExportMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setCsvExportMenuOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [csvExportMenuOpen]);

  const hasAdvancedFilterActive = Boolean(
    showAdvancedFilters ||
      sceneFilter ||
      tagFilter ||
      reviewFilter !== 'all' ||
      dictEnabledFilter !== 'all' ||
      stalenessFlagFilter !== 'all',
  );

  return (
    <>
      <div className="toolbar">
        {/* View Switch: List / Matrix */}
        <div className="segmented-toggle" role="group" aria-label="表示形式切替">
          <button
            type="button"
            className={viewMode === 'list' ? 'active' : ''}
            title="一覧形式（1行＝1セリフ×1キャラ）"
            onClick={() => onSetViewMode('list')}
          >
            <List size={12} /> 一覧
          </button>
          <button
            type="button"
            className={viewMode === 'matrix' ? 'active' : ''}
            title="マトリックス形式（行＝セリフ、列＝キャラクター）"
            onClick={() => onSetViewMode('matrix')}
          >
            <LayoutGrid size={12} /> マトリックス
          </button>
        </div>

        <input
          type="search"
          aria-label="セリフ検索"
          placeholder="セリフ・ID・Caption検索..."
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          style={{ width: 170 }}
        />
        <select
          aria-label="キャラクター絞り込み"
          value={charFilter}
          onChange={(e) => onCharFilterChange(e.target.value)}
        >
          <option value="all">全キャラ</option>
          {characters.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.slug})
            </option>
          ))}
        </select>
        {availableCategories.length > 0 && (
          <div className="row" style={{ gap: 2 }}>
            <select
              aria-label="カテゴリー絞り込み"
              value={categoryFilter}
              onChange={(e) => onCategoryFilterChange(e.target.value)}
            >
              <option value="all">全カテゴリ</option>
              {availableCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="icon-only small"
              title="カテゴリー名を一括変更"
              aria-label="カテゴリー名を一括変更"
              onClick={onOpenCategoryRename}
            >
              <Pencil size={12} />
            </button>
          </div>
        )}
        <select
          aria-label="状態絞り込み"
          value={statusFilter}
          onChange={(e) => onStatusFilterChange(e.target.value)}
        >
          <option value="all">全状態</option>
          <option value="not_generated">未生成</option>
          <option value="generated">生成済み</option>
          <option value="failed">生成失敗</option>
          <option value="needs_retake">要リテイク</option>
          <option value="stale">再生成推奨</option>
          <option value="adopted">採用済み</option>
        </select>

        <button
          type="button"
          className={`small ${hasAdvancedFilterActive ? 'primary' : ''}`}
          title="詳細絞り込み（シーンID・タグ・評価・辞書適用・不整合種別）"
          onClick={onToggleAdvancedFilters}
        >
          <Filter size={12} /> 詳細絞込
        </button>

        {viewMode === 'list' && (
          <>
            <select
              aria-label="並び替え"
              title="一覧表示の並び替え（台本順自体は変更しません）"
              value={sortBy}
              onChange={(e) => onSortByChange(e.target.value as WorkspaceSortBy)}
            >
              <option value="order">並び順: 台本順</option>
              <option value="external_id">並び順: ID昇順</option>
              <option value="character">並び順: キャラ順</option>
              <option value="status">並び順: 状態順</option>
              <option value="duration_desc">並び順: 音声長(長→短)</option>
              <option value="duration_asc">並び順: 音声長(短→長)</option>
            </select>
            <div className="popover-anchor">
              <button
                type="button"
                className="small icon-btn"
                title="一覧テーブルの列表示設定"
                aria-label="列表示設定"
                onClick={onToggleColMenu}
              >
                <Columns size={12} />
              </button>
              {colMenuOpen && (
                <div className="studio-menu-dropdown" style={{ minWidth: 170, padding: 8 }}>
                  <div className="studio-menu-section">表示列</div>
                  {(
                    [
                      ['captionSpeed', 'Caption / 話速'],
                      ['status', '状態 / 確認'],
                      ['takeCount', 'Take数'],
                      ['duration', '音声長'],
                    ] as const
                  ).map(([key, label]) => (
                    <label
                      key={key}
                      className="row"
                      style={{ gap: 6, fontSize: 12, padding: '3px 4px', cursor: 'pointer' }}
                    >
                      <input
                        type="checkbox"
                        checked={visibleCols[key]}
                        onChange={() => onToggleVisibleCol(key)}
                      />
                      {label}
                    </label>
                  ))}
                </div>
              )}
            </div>
          </>
        )}

        <button
          type="button"
          className="small icon-btn"
          title="キーボードショートカット一覧 (?)"
          aria-label="ショートカット一覧"
          onClick={onOpenShortcutHelp}
        >
          <HelpCircle size={12} />
        </button>

        <SelectionMenuDropdown
          characters={characters}
          checkedCount={checkedCount}
          filteredRowsCount={filteredRowsCount}
          flatRowsCount={flatRowsCount}
          onSelectByPredicate={onSelectByPredicate}
          onClearChecked={onClearChecked}
        />

        <button
          type="button"
          className="small primary"
          disabled={!selectedProjectId}
          onClick={onOpenAddModal}
        >
          <Plus size={12} /> セリフ追加
        </button>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          onClick={onOpenBulkModal}
        >
          <FileText size={12} /> 台本を一括貼付
        </button>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          title="CSVファイル / TSVコピペ / Google スプレッドシートから列マッピング付きで台本をインポート"
          onClick={onOpenImportModal}
        >
          <Upload size={12} /> 台本インポート
        </button>

        <div className="dropdown-anchor" ref={csvExportMenuRef}>
          <button
            type="button"
            className="small"
            disabled={!selectedProjectId}
            aria-haspopup="menu"
            aria-expanded={csvExportMenuOpen}
            title="現在のプロジェクト台本を UTF-8 BOM 付き CSV で出力（未知列も保持）"
            onClick={() => setCsvExportMenuOpen((v) => !v)}
          >
            <FileSpreadsheet size={12} /> CSV出力 <ChevronDown size={11} />
          </button>
          {csvExportMenuOpen && (
            <div className="studio-menu" role="menu">
              <button
                type="button"
                className="studio-menu-item"
                role="menuitem"
                onClick={() => {
                  setCsvExportMenuOpen(false);
                  onExportCsv('wide');
                }}
              >
                横持ち CSV で保存（A〜P互換）
              </button>
              <button
                type="button"
                className="studio-menu-item"
                role="menuitem"
                onClick={() => {
                  setCsvExportMenuOpen(false);
                  onExportCsv('long');
                }}
              >
                縦持ち CSV で保存（Long）
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          title="採用音声を連番WAV＋CSV/JSONマニフェストで一括書き出し"
          onClick={onOpenAudioExportModal}
        >
          <Download size={12} /> 音声一括書き出し
        </button>

        <button
          type="button"
          className={`small ${staleCount > 0 ? 'warn-btn' : ''}`}
          style={
            staleCount > 0
              ? { borderColor: 'var(--warn)', color: 'var(--warn)', fontWeight: 600 }
              : undefined
          }
          disabled={!selectedProjectId}
          title="台本・設定・辞書・参照素材の変更による過去音声との差分を確認"
          onClick={onOpenStalenessModal}
        >
          <AlertTriangle size={12} /> 差分確認{staleCount > 0 ? ` (${staleCount})` : ''}
        </button>

        <div style={{ marginLeft: 'auto' }} className="row">
          <label
            className="row"
            style={{
              fontSize: 11.5,
              cursor: 'pointer',
              color: skipLoraOnce ? 'var(--accent)' : 'var(--text-muted)',
            }}
            title="プリセット設定を変更せず、今回の生成・リテイクだけ LoRA を外します"
          >
            <input
              type="checkbox"
              checked={skipLoraOnce}
              onChange={(e) => onSkipLoraOnceChange(e.target.checked)}
            />
            今回だけLoRAなし
          </label>
          <span className="muted tabular" style={{ fontSize: 11.5 }}>
            {filteredRowsCount} / {flatRowsCount} 件
          </span>
          <select
            aria-label="一括生成の実行順"
            title="複数件の生成実行順（モデル・LoRA最適化はVRAM切替回数を最小化します。台本順は変更しません）"
            value={orderStrategy}
            onChange={(e) => onOrderStrategyChange(e.target.value as OrderStrategy)}
            style={{ fontSize: 11.5 }}
          >
            <option value="script_order">実行順: 台本順</option>
            <option value="optimize_model_lora">実行順: モデル・LoRA最適化</option>
            <option value="by_character">実行順: キャラ別まとめ</option>
          </select>
          <select
            aria-label="一括生成の候補数"
            title="一括生成時の候補数（1〜4候補を連続生成して比較できます）"
            value={batchCandidates}
            onChange={(e) => onBatchCandidatesChange(Number(e.target.value))}
            style={{ fontSize: 11.5 }}
          >
            <option value={1}>1候補</option>
            <option value={2}>2候補</option>
            <option value={3}>3候補</option>
            <option value={4}>4候補</option>
          </select>
          {checkedCount > 0 ? (
            <>
              <button
                type="button"
                className="small"
                title="チェック選択中のセリフのプリセット・Caption・話速・カテゴリー・タグ等を一括編集"
                onClick={onOpenBulkEditModal}
              >
                <Pencil size={12} /> 一括編集 ({checkedCount}件)
              </button>
              <button
                type="button"
                className="small"
                title="チェック選択中の生成済み音声へ FFmpeg 音声加工（話速・音量・無音・SR）を一括適用"
                onClick={onOpenBatchPostSpeedModal}
              >
                <Gauge size={12} /> 音声加工 ({checkedCount}件)
              </button>
              <button type="button" className="primary small" onClick={onEnqueueSelected}>
                <Mic size={12} /> 選択を生成 ({checkedCount}件)
              </button>
            </>
          ) : (
            <button
              type="button"
              className="primary small"
              disabled={ungeneratedCount === 0}
              title="未生成のセリフをすべて生成キューへ登録"
              onClick={onEnqueueUngenerated}
            >
              <Mic size={12} /> 未生成を一括生成 ({ungeneratedCount}件)
            </button>
          )}
        </div>
      </div>

      {showAdvancedFilters && (
        <AdvancedFiltersBar
          sceneFilter={sceneFilter}
          onSceneFilterChange={onSceneFilterChange}
          tagFilter={tagFilter}
          onTagFilterChange={onTagFilterChange}
          reviewFilter={reviewFilter}
          onReviewFilterChange={onReviewFilterChange}
          dictEnabledFilter={dictEnabledFilter}
          onDictEnabledFilterChange={onDictEnabledFilterChange}
          stalenessFlagFilter={stalenessFlagFilter}
          onStalenessFlagFilterChange={onStalenessFlagFilterChange}
          onReset={onResetAdvancedFilters}
        />
      )}
    </>
  );
}
