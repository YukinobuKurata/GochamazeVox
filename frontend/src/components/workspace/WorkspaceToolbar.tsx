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
import { useI18n } from '../../i18n';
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
  const { t } = useI18n();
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
        <div className="segmented-toggle" role="group" aria-label={t('workspace.toolbar.viewModeAria')}>
          <button
            type="button"
            className={viewMode === 'list' ? 'active' : ''}
            title={t('workspace.toolbar.viewListTitle')}
            onClick={() => onSetViewMode('list')}
          >
            <List size={12} /> {t('workspace.toolbar.viewList')}
          </button>
          <button
            type="button"
            className={viewMode === 'matrix' ? 'active' : ''}
            title={t('workspace.toolbar.viewMatrixTitle')}
            onClick={() => onSetViewMode('matrix')}
          >
            <LayoutGrid size={12} /> {t('workspace.toolbar.viewMatrix')}
          </button>
        </div>

        <input
          type="search"
          aria-label={t('workspace.toolbar.searchAria')}
          placeholder={t('workspace.toolbar.searchPlaceholder')}
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          style={{ width: 170 }}
        />
        <select
          aria-label={t('workspace.toolbar.charFilterAria')}
          value={charFilter}
          onChange={(e) => onCharFilterChange(e.target.value)}
        >
          <option value="all">{t('workspace.toolbar.allCharacters')}</option>
          {characters.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.slug})
            </option>
          ))}
        </select>
        {availableCategories.length > 0 && (
          <div className="row" style={{ gap: 2 }}>
            <select
              aria-label={t('workspace.toolbar.categoryFilterAria')}
              value={categoryFilter}
              onChange={(e) => onCategoryFilterChange(e.target.value)}
            >
              <option value="all">{t('workspace.toolbar.allCategories')}</option>
              {availableCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="icon-only small"
              title={t('workspace.categoryRename.title')}
              aria-label={t('workspace.categoryRename.title')}
              onClick={onOpenCategoryRename}
            >
              <Pencil size={12} />
            </button>
          </div>
        )}
        <select
          aria-label={t('workspace.toolbar.statusFilterAria')}
          value={statusFilter}
          onChange={(e) => onStatusFilterChange(e.target.value)}
        >
          <option value="all">{t('workspace.toolbar.allStatuses')}</option>
          <option value="not_generated">{t('status.gen.not_generated')}</option>
          <option value="generated">{t('status.gen.generated')}</option>
          <option value="failed">{t('status.gen.failed')}</option>
          <option value="needs_retake">{t('status.review.needs_retake')}</option>
          <option value="stale">{t('workspace.toolbar.statusStale')}</option>
          <option value="adopted">{t('workspace.toolbar.statusAdopted')}</option>
        </select>

        <button
          type="button"
          className={`small ${hasAdvancedFilterActive ? 'primary' : ''}`}
          title={t('workspace.toolbar.advancedFilterTitle')}
          onClick={onToggleAdvancedFilters}
        >
          <Filter size={12} /> {t('workspace.toolbar.advancedFilterButton')}
        </button>

        {viewMode === 'list' && (
          <>
            <select
              aria-label={t('workspace.toolbar.sortAria')}
              title={t('workspace.toolbar.sortTitle')}
              value={sortBy}
              onChange={(e) => onSortByChange(e.target.value as WorkspaceSortBy)}
            >
              <option value="order">{t('workspace.toolbar.sortOrder')}</option>
              <option value="external_id">{t('workspace.toolbar.sortExternalId')}</option>
              <option value="character">{t('workspace.toolbar.sortCharacter')}</option>
              <option value="status">{t('workspace.toolbar.sortStatus')}</option>
              <option value="duration_desc">{t('workspace.toolbar.sortDurationDesc')}</option>
              <option value="duration_asc">{t('workspace.toolbar.sortDurationAsc')}</option>
            </select>
            <div className="popover-anchor">
              <button
                type="button"
                className="small icon-btn"
                title={t('workspace.toolbar.colMenuTitle')}
                aria-label={t('workspace.toolbar.colMenuAria')}
                onClick={onToggleColMenu}
              >
                <Columns size={12} />
              </button>
              {colMenuOpen && (
                <div className="studio-menu-dropdown" style={{ minWidth: 170, padding: 8 }}>
                  <div className="studio-menu-section">{t('workspace.toolbar.visibleColsHeading')}</div>
                  {(
                    [
                      ['captionSpeed', t('workspace.table.colCaptionSpeed')],
                      ['status', t('workspace.table.colStatus')],
                      ['takeCount', t('workspace.toolbar.colTakeCount')],
                      ['duration', t('workspace.table.colDuration')],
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
          title={t('workspace.toolbar.shortcutHelpTitle')}
          aria-label={t('workspace.toolbar.shortcutHelpAria')}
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
          <Plus size={12} /> {t('workspace.toolbar.addDialogue')}
        </button>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          onClick={onOpenBulkModal}
        >
          <FileText size={12} /> {t('workspace.toolbar.bulkPaste')}
        </button>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          title={t('workspace.toolbar.importScriptTitle')}
          onClick={onOpenImportModal}
        >
          <Upload size={12} /> {t('workspace.toolbar.importScript')}
        </button>

        <div className="dropdown-anchor" ref={csvExportMenuRef}>
          <button
            type="button"
            className="small"
            disabled={!selectedProjectId}
            aria-haspopup="menu"
            aria-expanded={csvExportMenuOpen}
            title={t('workspace.toolbar.exportCsvTitle')}
            onClick={() => setCsvExportMenuOpen((v) => !v)}
          >
            <FileSpreadsheet size={12} /> {t('workspace.toolbar.exportCsv')} <ChevronDown size={11} />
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
                {t('workspace.toolbar.exportCsvWide')}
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
                {t('workspace.toolbar.exportCsvLong')}
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          className="small"
          disabled={!selectedProjectId}
          title={t('workspace.toolbar.exportAudioTitle')}
          onClick={onOpenAudioExportModal}
        >
          <Download size={12} /> {t('workspace.toolbar.exportAudio')}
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
          title={t('workspace.toolbar.stalenessTitle')}
          onClick={onOpenStalenessModal}
        >
          <AlertTriangle size={12} /> {t('workspace.staleness.checkDiff')}
          {staleCount > 0 ? ` (${staleCount})` : ''}
        </button>

        <div style={{ marginLeft: 'auto' }} className="row">
          <label
            className="row"
            style={{
              fontSize: 11.5,
              cursor: 'pointer',
              color: skipLoraOnce ? 'var(--accent)' : 'var(--text-muted)',
            }}
            title={t('workspace.toolbar.skipLoraOnceTitle')}
          >
            <input
              type="checkbox"
              checked={skipLoraOnce}
              onChange={(e) => onSkipLoraOnceChange(e.target.checked)}
            />
            {t('workspace.toolbar.skipLoraOnce')}
          </label>
          <span className="muted tabular" style={{ fontSize: 11.5 }}>
            {t('workspace.toolbar.rowCount', {
              filtered: filteredRowsCount,
              total: flatRowsCount,
            })}
          </span>
          <select
            aria-label={t('workspace.toolbar.orderStrategyAria')}
            title={t('workspace.toolbar.orderStrategyTitle')}
            value={orderStrategy}
            onChange={(e) => onOrderStrategyChange(e.target.value as OrderStrategy)}
            style={{ fontSize: 11.5 }}
          >
            <option value="script_order">{t('workspace.toolbar.orderScript')}</option>
            <option value="optimize_model_lora">{t('workspace.toolbar.orderOptimizeModelLora')}</option>
            <option value="by_character">{t('workspace.toolbar.orderByCharacter')}</option>
          </select>
          <select
            aria-label={t('workspace.toolbar.batchCandidatesAria')}
            title={t('workspace.toolbar.batchCandidatesTitle')}
            value={batchCandidates}
            onChange={(e) => onBatchCandidatesChange(Number(e.target.value))}
            style={{ fontSize: 11.5 }}
          >
            <option value={1}>{t('workspace.candidateSingle')}</option>
            <option value={2}>{t('workspace.candidatePlural', { count: 2 })}</option>
            <option value={3}>{t('workspace.candidatePlural', { count: 3 })}</option>
            <option value={4}>{t('workspace.candidatePlural', { count: 4 })}</option>
          </select>
          {checkedCount > 0 ? (
            <>
              <button
                type="button"
                className="small"
                title={t('workspace.toolbar.bulkEditTitle')}
                onClick={onOpenBulkEditModal}
              >
                <Pencil size={12} />{' '}
                {t('workspace.toolbar.bulkEditButton', { count: checkedCount })}
              </button>
              <button
                type="button"
                className="small"
                title={t('workspace.toolbar.batchPostSpeedTitle')}
                onClick={onOpenBatchPostSpeedModal}
              >
                <Gauge size={12} />{' '}
                {t('workspace.toolbar.batchPostSpeedButton', { count: checkedCount })}
              </button>
              <button type="button" className="primary small" onClick={onEnqueueSelected}>
                <Mic size={12} />{' '}
                {t('workspace.toolbar.generateSelectedButton', { count: checkedCount })}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="primary small"
              disabled={ungeneratedCount === 0}
              title={t('workspace.toolbar.generateUngeneratedTitle')}
              onClick={onEnqueueUngenerated}
            >
              <Mic size={12} />{' '}
              {t('workspace.toolbar.generateUngeneratedButton', { count: ungeneratedCount })}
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
