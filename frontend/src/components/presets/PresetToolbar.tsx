import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Copy, Download, FolderOpen, Plus, Save, Trash2, Upload } from 'lucide-react';
import type { Character, CharacterPreset } from '../../types/api';

interface PresetToolbarProps {
  selectedChar: Character;
  selectedPreset: CharacterPreset | null;
  pickingField: string | null;
  onPickThumbnail: () => void;
  onSelectPreset: (presetId: string) => void;
  onOpenNewPresetModal: () => void;
  onDuplicatePreset: () => Promise<void>;
  onOpenDeletePresetModal: () => void;
  onExportSinglePreset: () => Promise<void>;
  onExportAllPresets: () => Promise<void>;
  onOpenImportPresetDialog: () => Promise<void>;
  onSavePreset: () => Promise<void>;
}

export function PresetToolbar({
  selectedChar,
  selectedPreset,
  pickingField,
  onPickThumbnail,
  onSelectPreset,
  onOpenNewPresetModal,
  onDuplicatePreset,
  onOpenDeletePresetModal,
  onExportSinglePreset,
  onExportAllPresets,
  onOpenImportPresetDialog,
  onSavePreset,
}: PresetToolbarProps) {
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const exportMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!exportMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(e.target as Node)) {
        setExportMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setExportMenuOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [exportMenuOpen]);

  return (
    <div className="toolbar">
      <strong>{selectedChar.name}</strong>
      <button
        type="button"
        className="small"
        disabled={pickingField !== null}
        onClick={onPickThumbnail}
      >
        <FolderOpen size={12} /> サムネイル
      </button>

      <span className="divider" aria-hidden="true" />

      {selectedPreset && (
        <select
          aria-label="プリセット選択"
          value={selectedPreset.id}
          onChange={(e) => onSelectPreset(e.target.value)}
          style={{ maxWidth: 195 }}
        >
          {selectedChar.presets.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} {p.is_default ? '★既定' : ''}
            </option>
          ))}
        </select>
      )}

      <button
        type="button"
        className="small"
        title="新しいプリセットを作成"
        onClick={onOpenNewPresetModal}
      >
        <Plus size={12} /> 新規
      </button>

      {selectedPreset && (
        <>
          <button
            type="button"
            className="small"
            title="選択中プリセットを複製"
            onClick={() => void onDuplicatePreset()}
          >
            <Copy size={12} /> 複製
          </button>
          <button
            type="button"
            className="small danger"
            title="選択中プリセットを削除"
            onClick={onOpenDeletePresetModal}
          >
            <Trash2 size={12} /> 削除
          </button>
        </>
      )}

      {/* Export Menu (single / all) + Import */}
      <div className="popover-anchor" ref={exportMenuRef}>
        <button
          type="button"
          className="small"
          disabled={selectedChar.presets.length === 0}
          aria-expanded={exportMenuOpen}
          onClick={() => setExportMenuOpen((o) => !o)}
        >
          <Download size={12} /> 出力 <ChevronDown size={11} />
        </button>
        {exportMenuOpen && (
          <div className="studio-menu-dropdown" role="menu">
            {selectedPreset && (
              <button
                type="button"
                className="studio-menu-item"
                role="menuitem"
                onClick={() => {
                  setExportMenuOpen(false);
                  void onExportSinglePreset();
                }}
              >
                <Download size={12} /> 選択中プリセットを出力
              </button>
            )}
            <button
              type="button"
              className="studio-menu-item"
              role="menuitem"
              onClick={() => {
                setExportMenuOpen(false);
                void onExportAllPresets();
              }}
            >
              <Download size={12} /> このキャラの全プリセットを出力 ({selectedChar.presets.length}件)
            </button>
          </div>
        )}
      </div>

      <button
        type="button"
        className="small"
        title="エクスポートしたプリセット JSON をこのキャラクターへ取り込み"
        onClick={() => void onOpenImportPresetDialog()}
      >
        <Upload size={12} /> インポート
      </button>

      {selectedPreset && (
        <button
          type="button"
          className="primary small"
          style={{ marginLeft: 'auto' }}
          onClick={() => void onSavePreset()}
        >
          <Save size={12} /> 保存
        </button>
      )}
    </div>
  );
}
