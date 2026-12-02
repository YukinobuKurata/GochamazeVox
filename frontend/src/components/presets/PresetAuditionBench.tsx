import { useRef } from 'react';
import { ChevronDown, ChevronUp, FolderOpen, Mic } from 'lucide-react';
import { mediaUrl } from '../../api/client';
import { useI18n } from '../../i18n';
import type { Character, CharacterPreset, DiagnosticsResponse } from '../../types/api';
import { insertTextAtCursor } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';
import { StudioAudioPlayer } from '../ui/StudioAudioPlayer';

interface PresetAuditionBenchProps {
  selectedChar: Character | null;
  selectedPreset: CharacterPreset | null;
  refAudioPaths: string[];
  diagnostics: DiagnosticsResponse | null;
  previewCollapsed: boolean;
  onToggleCollapse: () => void;
  previewText: string;
  onPreviewTextChange: (text: string) => void;
  previewRunning: boolean;
  previewAudioPath: string | null;
  previewMeta: string;
  onRunPreview: () => Promise<void>;
  onOpenPreviewFolder: () => Promise<void>;
}

export function PresetAuditionBench({
  selectedChar,
  selectedPreset,
  refAudioPaths,
  diagnostics,
  previewCollapsed,
  onToggleCollapse,
  previewText,
  onPreviewTextChange,
  previewRunning,
  previewAudioPath,
  previewMeta,
  onRunPreview,
  onOpenPreviewFolder,
}: PresetAuditionBenchProps) {
  const { t } = useI18n();
  const previewTextRef = useRef<HTMLTextAreaElement | null>(null);

  return (
    <div className={`pane presets-preview-pane ${previewCollapsed ? 'collapsed' : ''}`}>
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <strong>{t('presets.audition.title')}</strong>
        <button
          type="button"
          className="small ghost"
          title={
            previewCollapsed
              ? t('presets.audition.expandTitle')
              : t('presets.audition.collapseTitle')
          }
          onClick={onToggleCollapse}
        >
          {previewCollapsed ? (
            <>
              <ChevronUp size={12} /> {t('presets.audition.expand')}
            </>
          ) : (
            <>
              <ChevronDown size={12} /> {t('presets.audition.collapse')}
            </>
          )}
        </button>
      </div>
      {!previewCollapsed && (
        <div className="scroll-area">
          {!selectedChar || !selectedPreset ? (
            <div className="muted" style={{ fontSize: 12 }}>
              {t('presets.audition.emptyState')}
            </div>
          ) : (
            <>
              <div className="card">
                <div className="card-title">
                  <span>{t('presets.audition.testGenTitle')}</span>
                  <EmojiPalettePicker
                    emojis={diagnostics?.style_emojis}
                    align="right"
                    onInsert={(emoji) =>
                      insertTextAtCursor(
                        previewTextRef.current,
                        previewText,
                        emoji,
                        onPreviewTextChange,
                      )
                    }
                  />
                </div>
                <textarea
                  ref={previewTextRef}
                  rows={2}
                  style={{ width: '100%', marginBottom: 8 }}
                  value={previewText}
                  onChange={(e) => onPreviewTextChange(e.target.value)}
                  placeholder={t('presets.audition.textPlaceholder')}
                />
                <button
                  type="button"
                  className="primary"
                  style={{ width: '100%' }}
                  disabled={previewRunning}
                  onClick={() => void onRunPreview()}
                >
                  <Mic size={13} />{' '}
                  {previewRunning ? t('presets.audition.running') : t('presets.audition.runBtn')}
                </button>
                {previewAudioPath && (
                  <div style={{ marginTop: 10 }}>
                    <StudioAudioPlayer
                      src={mediaUrl(previewAudioPath)}
                      label={previewMeta}
                      autoPlay
                      showPlaybackRate
                    />
                  </div>
                )}
                <div
                  className="row"
                  style={{
                    marginTop: 8,
                    paddingTop: 8,
                    borderTop: '1px solid var(--border)',
                    justifyContent: 'space-between',
                    gap: 6,
                  }}
                >
                  <span
                    className="mono muted"
                    style={{
                      fontSize: 10.5,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      flex: 1,
                    }}
                    title={previewAudioPath || diagnostics?.previews_dir || ''}
                  >
                    {diagnostics?.previews_dir ?? 'user-data/cache/previews'}
                  </span>
                  <button
                    type="button"
                    className="small"
                    style={{ flexShrink: 0 }}
                    disabled={!previewAudioPath && !diagnostics?.previews_dir}
                    title={
                      previewAudioPath
                        ? t('presets.audition.openFileTitle')
                        : t('presets.audition.openFolderTitle')
                    }
                    onClick={() => void onOpenPreviewFolder()}
                  >
                    <FolderOpen size={12} /> {t('common.openFolder')}
                  </button>
                </div>
                <div className="muted" style={{ fontSize: 10.5, marginTop: 4 }}>
                  {t('presets.audition.cacheNote')}
                </div>
              </div>

              <div className="card">
                <div className="card-title">{t('presets.audition.refCompareTitle')}</div>
                {refAudioPaths.length === 0 ? (
                  <div className="muted" style={{ fontSize: 12 }}>
                    {t('presets.audition.refEmpty')}
                  </div>
                ) : (
                  <div style={{ display: 'grid', gap: 8 }}>
                    {refAudioPaths.map((p, idx) => (
                      <div key={`${p}-${idx}`}>
                        <div
                          className="mono muted"
                          style={{
                            fontSize: 11,
                            marginBottom: 4,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            whiteSpace: 'nowrap',
                          }}
                          title={p}
                        >
                          {p.split(/[\\/]/).pop()}
                        </div>
                        <StudioAudioPlayer src={mediaUrl(p)} compact />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
