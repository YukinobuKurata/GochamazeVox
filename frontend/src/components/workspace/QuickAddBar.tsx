import { useEffect, useRef, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '../../api/client';
import type { Character, DiagnosticsResponse } from '../../types/api';
import type { NotifyFn } from '../../hooks/useToast';
import { useI18n } from '../../i18n';
import { insertRubyTemplate, insertTextAtCursor } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';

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
  const [quickCharId, setQuickCharId] = useState<string>('');
  const [quickText, setQuickText] = useState('');
  const [quickCaption, setQuickCaption] = useState('');
  const [quickAdding, setQuickAdding] = useState(false);
  const quickTextRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!quickCharId && characters.length > 0) {
      setQuickCharId(characters[0].id);
    }
  }, [characters, quickCharId]);

  const handleQuickAdd = async () => {
    if (!selectedProjectId || !quickText.trim()) return;
    const targetCharId =
      quickCharId && characters.some((c) => c.id === quickCharId)
        ? quickCharId
        : characters[0]?.id;
    if (!targetCharId) {
      onNotify(t('workspace.noCharactersError'), true);
      return;
    }
    setQuickAdding(true);
    try {
      const created = await api.createDialogue(selectedProjectId, {
        text: quickText.trim(),
        character_ids: [targetCharId],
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
        value={quickCharId}
        onChange={(e) => setQuickCharId(e.target.value)}
        style={{ maxWidth: 130 }}
      >
        {characters.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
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
