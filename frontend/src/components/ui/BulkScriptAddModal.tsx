import { useMemo, useState } from 'react';
import { FileText, Plus } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
import type { Character } from '../../types/api';
import { splitCharacters } from '../../utils/characters';
import { parseBulkScript } from '../../utils/scriptParser';
import { ModalDialog } from './ModalDialog';

interface BulkScriptAddModalProps {
  open: boolean;
  projectId: string | null;
  characters: Character[];
  onClose: () => void;
  onCreated: (count: number, firstAssignmentId?: string) => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

export function BulkScriptAddModal({
  open,
  projectId,
  characters,
  onClose,
  onCreated,
  onNotify,
}: BulkScriptAddModalProps) {
  const { t } = useI18n();
  const { userCharacters, unassignedCharacter } = useMemo(
    () => splitCharacters(characters),
    [characters],
  );
  const [rawScript, setRawScript] = useState('');
  const [defaultCharId, setDefaultCharId] = useState<string>(
    userCharacters[0]?.id ?? unassignedCharacter?.id ?? '',
  );
  const [category, setCategory] = useState('');
  const [busy, setBusy] = useState(false);

  const effectiveDefaultId =
    defaultCharId && characters.some((c) => c.id === defaultCharId)
      ? defaultCharId
      : (userCharacters[0]?.id ?? unassignedCharacter?.id ?? null);

  const parsed = useMemo(
    () => parseBulkScript(rawScript, characters, effectiveDefaultId),
    [rawScript, characters, effectiveDefaultId],
  );

  const handleImport = async () => {
    if (!projectId) return;
    if (parsed.length === 0) {
      onNotify(t('modal.bulkScript.emptyError'), true);
      return;
    }
    setBusy(true);
    try {
      const items = parsed.map((row) => ({
        text: row.text,
        category: category.trim(),
        original_speaker: row.speakerHint ?? '',
        character_ids: row.matchedCharacterId ? [row.matchedCharacterId] : [],
        assign_unassigned_if_empty: !row.matchedCharacterId,
      }));
      const res = await api.createDialoguesBulk(projectId, items);
      setRawScript('');
      onClose();
      const firstDc = res.created[0]?.assignments[0]?.id;
      await onCreated(res.count, firstDc);
      onNotify(t('modal.bulkScript.addedNotify', { count: res.count }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={t('modal.bulkScript.title')}
      onClose={onClose}
      maxWidth={680}
      footer={
        <>
          <span className="muted" style={{ marginRight: 'auto', fontSize: 11.5 }}>
            {t('modal.bulkScript.detectedPrefix')}
            <strong>{parsed.length}</strong>
            {t('modal.bulkScript.detectedSuffix')}
          </span>
          <button type="button" onClick={onClose} disabled={busy}>
            {t('common.cancel')}
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || parsed.length === 0}
            onClick={() => void handleImport()}
          >
            <Plus size={13} /> {t('modal.bulkScript.addBtn', { count: parsed.length })}
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="row-wrap">
          <span className="form-label">{t('modal.bulkScript.defaultCharLabel')}</span>
          <select
            value={effectiveDefaultId ?? ''}
            onChange={(e) => setDefaultCharId(e.target.value)}
          >
            {userCharacters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.slug})
              </option>
            ))}
            {unassignedCharacter && (
              <option value={unassignedCharacter.id}>{t('common.unassignedCharacter')}</option>
            )}
          </select>
          <span className="form-label" style={{ marginLeft: 8 }}>
            {t('modal.bulkScript.commonCategoryLabel')}
          </span>
          <input
            type="text"
            placeholder={t('modal.bulkScript.categoryPlaceholder')}
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            style={{ width: 150 }}
          />
        </div>

        <div>
          <div className="muted" style={{ fontSize: 11.5, marginBottom: 4 }}>
            <FileText size={12} style={{ verticalAlign: -2 }} />{' '}
            {t('modal.bulkScript.formatHintPrefix')}
            <code className="mono">{t('modal.bulkScript.formatExample1')}</code> /{' '}
            <code className="mono">{t('modal.bulkScript.formatExample2')}</code> /{' '}
            <code className="mono">{t('modal.bulkScript.formatExample3')}</code>
            {t('modal.bulkScript.formatHintSuffix')}
          </div>
          <textarea
            autoFocus
            rows={7}
            style={{ width: '100%', fontFamily: 'var(--font-sans)' }}
            placeholder={t('modal.bulkScript.textareaPlaceholder')}
            value={rawScript}
            onChange={(e) => setRawScript(e.target.value)}
          />
        </div>

        {parsed.length > 0 && (
          <div
            className="scroll-area"
            style={{
              maxHeight: 190,
              padding: 0,
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius-sm)',
            }}
          >
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 42 }}>#</th>
                  <th style={{ width: 130 }}>{t('modal.bulkScript.colAssignedChar')}</th>
                  <th>{t('modal.bulkScript.colText')}</th>
                </tr>
              </thead>
              <tbody>
                {parsed.slice(0, 50).map((row, idx) => (
                  <tr key={idx}>
                    <td className="mono muted">{idx + 1}</td>
                    <td>
                      <span className="badge badge-info">
                        {row.matchedCharacterName ?? t('modal.bulkScript.unassigned')}
                      </span>
                    </td>
                    <td>{row.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
