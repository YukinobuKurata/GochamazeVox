import { useI18n } from '../../i18n';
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
  const { t } = useI18n();

  return (
    <ModalDialog
      open={open}
      title={t('workspace.categoryRename.title')}
      onClose={onClose}
      footer={
        <>
          <button type="button" disabled={renamingCategory} onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button
            type="button"
            className="primary"
            disabled={renamingCategory || !renameCatOld || renameCatNew.trim() === renameCatOld}
            onClick={() => void onConfirm()}
          >
            {renamingCategory
              ? t('workspace.categoryRename.submitting')
              : t('workspace.categoryRename.submit')}
          </button>
        </>
      }
    >
      <div className="form-grid" style={{ gap: 10 }}>
        <span className="form-label">{t('workspace.categoryRename.sourceLabel')}</span>
        <select
          aria-label={t('workspace.categoryRename.sourceLabel')}
          value={renameCatOld}
          onChange={(e) => {
            const nextOld = e.target.value;
            onChangeRenameCatOld(nextOld);
            onChangeRenameCatNew(nextOld);
          }}
        >
          {availableCategories.map((cat) => (
            <option key={cat} value={cat}>
              {t('workspace.categoryRename.optionWithCount', {
                category: cat,
                count: categoryCounts.get(cat) ?? 0,
              })}
            </option>
          ))}
        </select>

        <span className="form-label">{t('workspace.categoryRename.targetLabel')}</span>
        <div>
          <input
            type="text"
            aria-label={t('workspace.categoryRename.targetLabel')}
            list="rename-category-suggestions"
            placeholder={t('workspace.categoryRename.targetPlaceholder')}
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
          {t('workspace.categoryRename.summary', {
            category: renameCatOld,
            count: categoryCounts.get(renameCatOld) ?? 0,
          })}
        </div>
        {renameCatNew.trim() === '' && (
          <div style={{ color: 'var(--warn)', marginTop: 4 }}>
            {t('workspace.categoryRename.clearWarning')}
          </div>
        )}
        {renameCatNew.trim() !== '' &&
          renameCatNew.trim() !== renameCatOld &&
          availableCategories.includes(renameCatNew.trim()) && (
            <div style={{ color: 'var(--accent)', marginTop: 4 }}>
              {t('workspace.categoryRename.mergeNotice', { category: renameCatNew.trim() })}
            </div>
          )}
      </div>
    </ModalDialog>
  );
}
