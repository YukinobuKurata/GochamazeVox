import { useEffect, useRef, useState } from 'react';
import { CheckSquare, ChevronDown, Square } from 'lucide-react';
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
        <CheckSquare size={12} /> 選択 ({checkedCount}) <ChevronDown size={12} />
      </button>
      {open && (
        <div
          className="studio-menu-dropdown"
          role="menu"
          style={{ minWidth: 235, maxHeight: 400, overflowY: 'auto' }}
        >
          <div className="studio-menu-section">範囲選択</div>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate(() => true, 'filtered')}
          >
            <CheckSquare size={12} /> 表示中を全選択 ({filteredRowsCount}件)
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate(() => true, 'all')}
          >
            <CheckSquare size={12} /> プロジェクト全体を全選択 ({flatRowsCount}件)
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
            <Square size={12} /> 選択を全解除
          </button>

          <div className="studio-menu-section">状態条件で選択（表示中から）</div>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() =>
              handlePredicate((r) => r.assignment.generation_status === 'not_generated')
            }
          >
            未生成のみ選択
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.generation_status === 'failed')}
          >
            生成失敗のみ選択
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.review_status === 'needs_retake')}
          >
            要リテイクのみ選択
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() =>
              handlePredicate((r) => (r.assignment.staleness_flags?.length ?? 0) > 0)
            }
          >
            再生成推奨のみ選択
          </button>
          <button
            type="button"
            className="studio-menu-item"
            role="menuitem"
            onClick={() => handlePredicate((r) => r.assignment.review_status !== 'adopted')}
          >
            採用済みを除外して選択
          </button>

          {characters.length > 0 && (
            <>
              <div className="studio-menu-section">キャラクター別選択（表示中から）</div>
              {characters.map((c) => (
                <div key={c.id} className="row" style={{ gap: 2, padding: '0 4px' }}>
                  <button
                    type="button"
                    className="studio-menu-item"
                    role="menuitem"
                    style={{ flex: 1 }}
                    onClick={() => handlePredicate((r) => r.assignment.character_id === c.id)}
                  >
                    {c.name} 全選択
                  </button>
                  <button
                    type="button"
                    className="studio-menu-item"
                    role="menuitem"
                    style={{ width: 'auto', fontSize: 11 }}
                    title={`${c.name} の未生成のみ選択`}
                    onClick={() =>
                      handlePredicate(
                        (r) =>
                          r.assignment.character_id === c.id &&
                          r.assignment.generation_status === 'not_generated',
                      )
                    }
                  >
                    未生成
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
        aria-label="シーンID絞り込み"
        placeholder="シーンID (例: S01)"
        value={sceneFilter}
        onChange={(e) => onSceneFilterChange(e.target.value)}
        style={{ width: 120, fontSize: 11.5 }}
      />
      <input
        type="text"
        aria-label="タグ絞り込み"
        placeholder="タグ検索…"
        value={tagFilter}
        onChange={(e) => onTagFilterChange(e.target.value)}
        style={{ width: 120, fontSize: 11.5 }}
      />
      <select
        aria-label="評価ステータス絞り込み"
        value={reviewFilter}
        onChange={(e) => onReviewFilterChange(e.target.value)}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">評価: すべて</option>
        <option value="unreviewed">未確認</option>
        <option value="adopted">採用</option>
        <option value="hold">保留</option>
        <option value="needs_retake">要リテイク</option>
        <option value="rejected">不採用</option>
      </select>
      <select
        aria-label="辞書適用絞り込み"
        value={dictEnabledFilter}
        onChange={(e) => onDictEnabledFilterChange(e.target.value as 'all' | 'on' | 'off')}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">辞書適用: すべて</option>
        <option value="on">辞書 ON のみ</option>
        <option value="off">辞書 OFF のみ</option>
      </select>
      <select
        aria-label="不整合種別絞り込み"
        value={stalenessFlagFilter}
        onChange={(e) => onStalenessFlagFilterChange(e.target.value)}
        style={{ fontSize: 11.5 }}
      >
        <option value="all">差分フラグ: すべて</option>
        <option value="script_changed">台本変更</option>
        <option value="settings_changed">設定変更</option>
        <option value="dictionary_changed">辞書変更</option>
        <option value="asset_changed">素材変更</option>
        <option value="post_process_changed">再加工推奨</option>
      </select>
      <button type="button" className="small ghost" onClick={onReset}>
        詳細条件クリア
      </button>
    </div>
  );
}
