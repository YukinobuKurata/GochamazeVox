import { useEffect, useRef, useState } from 'react';
import { CheckSquare, ChevronDown, Square } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { Character } from '../../types/api';
import type { FlatRow } from './types';

interface SelectionMenuDropdownProps {
  characters: Character[];
  checkedCount: number;
  filteredRowsCount: number;
  flatRowsCount: number;
  onSelectByPredicate: (pred: (r: FlatRow) => boolean, scope?: 'filtered' | 'all') => void;
  onClearChecked: () => void;
}

export function SelectionMenuDropdown({
  characters,
  checkedCount,
  filteredRowsCount,
  flatRowsCount,
  onSelectByPredicate,
  onClearChecked,
}: SelectionMenuDropdownProps) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const handlePredicate = (pred: (r: FlatRow) => boolean, scope?: 'filtered' | 'all') => {
    onSelectByPredicate(pred, scope);
    setOpen(false);
  };

  return (
    <div className="popover-anchor" ref={menuRef}>
      <button
        type="button"
        className="small"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <CheckSquare size={12} /> {t('workspace.selectionMenu.button', { count: checkedCount })}{' '}
        <ChevronDown size={12} />
      </button>
      {open && (
        <div
          className="studio-menu-dropdown"
          role="menu"
          style={{ minWidth: 235, maxHeight: 400, overflowY: 'auto' }}
        >
          <div className="studio-menu-section">{t('workspace.selectionMenu.sectionRange')}</div>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate(() => true, 'filtered')}
          >
            <CheckSquare size={12} />{' '}
            {t('workspace.selectionMenu.selectVisible', { count: filteredRowsCount })}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate(() => true, 'all')}
          >
            <CheckSquare size={12} />{' '}
            {t('workspace.selectionMenu.selectAllProject', { count: flatRowsCount })}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => {
              onClearChecked();
              setOpen(false);
            }}
          >
            <Square size={12} /> {t('workspace.selectionMenu.clearAll')}
          </button>

          <div className="studio-menu-section">{t('workspace.selectionMenu.sectionByStatus')}</div>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() =>
              handlePredicate((r) => r.assignment.generation_status === 'not_generated')
            }
          >
            {t('workspace.selectionMenu.onlyUngenerated')}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.generation_status === 'failed')}
          >
            {t('workspace.selectionMenu.onlyFailed')}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.review_status === 'needs_retake')}
          >
            {t('workspace.selectionMenu.onlyNeedsRetake')}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() =>
              handlePredicate((r) => (r.assignment.staleness_flags?.length ?? 0) > 0)
            }
          >
            {t('workspace.selectionMenu.onlyStale')}
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.review_status !== 'adopted')}
          >
            {t('workspace.selectionMenu.excludeAdopted')}
          </button>

          {characters.length > 0 && (
            <>
              <div className="studio-menu-section">
                {t('workspace.selectionMenu.sectionByCharacter')}
              </div>
              {characters.map((c) => (
                <div key={c.id} className="row" style={{ gap: 2, padding: '0 4px' }}>
                  <button
                    type="button"
                    className="studio-menu-item"
                    role="menuitem"
                    style={{ flex: 1 }}
                    onClick={() => handlePredicate((r) => r.assignment.character_id === c.id)}
                  >
                    {t('workspace.selectionMenu.selectAllChar', { character: c.name })}
                  </button>
                  <button
                    type="button"
                    className="studio-menu-item"
                    role="menuitem"
                    style={{ width: 'auto', fontSize: 11 }}
                    title={t('workspace.selectionMenu.selectUngeneratedCharTitle', {
                      character: c.name,
                    })}
                    onClick={() =>
                      handlePredicate(
                        (r) =>
                          r.assignment.character_id === c.id &&
                          r.assignment.generation_status === 'not_generated',
                      )
                    }
                  >
                    {t('status.gen.not_generated')}
                  </button>
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}

interface AdvancedFiltersBarProps {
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
  onReset: () => void;
}

export function AdvancedFiltersBar({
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
  onReset,
}: AdvancedFiltersBarProps) {
  const { t } = useI18n();

  return (
    <div
      className="toolbar"
      style={{
        borderTop: 'none',
        background: 'var(--bg-subtle)',
        padding: '6px 12px',
        gap: 8,
        flexWrap: 'wrap',
      }}
    >
      <input
        type="text"
        aria-label={t('workspace.advFilter.sceneAria')}
        placeholder={t('workspace.advFilter.scenePlaceholder')}
        value={sceneFilter}
        onChange={(e) => onSceneFilterChange(e.target.value)}
        style={{ width: 120, fontSize: 11.5 }}
      />
      <input
        type="text"
        aria-label={t('workspace.advFilter.tagAria')}
        placeholder={t('workspace.advFilter.tagPlaceholder')}
        value={tagFilter}
        onChange={(e) => onTagFilterChange(e.target.value)}
        style={{ width: 120, fontSize: 11.5 }}
      />
      <select
        aria-label={t('workspace.advFilter.reviewAria')}
        value={reviewFilter}
        onChange={(e) => onReviewFilterChange(e.target.value)}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">{t('workspace.advFilter.reviewAll')}</option>
        <option value="unreviewed">{t('status.review.unreviewed')}</option>
        <option value="adopted">{t('status.review.adopted')}</option>
        <option value="hold">{t('status.review.hold')}</option>
        <option value="needs_retake">{t('status.review.needs_retake')}</option>
        <option value="rejected">{t('status.review.rejected')}</option>
      </select>
      <select
        aria-label={t('workspace.advFilter.dictAria')}
        value={dictEnabledFilter}
        onChange={(e) => onDictEnabledFilterChange(e.target.value as 'all' | 'on' | 'off')}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">{t('workspace.advFilter.dictAll')}</option>
        <option value="on">{t('workspace.advFilter.dictOn')}</option>
        <option value="off">{t('workspace.advFilter.dictOff')}</option>
      </select>
      <select
        aria-label={t('workspace.advFilter.stalenessAria')}
        value={stalenessFlagFilter}
        onChange={(e) => onStalenessFlagFilterChange(e.target.value)}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">{t('workspace.advFilter.stalenessAll')}</option>
        <option value="script_changed">{t('staleness.script_changed.short')}</option>
        <option value="settings_changed">{t('staleness.settings_changed.short')}</option>
        <option value="dictionary_changed">{t('staleness.dictionary_changed.short')}</option>
        <option value="asset_changed">{t('staleness.asset_changed.short')}</option>
        <option value="post_process_changed">{t('staleness.post_process_changed.short')}</option>
      </select>
      <button type="button" className="small ghost" onClick={onReset}>
        {t('workspace.advFilter.resetButton')}
      </button>
    </div>
  );
}
