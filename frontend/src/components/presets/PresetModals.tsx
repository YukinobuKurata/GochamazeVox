import { Trash2 } from 'lucide-react';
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
  return (
    <>
      {/* Modal: New Character */}
      <ModalDialog
        open={showNewCharModal}
        title="キャラクターを新規登録"
        onClose={onCloseNewCharModal}
        maxWidth={440}
        footer={
          <>
            <button type="button" onClick={onCloseNewCharModal}>
              キャンセル
            </button>
            <button type="button" className="primary" onClick={() => void onCreateCharacter()}>
              登録
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">キャラクターID *</span>
          <input
            autoFocus
            placeholder="英数字（例: speaker_a）"
            value={newSlug}
            onChange={(e) => onChangeNewSlug(e.target.value)}
          />
          <span className="form-label">表示名 *</span>
          <input
            placeholder="例: キャラクターA"
            value={newName}
            onChange={(e) => onChangeNewName(e.target.value)}
          />
        </div>
      </ModalDialog>

      {/* Modal: New Preset */}
      <ModalDialog
        open={showNewPresetModal}
        title={`新規プリセット作成（${selectedChar?.name ?? ''}）`}
        onClose={onCloseNewPresetModal}
        maxWidth={440}
        footer={
          <>
            <button type="button" onClick={onCloseNewPresetModal}>
              キャンセル
            </button>
            <button type="button" className="primary" onClick={() => void onCreatePreset()}>
              作成
            </button>
          </>
        }
      >
        <div className="form-grid">
          <span className="form-label">プリセット名 *</span>
          <input
            autoFocus
            placeholder="例: ナレーション用 / テンション高め"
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
        title="プリセットを削除しますか？"
        onClose={onCloseDeletePresetModal}
        maxWidth={460}
        footer={
          <>
            <button type="button" onClick={onCloseDeletePresetModal}>
              キャンセル
            </button>
            <button
              type="button"
              className="danger"
              onClick={() => void onConfirmDeletePreset()}
            >
              <Trash2 size={13} /> 削除する
            </button>
          </>
        }
      >
        {selectedPreset && (
          <div style={{ display: 'grid', gap: 8 }}>
            <div>
              プリセット <strong>「{selectedPreset.name}」</strong> を削除します。
            </div>
            <div className="muted" style={{ fontSize: 12 }}>
              ※ すでに生成済みの音声 Take やスナップショット履歴は削除されません。
              {selectedPreset.is_default &&
                (selectedChar?.presets.length ?? 0) > 1 &&
                ' 既定プリセットは残る別プリセットへ自動で引き継がれます。'}
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Reference Audio Asset Picker Modal (Phase 4B) */}
      <ModalDialog
        open={showRefAssetPicker}
        title="音声素材台帳から参照音声を選択"
        onClose={onCloseRefAssetPicker}
        maxWidth={680}
      >
        <div className="col" style={{ gap: 8 }}>
          {loadingRefAssets ? (
            <div className="muted" style={{ padding: 20, textAlign: 'center' }}>
              台帳を読み込み中…
            </div>
          ) : refAssetsList.length === 0 ? (
            <div className="muted" style={{ padding: 20, textAlign: 'center' }}>
              選択可能な音声素材が台帳に登録されていません。「素材ライブラリ」タブから登録できます。
            </div>
          ) : (
            <div style={{ maxHeight: 360, overflow: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>ファイル名 / 内容</th>
                    <th style={{ width: 110 }}>キャラ</th>
                    <th style={{ width: 120 }}>操作</th>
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
                      <td style={{ fontSize: 12 }}>{a.character_name || '未割当'}</td>
                      <td>
                        <button
                          type="button"
                          className="small primary"
                          onClick={() => onSelectRefAsset(a)}
                        >
                          選択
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
