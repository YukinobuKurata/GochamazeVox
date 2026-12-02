import { useEffect, useState } from 'react';
import { ArrowUp, FileAudio, FileCode, Folder, Image as ImageIcon } from 'lucide-react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import { ModalDialog } from './ui/ModalDialog';

interface FilePickerModalProps {
  title: string;
  kind: 'any' | 'audio' | 'speaker_inversion' | 'lora' | 'image' | 'model';
  initialDir?: string | null;
  onSelect: (path: string) => void;
  onClose: () => void;
}

export function FilePickerModal({
  title,
  kind,
  initialDir,
  onSelect,
  onClose,
}: FilePickerModalProps) {
  const { t } = useI18n();
  const [directory, setDirectory] = useState<string | null>(initialDir ?? null);
  const [parent, setParent] = useState<string | null>(null);
  const [entries, setEntries] = useState<
    Array<{ name: string; path: string; is_dir: boolean; is_lora_dir: boolean; size?: number }>
  >([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadDir = async (dir: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.browseFiles(dir, kind);
      setDirectory(res.directory);
      setParent(res.parent ?? null);
      setEntries(res.entries);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadDir(initialDir ?? null);
  }, [initialDir, kind]);

  return (
    <ModalDialog open title={title} onClose={onClose} maxWidth={700}>
      <div className="row-wrap" style={{ marginBottom: 10 }}>
        <button type="button" className="small" onClick={() => void loadDir(null)}>
          {t('filePicker.allowedRoots')}
        </button>
        {parent && (
          <button type="button" className="small" onClick={() => void loadDir(parent)}>
            <ArrowUp size={13} /> {t('filePicker.parentFolder')}
          </button>
        )}
        <span className="mono muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {directory ?? t('filePicker.selectRootPlaceholder')}
        </span>
      </div>

      {error && (
        <div className="badge badge-danger" style={{ display: 'block', padding: 8, marginBottom: 8 }}>
          {error}
        </div>
      )}

      {loading ? (
        <div className="muted" style={{ padding: 12 }}>
          {t('common.loading')}
        </div>
      ) : entries.length === 0 ? (
        <div className="muted" style={{ padding: 12 }}>
          {t('filePicker.empty')}
        </div>
      ) : (
        <table className="data-table">
          <tbody>
            {entries.map((item) => (
              <tr key={item.path}>
                <td style={{ width: 28 }}>
                  {item.is_dir ? (
                    <Folder size={15} />
                  ) : kind === 'audio' ? (
                    <FileAudio size={15} />
                  ) : kind === 'image' ? (
                    <ImageIcon size={15} />
                  ) : (
                    <FileCode size={15} />
                  )}
                </td>
                <td>
                  {item.is_dir ? (
                    <button
                      type="button"
                      className="ghost small"
                      style={{ padding: '2px 4px' }}
                      onClick={() => void loadDir(item.path)}
                    >
                      {item.name}
                      {item.is_lora_dir && <span className="badge badge-ok">LoRA</span>}
                    </button>
                  ) : (
                    <span>{item.name}</span>
                  )}
                </td>
                <td style={{ width: 126, textAlign: 'right' }}>
                  {kind === 'lora' && item.is_lora_dir ? (
                    <button
                      type="button"
                      className="small primary"
                      onClick={() => onSelect(item.path)}
                    >
                      {t('filePicker.selectLora')}
                    </button>
                  ) : !item.is_dir ? (
                    <button
                      type="button"
                      className="small primary"
                      onClick={() => onSelect(item.path)}
                    >
                      {t('common.select')}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="small"
                      onClick={() => void loadDir(item.path)}
                    >
                      {t('filePicker.open')}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ModalDialog>
  );
}
