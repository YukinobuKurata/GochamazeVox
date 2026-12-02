import { useRef, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import type { Character, DiagnosticsResponse } from '../../types/api';
import { insertRubyTemplate, insertTextAtCursor } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';
import { ModalDialog } from '../ui/ModalDialog';

interface AddDialogueModalProps {
  open: boolean;
  selectedProjectId: string | null;
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  onClose: () => void;
  onCreated: (firstAssignmentId?: string) => Promise<void>;
  onNotify: NotifyFn;
}

export function AddDialogueModal({
  open,
  selectedProjectId,
  characters,
  diagnostics,
  onClose,
  onCreated,
  onNotify,
}: AddDialogueModalProps) {
  const { t } = useI18n();
  const [addText, setAddText] = useState('');
  const [addCategory, setAddCategory] = useState('');
  const [addCharIds, setAddCharIds] = useState<string[]>([]);
  const [addCaption, setAddCaption] = useState('');
  const [addSpeed, setAddSpeed] = useState('');
  const addTextRef = useRef<HTMLTextAreaElement | null>(null);

  const effectiveAddCharIds =
    addCharIds.length > 0 ? addCharIds : characters.length > 0 ? [characters[0].id] : [];

  const handleSubmit = async () => {
    if (!selectedProjectId) return;
    if (!addText.trim()) {
      onNotify(t('workspace.addModal.textRequired'), true);
      return;
    }
    if (effectiveAddCharIds.length === 0) {
      onNotify(t('workspace.noCharactersError'), true);
      return;
    }
    try {
      const created = await api.createDialogue(selectedProjectId, {
        text: addText.trim(),
        category: addCategory.trim(),
        character_ids: effectiveAddCharIds,
        initial_caption: addCaption.trim() || null,
        initial_speed: addSpeed ? Number(addSpeed) : null,
      });
      setAddText('');
      setAddCaption('');
      onClose();
      await onCreated(created.assignments[0]?.id);
      onNotify(t('workspace.addModal.addedToast', { count: created.assignments.length }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('workspace.addModal.title')}
      onClose={onClose}
      maxWidth={560}
      footer={
        <>
          <button type="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="button" className="primary" onClick={() => void handleSubmit()}>
            <Plus size={13} /> {t('workspace.addModal.submit')}
          </button>
        </>
      }
    >
      <div className="form-grid">
        <span className="form-label">{t('workspace.addModal.textLabel')}</span>
        <div>
          <textarea
            ref={addTextRef}
            autoFocus
            rows={3}
            style={{ width: '100%' }}
            placeholder={t('workspace.addModal.textPlaceholder')}
            value={addText}
            onChange={(e) => setAddText(e.target.value)}
          />
          <div className="row" style={{ justifyContent: 'space-between', marginTop: 4 }}>
            <span className="muted" style={{ fontSize: 11 }}>
              {t('workspace.addModal.rubyHintPrefix')}
              <code className="mono">{t('workspace.addModal.rubySyntaxExample')}</code>
              {t('workspace.addModal.rubyHintSuffix')}
            </span>
            <div className="row" style={{ gap: 4 }}>
              <button
                type="button"
                className="small"
                onClick={() => insertRubyTemplate(addTextRef.current, addText, setAddText)}
              >
                {t('workspace.ruby.insertButton')}
              </button>
              <EmojiPalettePicker
                emojis={diagnostics?.style_emojis}
                align="right"
                onInsert={(emoji) =>
                  insertTextAtCursor(addTextRef.current, addText, emoji, setAddText)
                }
              />
            </div>
          </div>
        </div>

        <span className="form-label">{t('workspace.addModal.charactersLabel')}</span>
        <div className="row-wrap">
          {characters.map((c) => {
            const picked = effectiveAddCharIds.includes(c.id);
            return (
              <label
                key={c.id}
                className={`badge ${picked ? 'badge-info' : 'badge-muted'}`}
                style={{ cursor: 'pointer', padding: '4px 8px' }}
              >
                <input
                  type="checkbox"
                  checked={picked}
                  onChange={(e) =>
                    setAddCharIds((prev) => {
                      const base =
                        prev.length > 0 ? prev : characters.length > 0 ? [characters[0].id] : [];
                      return e.target.checked
                        ? Array.from(new Set([...base, c.id]))
                        : base.filter((x) => x !== c.id);
                    })
                  }
                  style={{ margin: 0 }}
                />
                {c.name}
              </label>
            );
          })}
        </div>

        <span className="form-label">{t('workspace.field.category')}</span>
        <input
          type="text"
          placeholder={t('workspace.addModal.categoryPlaceholder')}
          value={addCategory}
          onChange={(e) => setAddCategory(e.target.value)}
        />
        <span className="form-label">{t('workspace.field.lineCaption')}</span>
        <input
          type="text"
          placeholder={t('workspace.addModal.captionPlaceholder')}
          value={addCaption}
          onChange={(e) => setAddCaption(e.target.value)}
        />
        <span className="form-label">{t('workspace.field.genSpeed')}</span>
        <input
          type="number"
          step="0.05"
          min="0.5"
          max="2.0"
          placeholder={t('workspace.addModal.speedPlaceholder')}
          value={addSpeed}
          onChange={(e) => setAddSpeed(e.target.value)}
        />
      </div>
    </ModalDialog>
  );
}
