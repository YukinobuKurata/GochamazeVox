import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Copy, Download, FolderOpen, Pencil, Plus, Save, Trash2, Upload } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { Character, CharacterPreset } from '../../types/api';

interface PresetToolbarProps {
  selectedChar: Character;
  selectedPreset: CharacterPreset | null;
  pickingField: string | null;
  onOpenEditCharacter: () => void;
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
  onOpenEditCharacter,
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
  const { t } = useI18n();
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
      <span className="mono muted" style={{ fontSize: 11 }}>
        ({selectedChar.slug})
      </span>
      <button
        type="button"
        className="small icon-btn"
        title={t('presets.toolbar.editCharTitle')}
        aria-label={t('presets.toolbar.editCharTitle')}
        onClick={onOpenEditCharacter}
      >
        <Pencil size={12} />
      </button>
      <button
        type="button"
        className="small"
        disabled={pickingField !== null}
        onClick={onPickThumbnail}
      >
        <FolderOpen size={12} /> {t('presets.toolbar.thumbnail')}
      </button>

      <span className="divider" aria-hidden="true" />

      {selectedPreset && (
        <select
          aria-label={t('presets.toolbar.selectPresetAria')}
          value={selectedPreset.id}
          onChange={(e) => onSelectPreset(e.target.value)}
          style={{ maxWidth: 195 }}
        >
          {selectedChar.presets.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} {p.is_default ? t('presets.toolbar.defaultBadge') : ''}
            </option>
          ))}
        </select>
      )}

      <button
        type="button"
        className="small"
        title={t('presets.toolbar.newPresetTitle')}
        onClick={onOpenNewPresetModal}
      >
        <Plus size={12} /> {t('presets.toolbar.new')}
      </button>

      {selectedPreset && (
        <>
          <button
            type="button"
            className="small"
            title={t('presets.toolbar.duplicateTitle')}
            onClick={() => void onDuplicatePreset()}
          >
            <Copy size={12} /> {t('common.duplicate')}
          </button>
          <button
            type="button"
            className="small danger"
            title={t('presets.toolbar.deleteTitle')}
            onClick={onOpenDeletePresetModal}
          >
            <Trash2 size={12} /> {t('common.delete')}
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
          <Download size={12} /> {t('presets.toolbar.export')} <ChevronDown size={11} />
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
                <Download size={12} /> {t('presets.toolbar.exportSingle')}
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
              <Download size={12} />{' '}
              {t('presets.toolbar.exportAll', { count: selectedChar.presets.length })}
            </button>
          </div>
        )}
      </div>

      <button
        type="button"
        className="small"
        title={t('presets.toolbar.importTitle')}
        onClick={() => void onOpenImportPresetDialog()}
      >
        <Upload size={12} /> {t('common.import')}
      </button>

      {selectedPreset && (
        <button
          type="button"
          className="primary small"
          style={{ marginLeft: 'auto' }}
          onClick={() => void onSavePreset()}
        >
          <Save size={12} /> {t('common.save')}
        </button>
      )}
    </div>
  );
}
