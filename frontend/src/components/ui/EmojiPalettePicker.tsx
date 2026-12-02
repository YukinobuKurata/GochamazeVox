import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Smile } from 'lucide-react';
import { useI18n } from '../../i18n';

export interface StyleEmojiItem {
  emoji: string;
  label: string;
  description: string;
}

const FALLBACK_STYLE_EMOJIS: StyleEmojiItem[] = [
  { emoji: '👂', label: '囁き', description: '耳元の音' },
  { emoji: '😮‍💨', label: '吐息', description: '溜息、寝息' },
  { emoji: '⏸️', label: '間', description: '沈黙' },
  { emoji: '🤭', label: '笑い', description: 'くすくす、含み笑い' },
  { emoji: '🥵', label: '喘ぎ', description: 'うめき声、唸り声' },
  { emoji: '📢', label: 'エコー', description: 'リバーブ' },
  { emoji: '😏', label: 'からかう', description: '甘えるように' },
  { emoji: '🥺', label: '震え声', description: '自信なさげに' },
  { emoji: '🌬️', label: '息切れ', description: '荒い息遣い、呼吸音' },
  { emoji: '😮', label: '息をのむ', description: 'Gasp' },
  { emoji: '👅', label: '舐める音', description: '咀嚼音、水音' },
  { emoji: '💋', label: 'リップノイズ', description: 'Lip smack' },
  { emoji: '🫶', label: '優しく', description: 'Tenderly' },
  { emoji: '😭', label: '泣き声', description: '嗚咽、悲しみ' },
  { emoji: '😱', label: '悲鳴', description: '叫び、絶叫' },
  { emoji: '😪', label: '眠そう', description: '気だるげに' },
  { emoji: '😴', label: '寝言', description: 'いびき' },
  { emoji: '⏩', label: '早口', description: '一気に、急いで' },
  { emoji: '📞', label: '電話越し', description: 'スピーカー越し' },
  { emoji: '🐢', label: 'ゆっくり', description: 'Slowly' },
  { emoji: '🥤', label: '飲み込む', description: '唾を飲む音' },
  { emoji: '🤧', label: '咳・鼻', description: '咳き込み、鼻すすり' },
  { emoji: '😒', label: '舌打ち', description: 'Tutting' },
  { emoji: '😰', label: '慌てる', description: '動揺、緊張、どもり' },
  { emoji: '😆', label: '喜び', description: '嬉しそうに' },
  { emoji: '💥', label: '勢いよく', description: '力強い勢い' },
  { emoji: '😠', label: '怒り', description: '不満げ、拗ねる' },
  { emoji: '😲', label: '驚き', description: '感嘆' },
  { emoji: '🥱', label: 'あくび', description: 'Yawn' },
  { emoji: '😖', label: '苦しげ', description: 'Agonizingly' },
  { emoji: '😟', label: '心配', description: '不安そうに' },
  { emoji: '🫣', label: '照れ', description: '恥ずかしそうに' },
  { emoji: '🙄', label: '呆れ', description: 'Exasperatedly' },
  { emoji: '😊', label: '楽しげ', description: '嬉しそうに' },
  { emoji: '😎', label: '得意げ', description: '自信ありげに' },
  { emoji: '👌', label: '相槌', description: '頷く音' },
  { emoji: '🙏', label: '懇願', description: 'お願いするように' },
  { emoji: '🥴', label: '酔う', description: 'Drunkenly' },
  { emoji: '🎵', label: '鼻歌', description: 'Humming' },
  { emoji: '🤐', label: '口を塞ぐ', description: 'Muffled' },
  { emoji: '😌', label: '安堵', description: '満足げに' },
  { emoji: '🤔', label: '疑問', description: 'Questioning' },
  { emoji: '💪', label: '力強く', description: '力を込めて' },
  { emoji: '👃', label: '嗅ぐ音', description: '匂いを嗅ぐ音' },
  { emoji: '📖', label: '朗読', description: 'ナレーション' },
];

interface EmojiPalettePickerProps {
  emojis?: StyleEmojiItem[];
  onInsert: (emoji: string) => void;
  buttonLabel?: string;
  align?: 'left' | 'right';
  direction?: 'up' | 'down';
}

