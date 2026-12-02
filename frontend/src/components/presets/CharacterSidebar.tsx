import { useState, type DragEvent as ReactDragEvent } from 'react';
import { ChevronDown, ChevronUp, GripVertical, Plus, Sparkles } from 'lucide-react';
import { api, mediaUrl } from '../../api/client';
import type { NotifyFn } from '../../hooks/useToast';
import type { Character, DiagnosticsResponse } from '../../types/api';

interface CharacterSidebarProps {
  characters: Character[];
  selectedChar: Character | null;
  diagnostics: DiagnosticsResponse | null;
  onSelectCharacter: (charObj: Character) => void;
  onOpenNewCharModal: () => void;
  onBootstrapLocal: () => Promise<void>;
  onRefreshCharacters: () => Promise<void>;
  onNotify: NotifyFn;
}

export function CharacterSidebar({
  characters,
  selectedChar,
  diagnostics,
  onSelectCharacter,
  onOpenNewCharModal,
  onBootstrapLocal,
  onRefreshCharacters,
  onNotify,
}: CharacterSidebarProps) {
  const [dragCharId, setDragCharId] = useState<string | null>(null);
  const [charDropTarget, setCharDropTarget] = useState<{
    charId: string;
    position: 'above' | 'below';
  } | null>(null);

  const commitCharacterOrder = async (nextIds: string[]) => {
    try {
      await api.reorderCharacters(nextIds);
      await onRefreshCharacters();
      onNotify('キャラクターの並び順を更新しました。');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    }
  };

  const handleCharMove = async (index: number, delta: -1 | 1) => {
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= characters.length) return;
    const ids = characters.map((c) => c.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(targetIdx, 0, moved);
    await commitCharacterOrder(ids);
  };

  const handleCharDragStart = (e: ReactDragEvent, charId: string) => {
    setDragCharId(charId);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', charId);
  };

  const handleCharDragOver = (e: ReactDragEvent, targetCharId: string) => {
    if (!dragCharId || dragCharId === targetCharId) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const position: 'above' | 'below' = e.clientY < rect.top + rect.height / 2 ? 'above' : 'below';
    setCharDropTarget((prev) =>
      prev?.charId === targetCharId && prev.position === position
        ? prev
        : { charId: targetCharId, position },
    );
  };

  const handleCharDrop = async (e: ReactDragEvent, targetCharId: string) => {
    e.preventDefault();
    const srcId = dragCharId || e.dataTransfer.getData('text/plain');
    const pos = charDropTarget?.charId === targetCharId ? charDropTarget.position : 'below';
    setDragCharId(null);
    setCharDropTarget(null);
    if (!srcId || srcId === targetCharId) return;
    const ids = characters.map((c) => c.id).filter((id) => id !== srcId);
    const targetIdx = ids.indexOf(targetCharId);
    if (targetIdx < 0) return;
    ids.splice(pos === 'above' ? targetIdx : targetIdx + 1, 0, srcId);
    await commitCharacterOrder(ids);
  };

  return (
    <div className="sidebar-list">
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <strong>キャラクター ({characters.length})</strong>
        <button type="button" className="small primary" onClick={onOpenNewCharModal}>
          <Plus size={12} /> 追加
        </button>
      </div>

      {diagnostics?.local_defaults_available && (
        <div style={{ padding: 8, borderBottom: '1px solid var(--border)' }}>
          <button
            type="button"
            className="small"
            style={{ width: '100%' }}
            onClick={() => void onBootstrapLocal()}
          >
            <Sparkles size={12} /> ローカル既定資産を初期登録
          </button>
        </div>
      )}

      <div className="scroll-area" style={{ padding: 0 }}>
        {characters.map((c, idx) => {
          const isDragging = dragCharId === c.id;
          const dropClass =
            charDropTarget?.charId === c.id
              ? charDropTarget.position === 'above'
                ? 'char-drag-over-above'
                : 'char-drag-over-below'
              : '';
          return (
            <div
              key={c.id}
              draggable
              className={`list-item ${selectedChar?.id === c.id ? 'active' : ''} ${isDragging ? 'char-dragging' : ''} ${dropClass}`}
              onDragStart={(e) => handleCharDragStart(e, c.id)}
              onDragOver={(e) => handleCharDragOver(e, c.id)}
              onDragLeave={() => {
                setCharDropTarget((cur) => (cur?.charId === c.id ? null : cur));
              }}
              onDrop={(e) => void handleCharDrop(e, c.id)}
              onDragEnd={() => {
                setDragCharId(null);
                setCharDropTarget(null);
              }}
              onClick={() => onSelectCharacter(c)}
            >
              <div className="row" style={{ gap: 8, width: '100%' }}>
                <span
                  className="drag-handle"
                  title="ドラッグしてキャラクターの並び順を変更"
                  aria-label={`${c.name} をドラッグして並び替え`}
                  style={{ flexShrink: 0 }}
                >
                  <GripVertical size={13} />
                </span>
                {c.thumbnail_path ? (
                  <img className="avatar-md" src={mediaUrl(c.thumbnail_path)} alt={c.name} />
                ) : (
                  <div
                    className="avatar-md"
                    style={{
                      display: 'grid',
                      placeItems: 'center',
                      background: 'var(--surface-3)',
                      fontWeight: 700,
                    }}
                  >
                    {c.name.slice(0, 1)}
                  </div>
                )}
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontWeight: 600 }} className="truncate">
                    {c.name}
                  </div>
                  <div className="mono muted truncate">
                    {c.slug} ・ {c.presets.length}プリセット
                  </div>
                </div>
                <div className="char-order-btns" onClick={(e) => e.stopPropagation()}>
                  <button
                    type="button"
                    className="char-order-btn"
                    disabled={idx === 0}
                    title="上へ移動"
                    aria-label={`${c.name} を上へ移動`}
                    onClick={() => void handleCharMove(idx, -1)}
                  >
                    <ChevronUp size={12} />
                  </button>
                  <button
                    type="button"
                    className="char-order-btn"
                    disabled={idx === characters.length - 1}
                    title="下へ移動"
                    aria-label={`${c.name} を下へ移動`}
                    onClick={() => void handleCharMove(idx, 1)}
                  >
                    <ChevronDown size={12} />
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
