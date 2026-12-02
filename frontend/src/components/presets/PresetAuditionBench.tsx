import { useRef } from 'react';
import { ChevronDown, ChevronUp, Mic } from 'lucide-react';
import { mediaUrl } from '../../api/client';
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
}: PresetAuditionBenchProps) {
  const previewTextRef = useRef<HTMLTextAreaElement | null>(null);

  return (
    <div className={`pane presets-preview-pane ${previewCollapsed ? 'collapsed' : ''}`}>
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <strong>試し読み＆参照比較ベンチ</strong>
        <button
          type="button"
          className="small ghost"
          title={previewCollapsed ? '試し読みベンチを展開' : '試し読みベンチを最小化'}
          onClick={onToggleCollapse}
        >
          {previewCollapsed ? (
            <>
              <ChevronUp size={12} /> 展開
            </>
          ) : (
            <>
              <ChevronDown size={12} /> 最小化
            </>
          )}
        </button>
      </div>
      {!previewCollapsed && (
        <div className="scroll-area">
          {!selectedChar || !selectedPreset ? (
            <div className="muted" style={{ fontSize: 12 }}>
              キャラクターとプリセットを選択すると、ここで参照音声の試聴と試し読み生成ができます。
            </div>
          ) : (
            <>
              <div className="card">
                <div className="card-title">
                  <span>試し読みテスト生成（ルビ対応）</span>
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
                  placeholder="試し読みするセリフを入力...（例：|赤い花《レッドフラワー》）"
                />
                <button
                  type="button"
                  className="primary"
                  style={{ width: '100%' }}
                  disabled={previewRunning}
                  onClick={() => void onRunPreview()}
                >
                  <Mic size={13} />{' '}
                  {previewRunning ? '保存して生成中...' : '設定を保存して試し読み生成'}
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
              </div>

              <div className="card">
                <div className="card-title">参照音声の聴き比べ</div>
                {refAudioPaths.length === 0 ? (
                  <div className="muted" style={{ fontSize: 12 }}>
                    参照音声が未設定です。中央の「参照...」から WAV ファイルを選択するとここで試聴できます。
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
