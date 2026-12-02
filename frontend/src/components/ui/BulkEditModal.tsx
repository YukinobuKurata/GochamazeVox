import { useEffect, useState } from 'react';
import { Pencil } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { BulkEditPayload, Character } from '../../types/api';
import { ModalDialog } from './ModalDialog';

interface BulkEditModalProps {
  open: boolean;
  projectId: string | null;
  selectedDcIds: string[];
  characters: Character[];
  availableCategories: string[];
  onClose: () => void;
  onApplied: () => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function BulkEditModal({
  open,
  projectId,
  selectedDcIds,
  characters,
  availableCategories,
  onClose,
  onApplied,
  onNotify,
}: BulkEditModalProps) {
  const { t } = useI18n();
  const [applyPreset, setApplyPreset] = useState(false);
  const [presetId, setPresetId] = useState('');

  const [applyCaptionMode, setApplyCaptionMode] = useState(false);
  const [captionMode, setCaptionMode] =
    useState<NonNullable<BulkEditPayload['caption_mode']>>('preset_plus_character_line');

  const [captionAction, setCaptionAction] = useState<'none' | 'replace' | 'append' | 'clear'>('none');
  const [captionValue, setCaptionValue] = useState('');

  const [applyDurationMode, setApplyDurationMode] = useState(false);
  const [durationMode, setDurationMode] = useState<string>('');

  const [applySpeed, setApplySpeed] = useState(false);
  const [speedInput, setSpeedInput] = useState('1.0');

  const [applyTargetSec, setApplyTargetSec] = useState(false);
  const [targetSecInput, setTargetSecInput] = useState('');

  const [applyDict, setApplyDict] = useState(false);
  const [dictEnabled, setDictEnabled] = useState(true);

  const [applyEnabled, setApplyEnabled] = useState(false);
  const [enabledVal, setEnabledVal] = useState(true);

  const [applyCategory, setApplyCategory] = useState(false);
  const [categoryVal, setCategoryVal] = useState('');

  const [applySceneId, setApplySceneId] = useState(false);
  const [sceneIdVal, setSceneIdVal] = useState('');

  const [tagsAction, setTagsAction] = useState<'none' | 'add' | 'replace' | 'remove'>('none');
  const [tagsInput, setTagsInput] = useState('');

  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setApplyPreset(false);
      setPresetId('');
      setApplyCaptionMode(false);
      setCaptionAction('none');
      setCaptionValue('');
      setApplyDurationMode(false);
      setDurationMode('');
      setApplySpeed(false);
      setSpeedInput('1.0');
      setApplyTargetSec(false);
      setTargetSecInput('');
      setApplyDict(false);
      setDictEnabled(true);
      setApplyEnabled(false);
      setEnabledVal(true);
      setApplyCategory(false);
      setCategoryVal('');
      setApplySceneId(false);
      setSceneIdVal('');
      setTagsAction('none');
      setTagsInput('');
    }
  }, [open]);

  const hasAnyChange =
    applyPreset ||
    applyCaptionMode ||
    captionAction !== 'none' ||
    applyDurationMode ||
    applySpeed ||
    applyTargetSec ||
    applyDict ||
    applyEnabled ||
    applyCategory ||
    applySceneId ||
    tagsAction !== 'none';

  const handleSubmit = async () => {
    if (!projectId || selectedDcIds.length === 0 || !hasAnyChange) return;
    const payload: BulkEditPayload = {
      dialogue_character_ids: selectedDcIds,
    };
    if (applyPreset) {
      payload.set_preset_id = true;
      payload.preset_id = presetId || null;
    }
    if (applyCaptionMode) {
      payload.caption_mode = captionMode;
    }
    if (captionAction !== 'none') {
      payload.caption_action = captionAction;
      payload.caption_value = captionValue;
    }
    if (applyDurationMode) {
      payload.set_duration_mode = true;
      payload.duration_mode = (durationMode || null) as BulkEditPayload['duration_mode'];
    }
    if (applySpeed) {
      payload.set_speed = true;
      const n = speedInput.trim() === '' ? null : Number(speedInput);
      payload.speed = n !== null && Number.isFinite(n) ? n : null;
    }
    if (applyTargetSec) {
      payload.set_target_seconds = true;
      const n = targetSecInput.trim() === '' ? null : Number(targetSecInput);
      payload.target_seconds = n !== null && Number.isFinite(n) ? n : null;
    }
    if (applyDict) {
      payload.dictionary_enabled = dictEnabled;
    }
    if (applyEnabled) {
      payload.enabled = enabledVal;
    }
    if (applyCategory) {
      payload.set_category = true;
      payload.category = categoryVal.trim();
    }
    if (applySceneId) {
      payload.set_scene_id = true;
      payload.scene_id = sceneIdVal.trim();
    }
    if (tagsAction !== 'none') {
      payload.tags_action = tagsAction;
      payload.tags_value = tagsInput
        .split(/[,、\s]+/)
        .map((s) => s.trim())
        .filter(Boolean);
    }

    setSaving(true);
    try {
      const res = await api.bulkEditProject(projectId, payload);
      await onApplied();
      const staleNote =
        res.staleness_summary && res.staleness_summary.stale_count > 0
          ? t('modal.bulkEdit.staleNote', { count: res.staleness_summary.stale_count })
          : '';
      onNotify(
        t('modal.bulkEdit.appliedNotify', {
          assignments: res.updated_assignment_count,
          dialogues: res.updated_dialogue_count,
          staleNote,
        }),
      );
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('modal.bulkEdit.title', { count: selectedDcIds.length })}
      onClose={onClose}
      maxWidth={660}
      footer={
        <>
          <button type="button" onClick={onClose} disabled={saving}>
            {t('common.cancel')}
          </button>
          <button
            type="button"
            className="primary"
            disabled={saving || !hasAnyChange || selectedDcIds.length === 0}
            onClick={() => void handleSubmit()}
          >
            <Pencil size={13} />{' '}
            {saving
              ? t('modal.bulkEdit.applying')
              : t('modal.bulkEdit.applyBtn', { count: selectedDcIds.length })}
          </button>
        </>
      }
    >
      <div className="col" style={{ gap: 10 }}>
        <div className="card-subtle" style={{ padding: '8px 10px', fontSize: 12 }}>
          {t('modal.bulkEdit.hint')}
        </div>

        <div className="form-grid" style={{ gap: 8 }}>
          {/* Preset */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyPreset}
              onChange={(e) => setApplyPreset(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.presetLabel')}</span>
          </label>
          <select
            disabled={!applyPreset}
            value={presetId}
            onChange={(e) => setPresetId(e.target.value)}
          >
            <option value="">{t('modal.bulkEdit.inheritCharacterPreset')}</option>
            {characters.flatMap((c) =>
              c.presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {c.name} / {p.name}
                </option>
              )),
            )}
          </select>

          {/* Caption Mode */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyCaptionMode}
              onChange={(e) => setApplyCaptionMode(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.captionModeLabel')}</span>
          </label>
          <select
            disabled={!applyCaptionMode}
            value={captionMode}
            onChange={(e) =>
              setCaptionMode(e.target.value as NonNullable<BulkEditPayload['caption_mode']>)
            }
          >
            <option value="preset_only">{t('modal.bulkEdit.captionModePresetOnly')}</option>
            <option value="preset_plus_dialogue">{t('modal.bulkEdit.captionModePresetDialogue')}</option>
            <option value="preset_plus_character_line">{t('modal.bulkEdit.captionModePresetLine')}</option>
            <option value="override">{t('modal.bulkEdit.captionModeOverride')}</option>
            <option value="none">{t('modal.bulkEdit.captionModeNone')}</option>
          </select>

          {/* Caption Edit */}
          <span className="form-label">{t('modal.bulkEdit.captionTextLabel')}</span>
          <div className="row" style={{ gap: 6 }}>
            <select
              aria-label={t('modal.bulkEdit.captionActionAria')}
              value={captionAction}
              onChange={(e) =>
                setCaptionAction(e.target.value as 'none' | 'replace' | 'append' | 'clear')
              }
            >
              <option value="none">{t('modal.bulkEdit.actionNone')}</option>
              <option value="replace">{t('modal.bulkEdit.actionReplace')}</option>
              <option value="append">{t('modal.bulkEdit.actionAppend')}</option>
              <option value="clear">{t('common.clear')}</option>
            </select>
            {(captionAction === 'replace' || captionAction === 'append') && (
              <input
                type="text"
                style={{ flex: 1 }}
                placeholder={t('modal.bulkEdit.captionPlaceholder')}
                value={captionValue}
                onChange={(e) => setCaptionValue(e.target.value)}
              />
            )}
          </div>

          {/* Duration Mode */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyDurationMode}
              onChange={(e) => setApplyDurationMode(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.durationModeLabel')}</span>
          </label>
          <select
            disabled={!applyDurationMode}
            value={durationMode}
            onChange={(e) => setDurationMode(e.target.value)}
          >
            <option value="">{t('modal.bulkEdit.inheritPreset')}</option>
            <option value="auto">{t('common.auto')}</option>
            <option value="speed">{t('modal.bulkEdit.durationModeSpeed')}</option>
            <option value="seconds">{t('modal.bulkEdit.durationModeSeconds')}</option>
          </select>

          {/* Speed */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applySpeed}
              onChange={(e) => setApplySpeed(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.speedLabel')}</span>
          </label>
          <input
            type="number"
            step="0.05"
            min="0.25"
            max="4.0"
            disabled={!applySpeed}
            value={speedInput}
            onChange={(e) => setSpeedInput(e.target.value)}
            placeholder={t('modal.bulkEdit.speedPlaceholder')}
          />

          {/* Target Seconds */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyTargetSec}
              onChange={(e) => setApplyTargetSec(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.targetSecLabel')}</span>
          </label>
          <input
            type="number"
            step="0.5"
            min="0.5"
            max="120"
            disabled={!applyTargetSec}
            value={targetSecInput}
            onChange={(e) => setTargetSecInput(e.target.value)}
            placeholder={t('modal.bulkEdit.targetSecPlaceholder')}
          />

          {/* Dictionary Enabled */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyDict}
              onChange={(e) => setApplyDict(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.dictLabel')}</span>
          </label>
          <select
            disabled={!applyDict}
            value={dictEnabled ? 'on' : 'off'}
            onChange={(e) => setDictEnabled(e.target.value === 'on')}
          >
            <option value="on">{t('modal.bulkEdit.dictOn')}</option>
            <option value="off">{t('modal.bulkEdit.dictOff')}</option>
          </select>

          {/* Enabled */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyEnabled}
              onChange={(e) => setApplyEnabled(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.enabledLabel')}</span>
          </label>
          <select
            disabled={!applyEnabled}
            value={enabledVal ? 'on' : 'off'}
            onChange={(e) => setEnabledVal(e.target.value === 'on')}
          >
            <option value="on">{t('common.enabled')}</option>
            <option value="off">{t('common.disabled')}</option>
          </select>

          {/* Category (Dialogue level) */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applyCategory}
              onChange={(e) => setApplyCategory(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.categoryLabel')}</span>
          </label>
          <div>
            <input
              type="text"
              list="bulk-edit-categories"
              disabled={!applyCategory}
              value={categoryVal}
              onChange={(e) => setCategoryVal(e.target.value)}
              placeholder={t('modal.bulkEdit.categoryPlaceholder')}
              style={{ width: '100%' }}
            />
            <datalist id="bulk-edit-categories">
              {availableCategories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </div>

          {/* Scene ID */}
          <label className="row" style={{ gap: 6, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={applySceneId}
              onChange={(e) => setApplySceneId(e.target.checked)}
            />
            <span className="form-label">{t('modal.bulkEdit.sceneIdLabel')}</span>
          </label>
          <input
            type="text"
            disabled={!applySceneId}
            value={sceneIdVal}
            onChange={(e) => setSceneIdVal(e.target.value)}
            placeholder={t('modal.bulkEdit.sceneIdPlaceholder')}
          />

          {/* Tags */}
          <span className="form-label">{t('modal.bulkEdit.tagsLabel')}</span>
          <div className="row" style={{ gap: 6 }}>
            <select
              aria-label={t('modal.bulkEdit.tagsActionAria')}
              value={tagsAction}
              onChange={(e) =>
                setTagsAction(e.target.value as 'none' | 'add' | 'replace' | 'remove')
              }
            >
              <option value="none">{t('modal.bulkEdit.actionNone')}</option>
              <option value="add">{t('common.add')}</option>
              <option value="replace">{t('modal.bulkEdit.tagsReplace')}</option>
              <option value="remove">{t('common.delete')}</option>
            </select>
            {tagsAction !== 'none' && (
              <input
                type="text"
                style={{ flex: 1 }}
                placeholder={t('modal.bulkEdit.tagsPlaceholder')}
                value={tagsInput}
                onChange={(e) => setTagsInput(e.target.value)}
              />
            )}
          </div>
        </div>
      </div>
    </ModalDialog>
  );
}
