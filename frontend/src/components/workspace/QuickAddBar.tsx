import { useEffect, useMemo, useRef, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '../../api/client';
import type { Character, DiagnosticsResponse } from '../../types/api';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import { splitCharacters } from '../../utils/characters';
import { insertRubyTemplate, insertTextAtCursor } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';

const UNASSIGNED_SENTINEL = '__unassigned__';

interface QuickAddBarProps {
  selectedProjectId: string | null;
  characters: Character[];
  diagnostics: DiagnosticsResponse | null;
  onCreated: (firstAssignmentId?: string) => Promise<void>;
  onNotify: NotifyFn;
}

export function QuickAddBar({
  selectedProjectId,
  characters,
  diagnostics,
  onCreated,
  onNotify,
}: QuickAddBarProps) {
  const { t } = useI18n();
  const { userCharacters, unassignedCharacter } = useMemo(
    () => splitCharacters(characters),
    [characters],
  );
  const unassignedValue = unassignedCharacter?.id ?? UNASSIGNED_SENTINEL;
  const [quickCharId, setQuickCharId] = useState<string>('');
  const [quickText, setQuickText] = useState('');
  const [quickCaption, setQuickCaption] = useState('');
  const [quickAdding, setQuickAdding] = useState(false);
  const quickTextRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!quickCharId) {
      setQuickCharId(userCharacters[0]?.id ?? unassignedValue);
    } else if (
      quickCharId !== unassignedValue &&
      !userCharacters.some((c) => c.id === quickCharId)
    ) {
      setQuickCharId(userCharacters[0]?.id ?? unassignedValue);
    }
  }, [userCharacters, unassignedValue, quickCharId]);

  const handleQuickAdd = async () => {
    if (!selectedProjectId || !quickText.trim()) return;
    const isUnassigned = !quickCharId || quickCharId === unassignedValue;
    setQuickAdding(true);
    try {
      const created = await api.createDialogue(selectedProjectId, {
        text: quickText.trim(),
        character_ids: isUnassigned
          ? unassignedCharacter
            ? [unassignedCharacter.id]
            : []
          : [quickCharId],
        assign_unassigned_if_empty: isUnassigned,
        initial_caption: quickCaption.trim() || null,
      });
      setQuickText('');
      setQuickCaption('');
      await onCreated(created.assignments[0]?.id);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setQuickAdding(false);
    }
  };

  return (
    <div className="quick-add-bar">
      <select
        aria-label={t('workspace.quickAdd.characterAria')}
        value={quickCharId || unassignedValue}
        onChange={(e) => setQuickCharId(e.target.value)}
        style={{ maxWidth: 155 }}
      >
        {userCharacters.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
        <option value={unassignedValue}>{t('common.unassignedCharacter')}</option>
      </select>
      <input
        ref={quickTextRef}
        type="text"
        placeholder={t('workspace.quickAdd.textPlaceholder')}
        value={quickText}
        onChange={(e) => setQuickText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void handleQuickAdd();
          }
        }}
      />
      <button
        type="button"
        className="small"
        title={t('workspace.quickAdd.rubyTitle')}
        onClick={() => insertRubyTemplate(quickTextRef.current, quickText, setQuickText)}
      >
        {t('workspace.quickAdd.rubyButton')}
      </button>
      <EmojiPalettePicker
        emojis={diagnostics?.style_emojis}
        direction="up"
        align="right"
        onInsert={(emoji) =>
          insertTextAtCursor(quickTextRef.current, quickText, emoji, setQuickText)
        }
      />
      <input
        type="text"
        placeholder={t('workspace.quickAdd.captionPlaceholder')}
        value={quickCaption}
        onChange={(e) => setQuickCaption(e.target.value)}
        style={{ width: 145 }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void handleQuickAdd();
          }
        }}
      />
      <button
        type="button"
        className="primary small"
        disabled={quickAdding || !quickText.trim()}
        onClick={() => void handleQuickAdd()}
      >
        <Plus size={12} /> {t('common.add')}
      </button>
    </div>
  );
}
