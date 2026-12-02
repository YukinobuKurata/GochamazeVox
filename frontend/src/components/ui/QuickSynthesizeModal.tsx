import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  FolderOpen,
  FolderPlus,
  Mic,
  RefreshCw,
  UserPlus,
  Zap,
} from 'lucide-react';
import { api, mediaUrl } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import type {
  Character,
  DiagnosticsResponse,
  Project,
  QuickGenerationRecord,
} from '../../types/api';
import { splitCharacters } from '../../utils/characters';
import { formatDurationMs, insertRubyTemplate, insertTextAtCursor } from '../../utils/format';
import { EmojiPalettePicker } from './EmojiPalettePicker';
import { ModalDialog } from './ModalDialog';
import { StudioAudioPlayer } from './StudioAudioPlayer';

interface QuickSynthesizeModalProps {
  open: boolean;
  projects: Project[];
  selectedProjectId: string | null;
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  onClose: () => void;
  onPromotedToProject: (projectId: string) => Promise<void>;
  onPromotedToReference: () => Promise<void>;
  onNotify: NotifyFn;
}

export function QuickSynthesizeModal({
  open,
  projects,
  selectedProjectId,
  characters,
  diagnostics,
  onClose,
  onPromotedToProject,
  onPromotedToReference,
  onNotify,
}: QuickSynthesizeModalProps) {
  const { locale, t } = useI18n();
  const { userCharacters, unassignedCharacter } = useMemo(
    () => splitCharacters(characters),
    [characters],
  );

  const [text, setText] = useState('');
  const [caption, setCaption] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [baseModel, setBaseModel] = useState('');
  const [durationMode, setDurationMode] = useState<'auto' | 'speed' | 'seconds'>('auto');
  const [speed, setSpeed] = useState('1.0');
  const [targetSeconds, setTargetSeconds] = useState('');
  const [seed, setSeed] = useState('');
  const [applyDictionary, setApplyDictionary] = useState(true);

  const [running, setRunning] = useState(false);
  const [quickDir, setQuickDir] = useState('');
  const [history, setHistory] = useState<QuickGenerationRecord[]>([]);
  const [latestId, setLatestId] = useState<string | null>(null);

  // Inline promote-to-project state
  const [promoteProjTargetId, setPromoteProjTargetId] = useState<string | null>(null);
  const [promoteProjId, setPromoteProjId] = useState<string>('');
  const [promoteCharId, setPromoteCharId] = useState<string>('');
  const [promoteBusy, setPromoteBusy] = useState(false);

  // Inline promote-to-reference state
  const [promoteRefTargetId, setPromoteRefTargetId] = useState<string | null>(null);
  const [refMode, setRefMode] = useState<'new_char' | 'existing_preset' | 'asset_only'>('new_char');
  const [newCharSlug, setNewCharSlug] = useState('');
  const [newCharName, setNewCharName] = useState('');
  const [targetPresetId, setTargetPresetId] = useState('');

  const textRef = useRef<HTMLTextAreaElement | null>(null);

  const allPresets = useMemo(
    () =>
      userCharacters.flatMap((c) =>
        c.presets.map((p) => ({
          presetId: p.id,
          characterId: c.id,
          label: `${c.name} / ${p.name}`,
        })),
      ),
    [userCharacters],
  );

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.listQuickHistory(30);
      setQuickDir(res.quick_dir);
      setHistory(res.items);
    } catch {
      if (diagnostics?.quick_dir) setQuickDir(diagnostics.quick_dir);
    }
  }, [diagnostics?.quick_dir]);

  useEffect(() => {
    if (!open) return;
    void loadHistory();
    setPromoteProjId((prev) => prev || selectedProjectId || projects[0]?.id || '');
    setTargetPresetId((prev) => prev || allPresets[0]?.presetId || '');
  }, [open, loadHistory, selectedProjectId, projects, allPresets]);

  const handleSynthesize = async () => {
    if (!text.trim()) {
      onNotify(t('modal.quickGen.textRequired'), true);
      return;
    }
    const parsedSeed = seed.trim() !== '' ? Number(seed.trim()) : null;
    if (parsedSeed !== null && (!Number.isInteger(parsedSeed) || parsedSeed < 0)) {
      onNotify(t('modal.quickGen.invalidSeed'), true);
      return;
    }
    setRunning(true);
    try {
      const res = await api.synthesizeQuick({
        text: text.trim(),
        caption: caption.trim() || null,
        base_model: baseModel || null,
        duration_mode: durationMode,
        speed: durationMode === 'speed' ? Number(speed) || 1.0 : 1.0,
        target_seconds:
          durationMode === 'seconds' && targetSeconds.trim() ? Number(targetSeconds) : null,
        apply_dictionary: applyDictionary,
        seed: parsedSeed,
      });
      setQuickDir(res.quick_dir);
      setLatestId(res.record.id);
      setHistory((prev) => [res.record, ...prev.filter((x) => x.id !== res.record.id)]);
      onNotify(
        t('modal.quickGen.generatedToast', {
          duration: formatDurationMs(res.record.duration_ms, locale),
          seed: res.record.used_seed ?? '-',
        }),
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setRunning(false);
    }
  };

  const handleOpenFolder = async (path?: string) => {
    const target = path || quickDir || diagnostics?.quick_dir;
    if (!target) return;
    try {
      await api.openFolder(target);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handlePromoteToProject = async (item: QuickGenerationRecord) => {
    const targetProjectId = promoteProjId || selectedProjectId || projects[0]?.id;
    if (!targetProjectId) {
      onNotify(t('modal.quickGen.noProjectError'), true);
      return;
    }
    setPromoteBusy(true);
    try {
      await api.promoteQuickToProject(item.id, {
        project_id: targetProjectId,
        character_id: promoteCharId || unassignedCharacter?.id || null,
      });
      setPromoteProjTargetId(null);
      await onPromotedToProject(targetProjectId);
      onNotify(t('modal.quickGen.promotedProjectToast'));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setPromoteBusy(false);
    }
  };

  const handlePromoteToReference = async (item: QuickGenerationRecord) => {
    if (refMode === 'new_char' && (!newCharSlug.trim() || !newCharName.trim())) {
      onNotify(t('presets.toast.charRequired'), true);
      return;
    }
    if (refMode === 'existing_preset' && !targetPresetId) {
      onNotify(t('modal.quickGen.selectPresetError'), true);
      return;
    }
    setPromoteBusy(true);
    try {
      const selectedPresetObj = allPresets.find((p) => p.presetId === targetPresetId);
      const res = await api.promoteQuickToReference(item.id, {
        character_id: refMode === 'existing_preset' ? (selectedPresetObj?.characterId ?? null) : null,
        apply_to_preset_id: refMode === 'existing_preset' ? targetPresetId : null,
        new_character_slug: refMode === 'new_char' ? newCharSlug.trim() : null,
        new_character_name: refMode === 'new_char' ? newCharName.trim() : null,
      });
      setPromoteRefTargetId(null);
      setNewCharSlug('');
      setNewCharName('');
      await onPromotedToReference();
      if (res.created_character) {
        onNotify(
          t('modal.quickGen.promotedNewCharToast', { name: res.created_character.name }),
        );
      } else if (res.updated_preset) {
        onNotify(
          t('modal.quickGen.promotedPresetToast', { preset: res.updated_preset.name }),
        );
      } else {
        onNotify(
          t('modal.quickGen.promotedAssetToast', { filename: res.asset.filename }),
        );
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setPromoteBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('modal.quickGen.title')}
      onClose={onClose}
      maxWidth={760}
      footer={
        <>
          <div
            className="row"
            style={{ marginRight: 'auto', minWidth: 0, flex: 1, gap: 6, overflow: 'hidden' }}
          >
            <span
              className="mono muted"
              style={{
                fontSize: 11,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
              title={quickDir || diagnostics?.quick_dir || ''}
            >
              {quickDir || diagnostics?.quick_dir || 'user-data/outputs/quick'}
            </span>
            <button
              type="button"
              className="small"
              style={{ flexShrink: 0 }}
              onClick={() => void handleOpenFolder()}
            >
              <FolderOpen size={12} /> {t('modal.quickGen.openOutputFolder')}
            </button>
          </div>
          <button type="button" onClick={onClose}>
            {t('common.close')}
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        <div className="muted" style={{ fontSize: 12 }}>
          {t('modal.quickGen.subtitle')}
        </div>

        {/* Input Card */}
        <div className="card" style={{ display: 'grid', gap: 8 }}>
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <span className="form-label">{t('modal.quickGen.textLabel')}</span>
            <div className="row" style={{ gap: 4 }}>
              <button
                type="button"
                className="small"
                onClick={() => insertRubyTemplate(textRef.current, text, setText)}
              >
                {t('workspace.ruby.insertButton')}
              </button>
              <EmojiPalettePicker
                emojis={diagnostics?.style_emojis}
                align="right"
                onInsert={(emoji) => insertTextAtCursor(textRef.current, text, emoji, setText)}
              />
            </div>
          </div>
          <textarea
            ref={textRef}
            autoFocus
            rows={2}
            style={{ width: '100%' }}
            placeholder={t('modal.quickGen.textPlaceholder')}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                e.preventDefault();
                void handleSynthesize();
              }
            }}
          />

          <div className="form-grid">
            <span className="form-label">{t('modal.quickGen.captionLabel')}</span>
            <input
              type="text"
              placeholder={t('modal.quickGen.captionPlaceholder')}
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
            />
          </div>

          <div className="row" style={{ justifyContent: 'space-between' }}>
            <button
              type="button"
              className="small ghost"
              onClick={() => setShowAdvanced((v) => !v)}
            >
              {showAdvanced ? <ChevronUp size={12} /> : <ChevronDown size={12} />}{' '}
              {t('modal.quickGen.advancedToggle')}
            </button>
            <button
              type="button"
              className="primary"
              disabled={running || !text.trim()}
              onClick={() => void handleSynthesize()}
            >
              <Zap size={13} />{' '}
              {running ? t('modal.quickGen.running') : t('modal.quickGen.generateBtn')}
            </button>
          </div>

          {showAdvanced && (
            <div
              className="form-grid"
              style={{ paddingTop: 8, borderTop: '1px solid var(--border)' }}
            >
              <span className="form-label">{t('modal.quickGen.modelLabel')}</span>
              <select value={baseModel} onChange={(e) => setBaseModel(e.target.value)}>
                <option value="">{t('modal.quickGen.modelDefault')}</option>
                {(diagnostics?.known_models ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label} ({m.id})
                  </option>
                ))}
              </select>

              <span className="form-label">{t('modal.quickGen.durationLabel')}</span>
              <div className="row-wrap">
                <select
                  value={durationMode}
                  onChange={(e) =>
                    setDurationMode(e.target.value as 'auto' | 'speed' | 'seconds')
                  }
                >
                  <option value="auto">{t('modal.quickGen.durationAuto')}</option>
                  <option value="speed">{t('modal.quickGen.durationSpeed')}</option>
                  <option value="seconds">{t('modal.quickGen.durationSeconds')}</option>
                </select>
                {durationMode === 'speed' && (
                  <input
                    type="number"
                    step="0.05"
                    min="0.5"
                    max="2.0"
                    style={{ width: 90 }}
                    value={speed}
                    onChange={(e) => setSpeed(e.target.value)}
                  />
                )}
                {durationMode === 'seconds' && (
                  <input
                    type="number"
                    step="0.1"
                    min="0.5"
                    max="25"
                    style={{ width: 90 }}
                    placeholder="3.5"
                    value={targetSeconds}
                    onChange={(e) => setTargetSeconds(e.target.value)}
                  />
                )}
              </div>

              <span className="form-label">Seed</span>
              <input
                type="text"
                className="mono"
                style={{ width: 180 }}
                placeholder={t('modal.quickGen.seedPlaceholder')}
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
              />

              <span className="form-label">{t('workspace.settings.userDictLabel')}</span>
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={applyDictionary}
                  onChange={(e) => setApplyDictionary(e.target.checked)}
                />
                <span style={{ fontSize: 12 }}>{t('modal.quickGen.applyDictLabel')}</span>
              </label>
            </div>
          )}
        </div>

        {/* History list */}
        <div>
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
            <strong style={{ fontSize: 12.5 }}>
              {t('modal.quickGen.historyTitle', { count: history.length })}
            </strong>
          </div>
          {history.length === 0 ? (
            <div className="card-subtle muted" style={{ padding: 16, textAlign: 'center', fontSize: 12 }}>
              {t('modal.quickGen.historyEmpty')}
            </div>
          ) : (
            <div style={{ display: 'grid', gap: 8, maxHeight: 340, overflowY: 'auto', paddingRight: 2 }}>
              {history.map((item) => {
                const isProjOpen = promoteProjTargetId === item.id;
                const isRefOpen = promoteRefTargetId === item.id;
                return (
                  <div key={item.id} className="card" style={{ display: 'grid', gap: 6 }}>
                    <div className="row" style={{ justifyContent: 'space-between', gap: 8 }}>
                      <div style={{ fontWeight: 600, fontSize: 12.5, minWidth: 0, flex: 1 }}>
                        {item.text}
                      </div>
                      <span className="mono muted" style={{ fontSize: 11, flexShrink: 0 }}>
                        {formatDurationMs(item.duration_ms, locale)} / Seed:{' '}
                        {item.used_seed ?? '-'}
                      </span>
                    </div>
                    {item.caption && (
                      <div className="muted" style={{ fontSize: 11 }}>
                        Caption: {item.caption}
                      </div>
                    )}
                    {item.file_exists ? (
                      <StudioAudioPlayer
                        src={mediaUrl(item.file_path)}
                        compact
                        autoPlay={latestId === item.id}
                      />
                    ) : (
                      <div className="muted" style={{ fontSize: 11 }}>
                        {t('modal.quickGen.fileMissing')}
                      </div>
                    )}

                    <div className="row-wrap" style={{ gap: 4 }}>
                      <button
                        type="button"
                        className="small"
                        disabled={!item.file_exists}
                        onClick={() => void handleOpenFolder(item.file_path)}
                      >
                        <FolderOpen size={11} /> {t('modal.quickGen.revealFile')}
                      </button>
                      <button
                        type="button"
                        className="small"
                        onClick={() => {
                          setText(item.text);
                          setCaption(item.caption ?? '');
                          if (item.used_seed != null) setSeed(String(item.used_seed));
                          setShowAdvanced(true);
                        }}
                      >
                        <RefreshCw size={11} /> {t('modal.quickGen.reuseParams')}
                      </button>
                      <button
                        type="button"
                        className="small"
                        disabled={!item.file_exists || projects.length === 0}
                        onClick={() => {
                          setPromoteRefTargetId(null);
                          setPromoteProjTargetId(isProjOpen ? null : item.id);
                        }}
                      >
                        <FolderPlus size={11} /> {t('modal.quickGen.promoteProjectBtn')}
                      </button>
                      <button
                        type="button"
                        className="small"
                        disabled={!item.file_exists}
                        onClick={() => {
                          setPromoteProjTargetId(null);
                          setPromoteRefTargetId(isRefOpen ? null : item.id);
                        }}
                      >
                        <UserPlus size={11} /> {t('modal.quickGen.promoteRefBtn')}
                      </button>
                    </div>

                    {isProjOpen && (
                      <div
                        className="card-subtle"
                        style={{ padding: 8, display: 'grid', gap: 6, marginTop: 2 }}
                      >
                        <div className="row-wrap" style={{ gap: 6 }}>
                          <select
                            value={promoteProjId || selectedProjectId || projects[0]?.id || ''}
                            onChange={(e) => setPromoteProjId(e.target.value)}
                          >
                            {projects.map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.name}
                              </option>
                            ))}
                          </select>
                          <select
                            value={promoteCharId}
                            onChange={(e) => setPromoteCharId(e.target.value)}
                          >
                            <option value="">{t('common.unassignedCharacter')}</option>
                            {userCharacters.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.name}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            className="small primary"
                            disabled={promoteBusy}
                            onClick={() => void handlePromoteToProject(item)}
                          >
                            <Mic size={11} /> {t('modal.quickGen.promoteConfirm')}
                          </button>
                        </div>
                      </div>
                    )}

                    {isRefOpen && (
                      <div
                        className="card-subtle"
                        style={{ padding: 8, display: 'grid', gap: 6, marginTop: 2 }}
                      >
                        <div className="row-wrap" style={{ gap: 8 }}>
                          <label className="row" style={{ cursor: 'pointer', fontSize: 11.5 }}>
                            <input
                              type="radio"
                              name={`refmode-${item.id}`}
                              checked={refMode === 'new_char'}
                              onChange={() => setRefMode('new_char')}
                            />
                            {t('modal.quickGen.refModeNewChar')}
                          </label>
                          <label className="row" style={{ cursor: 'pointer', fontSize: 11.5 }}>
                            <input
                              type="radio"
                              name={`refmode-${item.id}`}
                              checked={refMode === 'existing_preset'}
                              disabled={allPresets.length === 0}
                              onChange={() => setRefMode('existing_preset')}
                            />
                            {t('modal.quickGen.refModeExistingPreset')}
                          </label>
                          <label className="row" style={{ cursor: 'pointer', fontSize: 11.5 }}>
                            <input
                              type="radio"
                              name={`refmode-${item.id}`}
                              checked={refMode === 'asset_only'}
                              onChange={() => setRefMode('asset_only')}
                            />
                            {t('modal.quickGen.refModeAssetOnly')}
                          </label>
                        </div>
                        {refMode === 'new_char' && (
                          <div className="row-wrap" style={{ gap: 6 }}>
                            <input
                              type="text"
                              className="mono"
                              style={{ width: 140 }}
                              placeholder={t('presets.modal.newChar.slugPlaceholder')}
                              value={newCharSlug}
                              onChange={(e) => setNewCharSlug(e.target.value)}
                            />
                            <input
                              type="text"
                              style={{ width: 160 }}
                              placeholder={t('presets.modal.newChar.namePlaceholder')}
                              value={newCharName}
                              onChange={(e) => setNewCharName(e.target.value)}
                            />
                          </div>
                        )}
                        {refMode === 'existing_preset' && (
                          <select
                            value={targetPresetId}
                            onChange={(e) => setTargetPresetId(e.target.value)}
                          >
                            {allPresets.map((p) => (
                              <option key={p.presetId} value={p.presetId}>
                                {p.label}
                              </option>
                            ))}
                          </select>
                        )}
                        <div>
                          <button
                            type="button"
                            className="small primary"
                            disabled={promoteBusy}
                            onClick={() => void handlePromoteToReference(item)}
                          >
                            <UserPlus size={11} /> {t('modal.quickGen.promoteRefConfirm')}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </ModalDialog>
  );
}
