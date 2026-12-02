import { Trash2 } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { AudioAsset, Character, CharacterPreset } from '../../types/api';
import { FilePickerModal } from '../FilePickerModal';
import { ModalDialog } from '../ui/ModalDialog';
import type { FallbackPickerState } from './PresetAssetCards';

interface PresetModalsProps {
  selectedChar: Character | null;
  selectedPreset: CharacterPreset | null;
  showNewCharModal: boolean;
  newSlug: string;
  newName: string;
  onChangeNewSlug: (val: string) => void;
  onChangeNewName: (val: string) => void;
  onCloseNewCharModal: () => void;
  onCreateCharacter: () => Promise<void>;
  showEditCharModal: boolean;
  editCharSlug: string;
  editCharName: string;
  onChangeEditCharSlug: (val: string) => void;
  onChangeEditCharName: (val: string) => void;
  onCloseEditCharModal: () => void;
  onUpdateCharacter: () => Promise<void>;
  showNewPresetModal: boolean;
  newPresetName: string;
  onChangeNewPresetName: (val: string) => void;
  onCloseNewPresetModal: () => void;
  onCreatePreset: () => Promise<void>;
  showDeletePresetModal: boolean;
  onCloseDeletePresetModal: () => void;
  onConfirmDeletePreset: () => Promise<void>;
  showRefAssetPicker: boolean;
  loadingRefAssets: boolean;
  refAssetsList: AudioAsset[];
  onCloseRefAssetPicker: () => void;
  onSelectRefAsset: (asset: AudioAsset) => void;
  fallbackPicker: FallbackPickerState | null;
  onCloseFallbackPicker: () => void;
  onSelectFallbackPath: (pickedPath: string) => Promise<void>;
}