export function EmojiPalettePicker({
  emojis,
  onInsert,
  buttonLabel,
  align = 'right',
  direction = 'down',
}: EmojiPalettePickerProps) {
  const { t, td } = useI18n();
  const resolvedButtonLabel = buttonLabel ?? t('emojiPicker.defaultLabel');
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [coords, setCoords] = useState<{ top: number; left: number }>({ top: 0, left: 0 });
  const anchorRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const rawItems = emojis && emojis.length > 0 ? emojis : FALLBACK_STYLE_EMOJIS;
  const items = useMemo(
    () =>
      rawItems.map((item) => ({
        emoji: item.emoji,
        label: td(`emoji.${item.emoji}.label`, item.label),
        description: td(`emoji.${item.emoji}.desc`, item.description),
        rawLabel: item.label,
        rawDescription: item.description,
      })),
    [rawItems, td],
  );
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.rawLabel.toLowerCase().includes(q) ||
        item.rawDescription.toLowerCase().includes(q) ||
        item.emoji.includes(q),
    );
  }, [items, query]);

  const updatePosition = useCallback(() => {
    const btn = buttonRef.current;
    const pop = popoverRef.current;
    if (!btn) return;
    const rect = btn.getBoundingClientRect();
    const margin = 8;
    const gap = 4;
    const popWidth = pop?.offsetWidth || 340;
    const popHeight = pop?.offsetHeight || 280;
    const vw = window.innerWidth || 1280;
    const vh = window.innerHeight || 800;

    let left = align === 'left' ? rect.left : rect.right - popWidth;
    left = Math.max(margin, Math.min(left, vw - popWidth - margin));

    const spaceBelow = vh - rect.bottom - margin;
    const spaceAbove = rect.top - margin;
    const preferUp = direction === 'up';
    const openUp = preferUp
      ? spaceAbove >= popHeight || spaceAbove > spaceBelow
      : spaceBelow < popHeight && spaceAbove > spaceBelow;

    let top = openUp ? rect.top - popHeight - gap : rect.bottom + gap;
    top = Math.max(margin, Math.min(top, vh - popHeight - margin));
    setCoords({ top, left });
  }, [align, direction]);

  // Promote popover to the browser Top Layer (stacks cleanly above <dialog> modals!)
  useLayoutEffect(() => {
    const pop = popoverRef.current as (HTMLDivElement & {
      showPopover?: () => void;
      hidePopover?: () => void;
    }) | null;
    if (!open || !pop) return;

    try {
      if (typeof pop.showPopover === 'function' && !pop.matches(':popover-open')) {
        pop.showPopover();
      }
    } catch {
      // Fallback to regular fixed positioning if Popover API is unavailable
    }
    updatePosition();

    return () => {
      try {
        if (typeof pop.hidePopover === 'function' && pop.matches(':popover-open')) {
          pop.hidePopover();
        }
      } catch {
        // ignore
      }
    };
  }, [open, updatePosition]);

  useEffect(() => {
    if (!open) return;
    const onDocDown = (ev: MouseEvent) => {
      const target = ev.target as Node;
      if (
        anchorRef.current?.contains(target) ||
        popoverRef.current?.contains(target)
      ) {
        return;
      }
      setOpen(false);
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.stopPropagation();
        setOpen(false);
      }
    };
    const onReposition = () => updatePosition();

    document.addEventListener('mousedown', onDocDown);
    document.addEventListener('keydown', onKey, true);
    window.addEventListener('resize', onReposition);
    window.addEventListener('scroll', onReposition, true);
    return () => {
      document.removeEventListener('mousedown', onDocDown);
      document.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', onReposition);
      window.removeEventListener('scroll', onReposition, true);
    };
  }, [open, updatePosition]);

  return (
    <div className="popover-anchor" ref={anchorRef}>
      <button
        ref={buttonRef}
        type="button"
        className="small"
        aria-expanded={open}
        title={t('emojiPicker.buttonTitle')}
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => setOpen((v) => !v)}
      >
        <Smile size={12} /> {resolvedButtonLabel}
      </button>
      {open && (
        <div
          ref={popoverRef}
          className="emoji-picker-popover"
          role="dialog"
          aria-label={t('emojiPicker.dialogAria')}
          style={{ top: coords.top, left: coords.left }}
          {...({ popover: 'manual' } as Record<string, string>)}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6, gap: 6 }}>
            <input
              type="search"
              placeholder={t('emojiPicker.searchPlaceholder')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              style={{ flex: 1, fontSize: 11.5, padding: '3px 7px' }}
            />
            <span className="muted mono" style={{ fontSize: 10.5, whiteSpace: 'nowrap' }}>
              {t('emojiPicker.count', { count: filtered.length })}
            </span>
          </div>
          <div className="emoji-picker-grid">
            {filtered.map((item) => (
              <button
                key={`${item.emoji}-${item.label}`}
                type="button"
                className="emoji-btn"
                title={`${item.emoji} ${item.label} — ${item.description}`}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => onInsert(item.emoji)}
              >
                <span>{item.emoji}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </div>
          <div className="muted" style={{ fontSize: 10.5, marginTop: 6 }}>
            {t('emojiPicker.hint')}
          </div>
        </div>
      )}
    </div>
  );
}
