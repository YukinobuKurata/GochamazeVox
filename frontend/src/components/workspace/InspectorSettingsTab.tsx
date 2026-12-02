import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import type { NotifyFn } from '../../hooks/useToast';
import type { useWorkspaceInspector } from '../../hooks/useWorkspaceInspector';
import { useI18n } from '../../i18n';
import type {
  Character,
  DiagnosticsResponse,
  Dialogue,
  EffectiveConfig,
  ReadingOverrideRecord,
} from '../../types/api';
import { isSystemCharacter } from '../../utils/characters';
import { insertRubyTemplate, insertTextAtCursor, speedToDurationScale } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';
import { EffectivePreviewPanel } from './EffectivePreviewPanel';
import type { FlatRow } from './types';

interface InspectorSettingsTabProps {
  selectedProjectId: string | null;
  activeRow: FlatRow;
  activeChar: Character | null;
  activeRowRubyPairsCount: number;
  dialogues: Dialogue[];
  dialogueOrderMap: Map<string, number>;
  availableCategories: string[];
  categoryCounts: Map<string, number>;
  diagnostics: DiagnosticsResponse | null;
  effective: EffectiveConfig | null;
  readingOverrides: ReadingOverrideRecord[];
  skipLoraOnce: boolean;
  inspector: ReturnType<typeof useWorkspaceInspector>;
  onNormalizeDialogueIds: () => Promise<void>;
  onEnqueueSelected: (ids?: string[], opts?: { useLora?: boolean; numCandidates?: number }) => Promise<void>;
  onOpenStalenessModal: () => void;
  onOpenReadingModal: () => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function InspectorSettingsTab({
  selectedProjectId,
  activeRow,
  activeChar,
  activeRowRubyPairsCount,
  dialogues,
  dialogueOrderMap,
  availableCategories,
  categoryCounts,
  diagnostics,
  effective,
  readingOverrides,
  skipLoraOnce,
  inspector,
  onNormalizeDialogueIds,
  onEnqueueSelected,
  onOpenStalenessModal,
  onOpenReadingModal,
  loadDialogues,
  loadInspector,
  onNotify,
}: InspectorSettingsTabProps) {
  const { t } = useI18n();
  const [categoryComboOpen, setCategoryComboOpen] = useState(false);
  const categoryComboRef = useRef<HTMLDivElement | null>(null);
  const editTextRef = useRef<HTMLTextAreaElement | null>(null);
  const editTtsTextRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!categoryComboOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (categoryComboRef.current && !categoryComboRef.current.contains(e.target as Node)) {
        setCategoryComboOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setCategoryComboOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [categoryComboOpen]);

  const numericEditSpeed = Number(inspector.editSpeed) || 1.0;
  const speedSliderStyle = {
    '--attr-min': 0.6,
    '--attr-max': 1.6,
    '--control-value': Math.min(1.6, Math.max(0.6, numericEditSpeed)),
  } as CSSProperties;

  return (
    <>
      <div className="card">
        <div className="form-grid">
          <span className="form-label">{t('workspace.settings.scriptIdLabel')}</span>
          <div className="row-wrap" style={{ gap: 6 }}>
            <input
              type="text"
              className="mono"
              style={{ width: 120 }}
              value={inspector.editExternalId}
              onChange={(e) => {
                inspector.setEditExternalId(e.target.value);
                inspector.markDirty();
              }}
            />
            <span className="muted" style={{ fontSize: 11 }}>
              {t('workspace.settings.currentOrder', {
                order: dialogueOrderMap.get(activeRow.dialogue.id) ?? 1,
              })}
            </span>
            {dialogues.some(
              (d) =>
                /^\d+$/.test((d.external_id ?? '').trim()) &&
                (d.external_id ?? '').trim().length < 4,
            ) && (
              <button
                type="button"
                className="small"
                title={t('workspace.settings.normalizeIdsTitle')}
                onClick={() => void onNormalizeDialogueIds()}
              >
                {t('workspace.settings.normalizeIdsButton')}
              </button>
            )}
          </div>

          <span className="form-label">{t('workspace.field.category')}</span>
          <div className="category-combo" ref={categoryComboRef}>
            <div className="category-combo-input-wrap">
              <input
                type="text"
                aria-label={t('workspace.settings.categoryAria')}
                placeholder={t('workspace.settings.categoryPlaceholder')}
                style={{ width: '100%', paddingRight: 26 }}
                value={inspector.editCategory}
                onFocus={() => setCategoryComboOpen(true)}
                onClick={() => setCategoryComboOpen(true)}
                onChange={(e) => {
                  inspector.setEditCategory(e.target.value);
                  inspector.markDirty();
                  setCategoryComboOpen(true);
                }}
              />
              <button
                type="button"
                className="category-combo-toggle"
                aria-label={t('workspace.settings.categoryToggleAria')}
                aria-expanded={categoryComboOpen}
                tabIndex={-1}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => setCategoryComboOpen((o) => !o)}
              >
                <ChevronDown size={13} />
              </button>
            </div>
            {categoryComboOpen &&
              (availableCategories.length > 0 || inspector.editCategory.trim() !== '') && (
                <div
                  className="category-combo-menu"
                  role="listbox"
                  aria-label={t('workspace.settings.categoryMenuAria')}
                >
                  {availableCategories.map((cat) => {
                    const isCurrent = inspector.editCategory.trim() === cat;
                    return (
                      <button
                        key={cat}
                        type="button"
                        role="option"
                        aria-selected={isCurrent}
                        className={`category-combo-option ${isCurrent ? 'selected' : ''}`}
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => {
                          if (inspector.editCategory !== cat) {
                            inspector.setEditCategory(cat);
                            inspector.markDirty();
                          }
                          setCategoryComboOpen(false);
                        }}
                      >
                        <span className="row" style={{ gap: 6, minWidth: 0 }}>
                          <span style={{ width: 12, display: 'inline-flex' }}>
                            {isCurrent ? <Check size={12} /> : null}
                          </span>
                          <span className="truncate">{cat}</span>
                        </span>
                        <span className="muted" style={{ fontSize: 10.5 }}>
                          {t('workspace.countItemsCompact', {
                            count: categoryCounts.get(cat) ?? 0,
                          })}
                        </span>
                      </button>
                    );
                  })}
                  {inspector.editCategory.trim() !== '' && (
                    <button
                      type="button"
                      role="option"
                      aria-selected={false}
                      className="category-combo-option category-combo-clear"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => {
                        inspector.setEditCategory('');
                        inspector.markDirty();
                        setCategoryComboOpen(false);
                      }}
                    >
                      <span>{t('workspace.settings.clearCategoryOption')}</span>
                    </button>
                  )}
                </div>
              )}
          </div>

          <span className="form-label">{t('workspace.settings.presetLabel')}</span>
          {isSystemCharacter(activeChar) ? (
            <div className="muted" style={{ fontSize: 11.5 }}>
              {t('workspace.settings.unassignedPresetNote')}
            </div>
          ) : (
            <select
              value={inspector.editPresetId}
              onChange={(e) => {
                inspector.setEditPresetId(e.target.value);
                inspector.markDirty();
              }}
            >
              {(activeChar?.presets ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.base_model.split('/').pop()})
                </option>
              ))}
            </select>
          )}

          <span className="form-label">{t('workspace.settings.subtitleTextLabel')}</span>
          <div>
            <textarea
              ref={editTextRef}
              rows={2}
              style={{ width: '100%' }}
              value={inspector.editText}
              onChange={(e) => {
                inspector.setEditText(e.target.value);
                inspector.markDirty();
              }}
            />
            <div className="row" style={{ justifyContent: 'space-between', marginTop: 4, gap: 6 }}>
              <span className="muted" style={{ fontSize: 10.5 }}>
                {t('workspace.settings.rubyNotePrefix')}
                <code className="mono">{t('workspace.settings.rubyExample')}</code>
                {t('workspace.settings.rubyNoteSuffix')}
              </span>
              <div className="row" style={{ gap: 4, flexShrink: 0 }}>
                <button
                  type="button"
                  className="small"
                  onClick={() =>
                    insertRubyTemplate(editTextRef.current, inspector.editText, (next) => {
                      inspector.setEditText(next);
                      inspector.markDirty();
                    })
                  }
                >
                  {t('workspace.ruby.insertButton')}
                </button>
                <EmojiPalettePicker
                  emojis={diagnostics?.style_emojis}
                  align="right"
                  onInsert={(emoji) =>
                    insertTextAtCursor(editTextRef.current, inspector.editText, emoji, (next) => {
                      inspector.setEditText(next);
                      inspector.markDirty();
                    })
                  }
                />
              </div>
            </div>
          </div>

          <span className="form-label">{t('workspace.settings.manualTtsLabel')}</span>
          <div className="row" style={{ gap: 4 }}>
            <input
              ref={editTtsTextRef}
              type="text"
              style={{ flex: 1 }}
              placeholder={t('workspace.settings.manualTtsPlaceholder')}
              value={inspector.editTtsText}
              onChange={(e) => {
                inspector.setEditTtsText(e.target.value);
                inspector.markDirty();
              }}
            />
            <EmojiPalettePicker
              emojis={diagnostics?.style_emojis}
              align="right"
              onInsert={(emoji) =>
                insertTextAtCursor(editTtsTextRef.current, inspector.editTtsText, emoji, (next) => {
                  inspector.setEditTtsText(next);
                  inspector.markDirty();
                })
              }
            />
          </div>

          <span className="form-label">{t('workspace.settings.userDictLabel')}</span>
          <div className="row-wrap">
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={inspector.editDictEnabled}
                onChange={(e) => {
                  inspector.setEditDictEnabled(e.target.checked);
                  inspector.markDirty();
                }}
              />
              {t('workspace.settings.dictEnabled')}
            </label>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={inspector.editApplyToManual}
                onChange={(e) => {
                  inspector.setEditApplyToManual(e.target.checked);
                  inspector.markDirty();
                }}
              />
              {t('workspace.settings.applyToManualTts')}
            </label>
          </div>

          <span className="form-label">{t('workspace.settings.captionModeLabel')}</span>
          <select
            value={inspector.editCaptionMode}
            onChange={(e) => {
              inspector.setEditCaptionMode(e.target.value);
              inspector.markDirty();
            }}
          >
            <option value="preset_plus_character_line">
              {t('workspace.settings.captionMode.presetPlusLine')}
            </option>
            <option value="preset_only">{t('workspace.settings.captionMode.presetOnly')}</option>
            <option value="preset_plus_dialogue">
              {t('workspace.settings.captionMode.presetPlusDialogue')}
            </option>
            <option value="override">{t('workspace.settings.captionMode.override')}</option>
            <option value="none">{t('workspace.settings.captionMode.none')}</option>
          </select>

          <span className="form-label">{t('workspace.field.lineCaption')}</span>
          <textarea
            rows={2}
            placeholder={t('workspace.settings.captionPlaceholder')}
            value={inspector.editCaption}
            onChange={(e) => {
              inspector.setEditCaption(e.target.value);
              inspector.markDirty();
            }}
          />

          <span className="form-label">{t('workspace.settings.durationControlLabel')}</span>
          <div>
            <select
              value={inspector.editDurationMode}
              onChange={(e) => {
                inspector.setEditDurationMode(e.target.value);
                inspector.markDirty();
              }}
            >
              <option value="">
                {t('workspace.settings.durationInherit', {
                  effective:
                    effective?.duration_mode === 'seconds'
                      ? t('workspace.settings.durationEffectiveSeconds', {
                          seconds: effective.seconds ?? '-',
                        })
                      : effective?.duration_mode === 'speed'
                        ? t('workspace.settings.durationEffectiveSpeed', {
                            speed: effective.speed.toFixed(2),
                          })
                        : t('common.auto'),
                })}
              </option>
              <option value="auto">{t('workspace.settings.durationAuto')}</option>
              <option value="speed">{t('workspace.settings.durationSpeed')}</option>
              <option value="seconds">{t('workspace.settings.durationSeconds')}</option>
            </select>
            <div className="muted" style={{ fontSize: 10.5, marginTop: 3 }}>
              {t('workspace.settings.durationHint')}
            </div>
          </div>

          {inspector.editDurationMode === 'speed' && (
            <>
              <span className="form-label">{t('workspace.field.genSpeed')}</span>
              <div>
                <div className="row">
                  <input
                    type="range"
                    className="studio-range"
                    min="0.6"
                    max="1.6"
                    step="0.05"
                    value={numericEditSpeed}
                    style={speedSliderStyle}
                    onChange={(e) => {
                      inspector.setEditSpeed(e.target.value);
                      inspector.markDirty();
                    }}
                  />
                  <input
                    type="number"
                    step="0.05"
                    min="0.5"
                    max="2.0"
                    value={inspector.editSpeed}
                    onChange={(e) => {
                      inspector.setEditSpeed(e.target.value);
                      inspector.markDirty();
                    }}
                    style={{ width: 60 }}
                  />
                  <span className="mono muted">scale={speedToDurationScale(numericEditSpeed)}</span>
                </div>
                <div className="speed-pills" style={{ marginTop: 4 }}>
                  {[0.8, 0.9, 1.0, 1.1, 1.2, 1.35].map((sp) => (
                    <button
                      key={sp}
                      type="button"
                      className={`speed-pill ${Math.abs(numericEditSpeed - sp) < 1e-4 ? 'active' : ''}`}
                      onClick={() => {
                        inspector.setEditSpeed(String(sp));
                        inspector.markDirty();
                      }}
                    >
                      {sp.toFixed(2)}x
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          {inspector.editDurationMode === 'seconds' && (
            <>
              <span className="form-label">{t('workspace.settings.targetSecondsLabel')}</span>
              <div>
                <div className="row" style={{ gap: 6 }}>
                  <input
                    type="number"
                    step="0.1"
                    min="0.5"
                    max="30"
                    style={{ width: 92 }}
                    value={inspector.editTargetSec}
                    onChange={(e) => {
                      inspector.setEditTargetSec(e.target.value);
                      inspector.markDirty();
                    }}
                  />
                  <span className="muted" style={{ fontSize: 11 }}>
                    {t('workspace.settings.targetSecondsGuide', {
                      min: Math.max(
                        0.6,
                        Math.round((inspector.editText.replace(/\s+/g, '').length / 8) * 10) / 10,
                      ).toFixed(1),
                      max: Math.max(
                        1.2,
                        Math.round((inspector.editText.replace(/\s+/g, '').length / 4) * 10) / 10,
                      ).toFixed(1),
                    })}
                  </span>
                </div>
                {diagnostics?.worker_probe &&
                  diagnostics.worker_probe.has_length_check === false && (
                    <div className="muted" style={{ fontSize: 10.5, marginTop: 3 }}>
                      {t('workspace.settings.noLengthCheckNote')}
                    </div>
                  )}
              </div>
            </>
          )}
        </div>
      </div>

      {effective && (
        <EffectivePreviewPanel
          selectedProjectId={selectedProjectId}
          activeRow={activeRow}
          activeRowRubyPairsCount={activeRowRubyPairsCount}
          effective={effective}
          readingOverrides={readingOverrides}
          skipLoraOnce={skipLoraOnce}
          onEnqueueSelected={onEnqueueSelected}
          onOpenStalenessModal={onOpenStalenessModal}
          onOpenReadingModal={onOpenReadingModal}
          loadDialogues={loadDialogues}
          loadInspector={loadInspector}
          onNotify={onNotify}
        />
      )}
    </>
  );
}
