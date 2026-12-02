import { useEffect, useRef, useState, type ChangeEvent, type CSSProperties } from 'react';
import { Plus, Upload } from 'lucide-react';
import { api } from '../api/client';
import { usePresetSelection } from '../hooks/usePresetSelection';
import { useResizableBench } from '../hooks/useResizableBench';
import type {
  AudioAsset,
  Character,
  CharacterPreset,
  DiagnosticsResponse,
  DictionaryInfo,
} from '../types/api';
import {
  buildTimestampedExportFilename,
  downloadJsonFile,
  sanitizeExportFilename,
} from '../utils/format';
import { CharacterSidebar } from './presets/CharacterSidebar';
import type { FallbackPickerState } from './presets/PresetAssetCards';
import { PresetAuditionBench } from './presets/PresetAuditionBench';
import { PresetFormBody } from './presets/PresetFormBody';
import { PresetModals } from './presets/PresetModals';
import { PresetToolbar } from './presets/PresetToolbar';

interface PresetsViewProps {
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  onRefreshCharacters: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean, action?: { label: string; onClick: () => void }) => void;
}

export function PresetsView({
  characters,
  diagnostics,
  onRefreshCharacters,
  onNotify,
}: PresetsViewProps) {
  const {
    setSelectedCharId,
    selectedChar,
    setSelectedPresetId,
    selectedPreset,
    selectPresetForChar,
    selectCharacter,
  } = usePresetSelection(characters);

  const bench = useResizableBench();
  const presetImportInputRef = useRef<HTMLInputElement | null>(null);

  const [showNewCharModal, setShowNewCharModal] = useState(false);
  const [newSlug, setNewSlug] = useState('');
  const [newName, setNewName] = useState('');
  const [showNewPresetModal, setShowNewPresetModal] = useState(false);
  const [newPresetName, setNewPresetName] = useState('');
  const [showDeletePresetModal, setShowDeletePresetModal] = useState(false);
  const [availableDictionaries, setAvailableDictionaries] = useState<DictionaryInfo[]>([]);

  const [form, setForm] = useState<Partial<CharacterPreset>>({});
  const [pickingField, setPickingField] = useState<string | null>(null);
  const [showRefAssetPicker, setShowRefAssetPicker] = useState(false);
  const [refAssetsList, setRefAssetsList] = useState<AudioAsset[]>([]);
  const [loadingRefAssets, setLoadingRefAssets] = useState(false);
  const [fallbackPicker, setFallbackPicker] = useState<FallbackPickerState | null>(null);

  const [previewText, setPreviewText] = useState(
    'こんにちは。今日は|能舞台《のうぶたい》の構造について解説するよ。',
  );
  const [previewAudioPath, setPreviewAudioPath] = useState<string | null>(null);
  const [previewRunning, setPreviewRunning] = useState(false);
  const [previewMeta, setPreviewMeta] = useState<string>('');

  useEffect(() => {
    void api
      .listDictionaries()
      .then((list) => setAvailableDictionaries(list))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (selectedPreset) {
      setSelectedPresetId(selectedPreset.id);
      setForm({ ...selectedPreset });
    } else {
      setSelectedPresetId(null);
      setForm({});
    }
  }, [selectedPreset?.id, selectedPreset?.version]);

  const handleBootstrapLocal = async () => {
    try {
      const res = await api.bootstrapLocalDefaults();
      await onRefreshCharacters();
      onNotify(
        `ローカル既存資産を初期登録しました（新規: ${res.created.join(', ') || 'なし'} / 既存スキップ: ${res.skipped.join(', ') || 'なし'}）。`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleCreateCharacter = async () => {
    if (!newSlug.trim() || !newName.trim()) {
      onNotify('キャラクターID（英数字）と表示名を入力してください。', true);
      return;
    }
    try {
      const created = await api.createCharacter({ slug: newSlug.trim(), name: newName.trim() });
      await onRefreshCharacters();
      setSelectedCharId(created.id);
      setShowNewCharModal(false);
      setNewSlug('');
      setNewName('');
      onNotify(`キャラクター「${created.name}」を登録しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleCreatePreset = async () => {
    if (!selectedChar || !newPresetName.trim()) {
      onNotify('プリセット名を入力してください。', true);
      return;
    }
    try {
      const created = await api.createPreset(selectedChar.id, {
        name: newPresetName.trim(),
        is_default: selectedChar.presets.length === 0,
      });
      await onRefreshCharacters();
      selectPresetForChar(selectedChar.id, created.id);
      setNewPresetName('');
      setShowNewPresetModal(false);
      onNotify(`プリセット「${created.name}」を作成しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleConfirmDeletePreset = async () => {
    if (!selectedPreset) return;
    const deletedName = selectedPreset.name;
    try {
      await api.deletePreset(selectedPreset.id);
      setShowDeletePresetModal(false);
      if (selectedChar) {
        selectPresetForChar(selectedChar.id, null);
      } else {
        setSelectedPresetId(null);
      }
      await onRefreshCharacters();
      onNotify(`プリセット「${deletedName}」を削除しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const saveOrDownloadJson = async (
    filename: string,
    data: Record<string, unknown>,
    dialogTitle: string,
    savedMessage: (savedPath: string | null) => string,
    downloadedMessage: string,
  ) => {
    try {
      const res = await api.saveJsonDialog('presets', filename, data, dialogTitle);
      if (res.cancelled) return;
      onNotify(
        savedMessage(res.saved_path),
        false,
        res.saved_path
          ? {
              label: 'フォルダを開く',
              onClick: () => {
                void api.openFolder(res.saved_path!).catch((err) => {
                  onNotify(err instanceof Error ? err.message : String(err), true);
                });
              },
            }
          : undefined,
      );
    } catch {
      downloadJsonFile(data, filename);
      onNotify(downloadedMessage);
    }
  };

  const handleExportSinglePreset = async () => {
    if (!selectedChar || !selectedPreset) return;
    try {
      const data = await api.exportPreset(selectedPreset.id);
      const fname = buildTimestampedExportFilename(
        `${sanitizeExportFilename(selectedChar.slug)}_${sanitizeExportFilename(selectedPreset.name)}`,
        '.irodori-presets.json',
        'preset',
      );
      await saveOrDownloadJson(
        fname,
        data,
        'プリセット JSON を保存',
        (savedPath) => `プリセット「${selectedPreset.name}」を保存しました（${savedPath}）。`,
        `プリセット「${selectedPreset.name}」をエクスポートしました（${fname}）。`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleExportAllPresets = async () => {
    if (!selectedChar) return;
    try {
      const data = await api.exportCharacterPresets(selectedChar.id);
      const fname = buildTimestampedExportFilename(
        `${sanitizeExportFilename(selectedChar.slug)}_all-presets`,
        '.irodori-presets.json',
        'all-presets',
      );
      await saveOrDownloadJson(
        fname,
        data,
        '全プリセット JSON を保存',
        (savedPath) =>
          `${selectedChar.name} の全プリセット（${selectedChar.presets.length}件）を保存しました（${savedPath}）。`,
        `${selectedChar.name} の全プリセット（${selectedChar.presets.length}件）をエクスポートしました（${fname}）。`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const applyImportedPresetsPayload = async (parsed: Record<string, unknown>) => {
    if (!selectedChar) return;
    const res = await api.importCharacterPresets(selectedChar.id, parsed);
    await onRefreshCharacters();
    if (res.imported[0]) {
      selectPresetForChar(selectedChar.id, res.imported[0].id);
    }
    onNotify(
      `${selectedChar.name} へ ${res.count} 件のプリセットをインポートしました（${res.imported.map((p) => p.name).join(', ')}）。`,
    );
  };

  const handleOpenImportPresetDialog = async () => {
    if (!selectedChar) return;
    try {
      const res = await api.openJsonDialog('presets', 'インポートするプリセット JSON を選択');
      if (res.cancelled || !res.payload) return;
      await applyImportedPresetsPayload(res.payload);
    } catch {
      presetImportInputRef.current?.click();
    }
  };

  const handlePresetFilePicked = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !selectedChar) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as Record<string, unknown>;
      await applyImportedPresetsPayload(parsed);
    } catch (err) {
      onNotify(
        `プリセットインポートエラー: ${err instanceof Error ? err.message : String(err)}`,
        true,
      );
    }
  };

  const handleNativePick = async (
    field: 'ref_audio' | 'speaker_inversion' | 'lora' | 'thumbnail',
  ) => {
    setPickingField(field);
    try {
      let kind: 'audio' | 'audio_multi' | 'speaker_inversion' | 'lora' | 'image';
      let initialDir: string | null = null;
      let title: string;

      if (field === 'ref_audio') {
        kind = form.speaker_mode === 'ref_wavs' ? 'audio_multi' : 'audio';
        initialDir = (form.ref_audio_paths ?? [])[0] ?? null;
        title =
          kind === 'audio_multi' ? '参照音声ファイル（複数可）を選択' : '参照音声ファイルを選択';
      } else if (field === 'speaker_inversion') {
        kind = 'speaker_inversion';
        initialDir = form.speaker_inversion_path ?? null;
        title = 'Speaker Inversion (.speaker.safetensors) を選択';
      } else if (field === 'lora') {
        kind = 'lora';
        initialDir = form.lora_adapter_path ?? null;
        title = 'PEFT LoRA アダプターフォルダを選択';
      } else {
        kind = 'image';
        initialDir = selectedChar?.thumbnail_path ?? null;
        title = 'キャラクターサムネイル画像を選択';
      }

      const res = await api.nativePick(kind, initialDir, title);
      if (res.cancelled || res.paths.length === 0) return;

      if (field === 'ref_audio') {
        setForm((f) => ({ ...f, ref_audio_paths: res.paths }));
      } else if (field === 'speaker_inversion') {
        setForm((f) => ({ ...f, speaker_inversion_path: res.paths[0] }));
      } else if (field === 'lora') {
        setForm((f) => ({ ...f, lora_adapter_path: res.paths[0] }));
      } else if (field === 'thumbnail' && selectedChar) {
        await api.updateCharacter(selectedChar.id, { thumbnail_path: res.paths[0] });
        await onRefreshCharacters();
        onNotify('キャラクターサムネイルを更新しました。');
      }
    } catch (err) {
      onNotify(
        `エクスプローラー起動エラー: ${err instanceof Error ? err.message : String(err)}（右のアプリ内ブラウザも利用できます）`,
        true,
      );
    } finally {
      setPickingField(null);
    }
  };

  const handleSavePreset = async () => {
    if (!selectedPreset) return;
    try {
      await api.updatePreset(selectedPreset.id, {
        name: form.name,
        is_default: form.is_default,
        base_model: form.base_model,
        model_precision: form.model_precision,
        speaker_mode: form.speaker_mode,
        ref_audio_paths: form.ref_audio_paths ?? [],
        speaker_inversion_path: form.speaker_inversion_path || null,
        lora_adapter_path: form.lora_adapter_path || null,
        lora_enabled: form.lora_enabled !== false,
        base_caption: form.base_caption ?? '',
        duration_mode: form.duration_mode ?? 'auto',
        default_speed: Number(form.default_speed ?? 1.0),
        target_seconds:
          form.duration_mode === 'seconds' && form.target_seconds != null
            ? Number(form.target_seconds)
            : null,
        seed_mode: form.seed_mode ?? 'random',
        fixed_seed: form.fixed_seed ?? null,
        inference_params: form.inference_params ?? {},
        dictionary_ids: form.dictionary_ids ?? [],
        notes: form.notes ?? '',
      });
      await onRefreshCharacters();
      onNotify('プリセット設定を保存しました（過去Takeの生成条件には影響しません）。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleRunPreview = async () => {
    if (!selectedPreset || !previewText.trim()) return;
    setPreviewRunning(true);
    try {
      await handleSavePreset();
      const res = await api.previewSynthesize({
        text: previewText.trim(),
        preset_id: selectedPreset.id,
        apply_dictionary: true,
      });
      setPreviewAudioPath(res.file_path);
      setPreviewMeta(
        `${(res.duration_ms / 1000).toFixed(2)}秒 / seed=${res.used_seed} / 処理 ${res.elapsed_sec}s${res.is_mock ? ' [MOCK]' : ''}`,
      );
      onNotify('試し読み音声を生成しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setPreviewRunning(false);
    }
  };

  const handleOpenRefAssetPicker = () => {
    setShowRefAssetPicker(true);
    setLoadingRefAssets(true);
    void api
      .listAudioAssets({})
      .then((list) => setRefAssetsList(list.filter((a) => a.file_exists)))
      .catch((err) => onNotify(err instanceof Error ? err.message : String(err), true))
      .finally(() => setLoadingRefAssets(false));
  };

  return (
    <div className="presets-shell">
      <input
        ref={presetImportInputRef}
        type="file"
        accept=".json,application/json"
        className="visually-hidden"
        onChange={(e) => void handlePresetFilePicked(e)}
      />

      <CharacterSidebar
        characters={characters}
        selectedChar={selectedChar}
        diagnostics={diagnostics}
        onSelectCharacter={selectCharacter}
        onOpenNewCharModal={() => setShowNewCharModal(true)}
        onBootstrapLocal={handleBootstrapLocal}
        onRefreshCharacters={onRefreshCharacters}
        onNotify={onNotify}
      />

      <div
        className={`presets-main-split ${bench.isStackedLayout ? 'stacked' : 'side-by-side'} ${bench.previewCollapsed ? 'preview-collapsed' : ''}`}
        style={
          {
            '--presets-preview-height': `${bench.previewHeight}px`,
            '--presets-preview-width': `${bench.previewWidth}px`,
          } as CSSProperties
        }
      >
        {/* Column 2: Preset Settings */}
        <div className="pane">
          {!selectedChar ? (
            <div className="scroll-area">
              <div className="card-subtle muted" style={{ padding: 24, textAlign: 'center' }}>
                キャラクターを選択するか、左上の「追加」または「ローカル既定資産を初期登録」を実行してください。
              </div>
            </div>
          ) : (
            <>
              <PresetToolbar
                selectedChar={selectedChar}
                selectedPreset={selectedPreset}
                pickingField={pickingField}
                onPickThumbnail={() => void handleNativePick('thumbnail')}
                onSelectPreset={(presetId) => selectPresetForChar(selectedChar.id, presetId)}
                onOpenNewPresetModal={() => {
                  setNewPresetName('');
                  setShowNewPresetModal(true);
                }}
                onDuplicatePreset={async () => {
                  if (!selectedPreset) return;
                  const dup = await api.duplicatePreset(selectedPreset.id);
                  await onRefreshCharacters();
                  selectPresetForChar(selectedChar.id, dup.id);
                  onNotify(`プリセットを複製しました: ${dup.name}`);
                }}
                onOpenDeletePresetModal={() => setShowDeletePresetModal(true)}
                onExportSinglePreset={handleExportSinglePreset}
                onExportAllPresets={handleExportAllPresets}
                onOpenImportPresetDialog={handleOpenImportPresetDialog}
                onSavePreset={handleSavePreset}
              />

              {!selectedPreset ? (
                <div className="scroll-area">
                  <div className="card-subtle" style={{ padding: 24, textAlign: 'center' }}>
                    <div className="muted" style={{ marginBottom: 12 }}>
                      「{selectedChar.name}」にはまだプリセットがありません。
                    </div>
                    <div className="row" style={{ justifyContent: 'center' }}>
                      <button
                        type="button"
                        className="primary"
                        onClick={() => {
                          setNewPresetName('標準プリセット');
                          setShowNewPresetModal(true);
                        }}
                      >
                        <Plus size={13} /> 新しいプリセットを作成
                      </button>
                      <button
                        type="button"
                        onClick={() => presetImportInputRef.current?.click()}
                      >
                        <Upload size={13} /> JSON からインポート
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <PresetFormBody
                  selectedPreset={selectedPreset}
                  form={form}
                  setForm={setForm}
                  diagnostics={diagnostics}
                  availableDictionaries={availableDictionaries}
                  pickingField={pickingField}
                  onNativePick={handleNativePick}
                  onOpenRefAssetPicker={handleOpenRefAssetPicker}
                  onOpenFallbackPicker={setFallbackPicker}
                />
              )}
            </>
          )}
        </div>

        <div
          className={`${bench.isStackedLayout ? 'split-resizer-row' : 'split-resizer'} ${bench.resizingPreview ? 'dragging' : ''}`}
          role="separator"
          aria-orientation={bench.isStackedLayout ? 'horizontal' : 'vertical'}
          aria-label="試し読み＆参照比較ベンチのサイズを調整"
          title={
            bench.isStackedLayout
              ? '上下にドラッグして試し読みベンチの高さを調整'
              : '左右にドラッグして試し読みベンチの幅を調整'
          }
          onPointerDown={bench.startPreviewResize}
        />

        <PresetAuditionBench
          selectedChar={selectedChar}
          selectedPreset={selectedPreset}
          refAudioPaths={form.ref_audio_paths ?? []}
          diagnostics={diagnostics}
          previewCollapsed={bench.previewCollapsed}
          onToggleCollapse={() => bench.setPreviewCollapsed((c) => !c)}
          previewText={previewText}
          onPreviewTextChange={setPreviewText}
          previewRunning={previewRunning}
          previewAudioPath={previewAudioPath}
          previewMeta={previewMeta}
          onRunPreview={handleRunPreview}
        />
      </div>

      <PresetModals
        selectedChar={selectedChar}
        selectedPreset={selectedPreset}
        showNewCharModal={showNewCharModal}
        newSlug={newSlug}
        newName={newName}
        onChangeNewSlug={setNewSlug}
        onChangeNewName={setNewName}
        onCloseNewCharModal={() => setShowNewCharModal(false)}
        onCreateCharacter={handleCreateCharacter}
        showNewPresetModal={showNewPresetModal}
        newPresetName={newPresetName}
        onChangeNewPresetName={setNewPresetName}
        onCloseNewPresetModal={() => setShowNewPresetModal(false)}
        onCreatePreset={handleCreatePreset}
        showDeletePresetModal={showDeletePresetModal}
        onCloseDeletePresetModal={() => setShowDeletePresetModal(false)}
        onConfirmDeletePreset={handleConfirmDeletePreset}
        showRefAssetPicker={showRefAssetPicker}
        loadingRefAssets={loadingRefAssets}
        refAssetsList={refAssetsList}
        onCloseRefAssetPicker={() => setShowRefAssetPicker(false)}
        onSelectRefAsset={(a) => {
          setForm((f) => {
            const prev = f.ref_audio_paths ?? [];
            const next =
              f.speaker_mode === 'ref_wavs'
                ? prev.includes(a.file_path)
                  ? prev
                  : [...prev, a.file_path]
                : [a.file_path];
            return { ...f, ref_audio_paths: next };
          });
          setShowRefAssetPicker(false);
          onNotify(`参照音声に「${a.filename}」をセットしました（「保存」で確定）。`);
        }}
        fallbackPicker={fallbackPicker}
        onCloseFallbackPicker={() => setFallbackPicker(null)}
        onSelectFallbackPath={async (pickedPath) => {
          if (!fallbackPicker) return;
          if (fallbackPicker.field === 'ref_audio') {
            setForm((f) => ({ ...f, ref_audio_paths: [pickedPath] }));
          } else if (fallbackPicker.field === 'speaker_inversion') {
            setForm((f) => ({ ...f, speaker_inversion_path: pickedPath }));
          } else if (fallbackPicker.field === 'lora') {
            setForm((f) => ({ ...f, lora_adapter_path: pickedPath }));
          } else if (fallbackPicker.field === 'thumbnail' && selectedChar) {
            await api.updateCharacter(selectedChar.id, { thumbnail_path: pickedPath });
            await onRefreshCharacters();
            onNotify('キャラクターサムネイルを更新しました。');
          }
          setFallbackPicker(null);
        }}
      />
    </div>
  );
}