export function PresetModals({
  selectedChar,
  selectedPreset,
  showNewCharModal,
  newSlug,
  newName,
  onChangeNewSlug,
  onChangeNewName,
  onCloseNewCharModal,
  onCreateCharacter,
  showEditCharModal,
  editCharSlug,
  editCharName,
  onChangeEditCharSlug,
  onChangeEditCharName,
  onCloseEditCharModal,
  onUpdateCharacter,
  showNewPresetModal,
  newPresetName,
  onChangeNewPresetName,
  onCloseNewPresetModal,
  onCreatePreset,
  showDeletePresetModal,
  onCloseDeletePresetModal,
  onConfirmDeletePreset,
  showRefAssetPicker,
  loadingRefAssets,
  refAssetsList,
  onCloseRefAssetPicker,
  onSelectRefAsset,
  fallbackPicker,
  onCloseFallbackPicker,
  onSelectFallbackPath,
}: PresetModalsProps) {
  const { t } = useI18n();

  return (
    <>
      {/* Modal: New Character */}
      <ModalDialog
        open={showNewCharModal}
        title={t('presets.modal.newChar.title')}
        onClose={onCloseNewCharModal}
        maxWidth={440}
        footer={
          <>
            <button type="button" onClick={onCloseNewCharModal}>
              {t('common.cancel')}
            </button>
            <button type="button" className="primary" onClick={() => void onCreateCharacter()}>
              {t('presets.modal.newChar.submit')}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">{t('presets.modal.newChar.slugLabel')}</span>
          <input
            autoFocus
            placeholder={t('presets.modal.newChar.slugPlaceholder')}
            value={newSlug}
            onChange={(e) => onChangeNewSlug(e.target.value)}
          />
          <span className="form-label">{t('presets.modal.newChar.nameLabel')}</span>
          <input
            placeholder={t('presets.modal.newChar.namePlaceholder')}
            value={newName}
            onChange={(e) => onChangeNewName(e.target.value)}
          />
        </div>
      </ModalDialog>

      {/* Modal: Edit Character */}
      <ModalDialog
        open={showEditCharModal}
        title={t('presets.modal.editChar.title')}
        onClose={onCloseEditCharModal}
        maxWidth={460}
        footer={
          <>
            <button type="button" onClick={onCloseEditCharModal}>
              {t('common.cancel')}
            </button>
            <button type="button" className="primary" onClick={() => void onUpdateCharacter()}>
              {t('common.save')}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">{t('presets.modal.newChar.slugLabel')}</span>
          <input
            autoFocus
            className="mono"
            placeholder={t('presets.modal.newChar.slugPlaceholder')}
            value={editCharSlug}
            onChange={(e) => onChangeEditCharSlug(e.target.value)}
          />
          <span className="form-label">{t('presets.modal.newChar.nameLabel')}</span>
          <input
            placeholder={t('presets.modal.newChar.namePlaceholder')}
            value={editCharName}
            onChange={(e) => onChangeEditCharName(e.target.value)}
          />
        </div>
        <div className="muted" style={{ fontSize: 11, marginTop: 10, lineHeight: 1.5 }}>
          {t('presets.modal.editChar.slugNote')}
        </div>
      </ModalDialog>

      {/* Modal: New Preset */}
      <ModalDialog
        open={showNewPresetModal}
        title={t('presets.modal.newPreset.title', { name: selectedChar?.name ?? '' })}
        onClose={onCloseNewPresetModal}
        maxWidth={440}
        footer={
          <>
            <button type="button" onClick={onCloseNewPresetModal}>
              {t('common.cancel')}
            </button>
            <button type="button" className="primary" onClick={() => void onCreatePreset()}>
              {t('common.create')}
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">{t('presets.modal.newPreset.nameLabel')}</span>
          <input
            autoFocus
            placeholder={t('presets.modal.newPreset.namePlaceholder')}
            value={newPresetName}
            onChange={(e) => onChangeNewPresetName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void onCreatePreset();
            }}
          />
        </div>
      </ModalDialog>

      {/* Modal: Confirm Delete Preset */}
      <ModalDialog
        open={showDeletePresetModal}
        title={t('presets.modal.deletePreset.title')}
        onClose={onCloseDeletePresetModal}
        maxWidth={460}
        footer={
          <>
            <button type="button" onClick={onCloseDeletePresetModal}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className="danger"
              onClick={() => void onConfirmDeletePreset()}
            >
              <Trash2 size={13} /> {t('presets.modal.deletePreset.confirm')}
            </button>
          </>
        }
      >
        {selectedPreset && (
          <div style={{ display: 'grid', gap: 8 }}>
            <div>
              {t('presets.modal.deletePreset.bodyPrefix')}
              <strong>
                {t('presets.modal.deletePreset.bodyNameQuote', { name: selectedPreset.name })}
              </strong>
              {t('presets.modal.deletePreset.bodySuffix')}
            </div>
            <div className="muted" style={{ fontSize: 12 }}>
              {t('presets.modal.deletePreset.noteBase')}
              {selectedPreset.is_default &&
                (selectedChar?.presets.length ?? 0) > 1 &&
                t('presets.modal.deletePreset.noteDefaultTransfer')}
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Reference Audio Asset Picker Modal (Phase 4B) */}
      <ModalDialog
        open={showRefAssetPicker}
        title={t('presets.modal.refAsset.title')}
        onClose={onCloseRefAssetPicker}
        maxWidth={680}
      >
        <div className="col" style={{ gap: 8 }}>
          {loadingRefAssets ? (
            <div className="muted" style={{ padding: 20, textAlign: 'center' }}>
              {t('presets.modal.refAsset.loading')}
            </div>
          ) : refAssetsList.length === 0 ? (
            <div className="muted" style={{ padding: 20, textAlign: 'center' }}>
              {t('presets.modal.refAsset.empty')}
            </div>
          ) : (
            <div style={{ maxHeight: 360, overflow: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>{t('presets.modal.refAsset.colFile')}</th>
                    <th style={{ width: 110 }}>{t('presets.modal.refAsset.colChar')}</th>
                    <th style={{ width: 120 }}>{t('presets.modal.refAsset.colAction')}</th>
                  </tr>
                </thead>
                <tbody>
                  {refAssetsList.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <div style={{ fontSize: 12.5, fontWeight: 500 }}>{a.filename}</div>
                        <div className="muted" style={{ fontSize: 11 }}>
                          {a.content_text || a.file_path}
                        </div>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        {a.character_name || t('presets.modal.refAsset.unassigned')}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="small primary"
                          onClick={() => onSelectRefAsset(a)}
                        >
                          {t('common.select')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </ModalDialog>

      {/* Secondary Fallback Web File Picker */}
      {fallbackPicker && (
        <FilePickerModal
          title={fallbackPicker.title}
          kind={fallbackPicker.kind}
          onClose={onCloseFallbackPicker}
          onSelect={onSelectFallbackPath}
        />
      )}
    </>
  );
}
