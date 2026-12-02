import { useMemo, useState } from 'react';
import { FileText, Plus } from 'lucide-react';
import { api } from '../../api/client';
import type { Character } from '../../types/api';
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
  const [rawScript, setRawScript] = useState('');
  const [defaultCharId, setDefaultCharId] = useState<string>(characters[0]?.id ?? '');
  const [category, setCategory] = useState('');
  const [busy, setBusy] = useState(false);

  const effectiveDefaultId =
    defaultCharId && characters.some((c) => c.id === defaultCharId)
      ? defaultCharId
      : (characters[0]?.id ?? null);

  const parsed = useMemo(
    () => parseBulkScript(rawScript, characters, effectiveDefaultId),
    [rawScript, characters, effectiveDefaultId],
  );

  const handleImport = async () => {
    if (!projectId) return;
    if (parsed.length === 0) {
      onNotify('取り込むセリフを1行以上入力してください。', true);
      return;
    }
    setBusy(true);
    try {
      const items = parsed.map((row) => ({
        text: row.text,
        category: category.trim(),
        original_speaker: row.speakerHint ?? '',
        character_ids: row.matchedCharacterId ? [row.matchedCharacterId] : [],
      }));
      const res = await api.createDialoguesBulk(projectId, items);
      setRawScript('');
      onClose();
      const firstDc = res.created[0]?.assignments[0]?.id;
      await onCreated(res.count, firstDc);
      onNotify(`${res.count} 件のセリフを一括追加しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title="台本テキストを一括追加（複数行ペースト）"
      onClose={onClose}
      maxWidth={680}
      footer={
        <>
          <span className="muted" style={{ marginRight: 'auto', fontSize: 11.5 }}>
            認識されたセリフ: <strong>{parsed.length}</strong> 行
          </span>
          <button type="button" onClick={onClose} disabled={busy}>
            キャンセル
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || parsed.length === 0}
            onClick={() => void handleImport()}
          >
            <Plus size={13} /> {parsed.length} 件を一括追加
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 10 }}>
        <div className="row-wrap">
          <span className="form-label">話者未指定行の既定キャラ:</span>
          <select
            value={effectiveDefaultId ?? ''}
            onChange={(e) => setDefaultCharId(e.target.value)}
          >
            {characters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.slug})
              </option>
            ))}
          </select>
          <span className="form-label" style={{ marginLeft: 8 }}>
            共通カテゴリー:
          </span>
          <input
            type="text"
            placeholder="任意（例: 導入）"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            style={{ width: 150 }}
          />
        </div>

        <div>
          <div className="muted" style={{ fontSize: 11.5, marginBottom: 4 }}>
            <FileText size={12} style={{ verticalAlign: -2 }} /> 1行＝1セリフ。先頭に{' '}
            <code className="mono">speaker_a: こんにちは</code> /{' '}
            <code className="mono">キャラクターA：こんにちは</code> /{' '}
            <code className="mono">【キャラクターB】よろしく</code> と書くとキャラクターを自動割当します。
          </div>
          <textarea
            autoFocus
            rows={7}
            style={{ width: '100%', fontFamily: 'var(--font-sans)' }}
            placeholder={
              'speaker_a: こんにちは！今日は音声生成の使い方を解説します。\nspeaker_b: よろしくね。どんな機能があるの？\nspeaker_a: いい質問だね！順を追って見ていこう。'
            }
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
                  <th style={{ width: 130 }}>割当キャラ</th>
                  <th>セリフ本文</th>
                </tr>
              </thead>
              <tbody>
                {parsed.slice(0, 50).map((row, idx) => (
                  <tr key={idx}>
                    <td className="mono muted">{idx + 1}</td>
                    <td>
                      <span className="badge badge-info">
                        {row.matchedCharacterName ?? '未割当'}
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
