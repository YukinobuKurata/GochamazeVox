import { ModalDialog } from '../ui/ModalDialog';

interface CategoryRenameModalProps {
  open: boolean;
  availableCategories: string[];
  categoryCounts: Map<string, number>;
  renameCatOld: string;
  renameCatNew: string;
  renamingCategory: boolean;
  onChangeRenameCatOld: (val: string) => void;
  onChangeRenameCatNew: (val: string) => void;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}

export function CategoryRenameModal({
  open,
  availableCategories,
  categoryCounts,
  renameCatOld,
  renameCatNew,
  renamingCategory,
  onChangeRenameCatOld,
  onChangeRenameCatNew,
  onConfirm,
  onClose,
}: CategoryRenameModalProps) {
  return (
    <ModalDialog
      open={open}
      title="カテゴリー名を一括変更"
      onClose={onClose}
      footer={
        <>
          <button type="button" disabled={renamingCategory} onClick={onClose}>
            キャンセル
          </button>
          <button
            type="button"
            className="primary"
            disabled={renamingCategory || !renameCatOld || renameCatNew.trim() === renameCatOld}
            onClick={() => void onConfirm()}
          >
            {renamingCategory ? '変更中...' : '一括変更を実行'}
          </button>
        </>
      }
    >
      <div className="form-grid" style={{ gap: 10 }}>
        <span className="form-label">変更元カテゴリー</span>
        <select
          aria-label="変更元カテゴリー"
          value={renameCatOld}
          onChange={(e) => {
            const nextOld = e.target.value;
            onChangeRenameCatOld(nextOld);
            onChangeRenameCatNew(nextOld);
          }}
        >
          {availableCategories.map((cat) => (
            <option key={cat} value={cat}>
              {cat} ({categoryCounts.get(cat) ?? 0}件)
            </option>
          ))}
        </select>

        <span className="form-label">変更後のカテゴリー名</span>
        <div>
          <input
            type="text"
            aria-label="変更後のカテゴリー名"
            list="rename-category-suggestions"
            placeholder="新しいカテゴリー名（空欄で解除）"
            value={renameCatNew}
            onChange={(e) => onChangeRenameCatNew(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && renameCatNew.trim() !== renameCatOld && !renamingCategory) {
                e.preventDefault();
                void onConfirm();
              }
            }}
          />
          <datalist id="rename-category-suggestions">
            {availableCategories
              .filter((c) => c !== renameCatOld)
              .map((cat) => (
                <option key={cat} value={cat} />
              ))}
          </datalist>
        </div>
      </div>

      <div className="muted" style={{ fontSize: 12, marginTop: 12, lineHeight: 1.6 }}>
        <div>
          「<strong>{renameCatOld}</strong>」が設定された{' '}
          <strong>{categoryCounts.get(renameCatOld) ?? 0} 件</strong> のセリフを更新します。
          （生成済み音声 Take には影響しません）
        </div>
        {renameCatNew.trim() === '' && (
          <div style={{ color: 'var(--warn)', marginTop: 4 }}>
            ※ 空欄にすると、該当セリフのカテゴリー設定が解除されます。
          </div>
        )}
        {renameCatNew.trim() !== '' &&
          renameCatNew.trim() !== renameCatOld &&
          availableCategories.includes(renameCatNew.trim()) && (
            <div style={{ color: 'var(--accent)', marginTop: 4 }}>
              ※ 既存のカテゴリー「<strong>{renameCatNew.trim()}</strong>」に統合されます。
            </div>
          )}
      </div>
    </ModalDialog>
  );
}
