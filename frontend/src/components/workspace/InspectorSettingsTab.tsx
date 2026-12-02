import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import type { NotifyFn } from '../../hooks/useToast';
import type { useWorkspaceInspector } from '../../hooks/useWorkspaceInspector';
import type {
  Character,
  DiagnosticsResponse,
  Dialogue,
  EffectiveConfig,
  ReadingOverrideRecord,
} from '../../types/api';
import { insertRubyTemplate, insertTextAtCursor, speedToDurationScale } from '../../utils/format';
import { EmojiPalettePicker } from '../ui/EmojiPalettePicker';
import { EffectivePreviewPanel } from './EffectivePreviewPanel';
import type { FlatRow } from './types';

interface InspectorSettingsTabProps {
  selectedProjectId: string | null;
  activeRow: FlatRow;
  activeChar: Character | null;
  activeRowRubyPairsCount: number;
  dialogues: Dialogue[];
  dialogueOrderMap: Map<string, number>;
  availableCategories: string[];
  categoryCounts: Map<string, number>;
  diagnostics: DiagnosticsResponse | null;
  effective: EffectiveConfig | null;
  readingOverrides: ReadingOverrideRecord[];
  skipLoraOnce: boolean;
  inspector: ReturnType<typeof useWorkspaceInspector>;
  onNormalizeDialogueIds: () => Promise<void>;
  onEnqueueSelected: (ids?: string[], opts?: { useLora?: boolean; numCandidates?: number }) => Promise<void>;
  onOpenStalenessModal: () => void;
  onOpenReadingModal: () => void;
  loadDialogues: (pid: string | null) => Promise<void>;
  loadInspector: (dcId: string | null) => Promise<void>;
  onNotify: NotifyFn;
}

export function InspectorSettingsTab({
  selectedProjectId,
  activeRow,
  activeChar,
  activeRowRubyPairsCount,
  dialogues,
  dialogueOrderMap,
  availableCategories,
  categoryCounts,
  diagnostics,
  effective,
  readingOverrides,
  skipLoraOnce,
  inspector,
  onNormalizeDialogueIds,
  onEnqueueSelected,
  onOpenStalenessModal,
  onOpenReadingModal,
  loadDialogues,
  loadInspector,
  onNotify,
}: InspectorSettingsTabProps) {
  const [categoryComboOpen, setCategoryComboOpen] = useState(false);
  const categoryComboRef = useRef<HTMLDivElement | null>(null);
  const editTextRef = useRef<HTMLTextAreaElement | null>(null);
  const editTtsTextRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!categoryComboOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (categoryComboRef.current && !categoryComboRef.current.contains(e.target as Node)) {
        setCategoryComboOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setCategoryComboOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [categoryComboOpen]);

  const numericEditSpeed = Number(inspector.editSpeed) || 1.0;
  const speedSliderStyle = {
    '--attr-min': 0.6,
    '--attr-max': 1.6,
    '--control-value': Math.min(1.6, Math.max(0.6, numericEditSpeed)),
  } as CSSProperties;

  return (
    <>
      <div className="card">
        <div className="form-grid">
          <span className="form-label">台本ID（固定）</span>
          <div className="row-wrap" style={{ gap: 6 }}>
            <input
              type="text"
              className="mono"
              style={{ width: 120 }}
              value={inspector.editExternalId}
              onChange={(e) => {
                inspector.setEditExternalId(e.target.value);
                inspector.markDirty();
              }}
            />
            <span className="muted" style={{ fontSize: 11 }}>
              現在の順番: #{dialogueOrderMap.get(activeRow.dialogue.id) ?? 1}
            </span>
            {dialogues.some(
              (d) =>
                /^\d+$/.test((d.external_id ?? '').trim()) &&
                (d.external_id ?? '').trim().length < 4,
            ) && (
              <button
                type="button"
                className="small"
                title="このプロジェクト内の4桁未満の数値ID（例: 3, 12）をすべて4桁ゼロ埋め（0003, 0012）へ揃えます"
                onClick={() => void onNormalizeDialogueIds()}
              >
                数値IDを4桁統一
              </button>
            )}
          </div>

          <span className="form-label">カテゴリー</span>
          <div className="category-combo" ref={categoryComboRef}>
            <div className="category-combo-input-wrap">
              <input
                type="text"
                aria-label="セリフカテゴリー"
                placeholder="例：導入・解説・セリフ（任意）"
                style={{ width: '100%', paddingRight: 26 }}
                value={inspector.editCategory}
                onFocus={() => setCategoryComboOpen(true)}
                onClick={() => setCategoryComboOpen(true)}
                onChange={(e) => {
                  inspector.setEditCategory(e.target.value);
                  inspector.markDirty();
                  setCategoryComboOpen(true);
                }}
              />
              <button
                type="button"
                className="category-combo-toggle"
                aria-label="カテゴリー候補を表示"
                aria-expanded={categoryComboOpen}
                tabIndex={-1}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => setCategoryComboOpen((o) => !o)}
              >
                <ChevronDown size={13} />
              </button>
            </div>
            {categoryComboOpen &&
              (availableCategories.length > 0 || inspector.editCategory.trim() !== '') && (
                <div className="category-combo-menu" role="listbox" aria-label="既存カテゴリー候補">
                  {availableCategories.map((cat) => {
                    const isCurrent = inspector.editCategory.trim() === cat;
                    return (
                      <button
                        key={cat}
                        type="button"
                        role="option"
                        aria-selected={isCurrent}
                        className={`category-combo-option ${isCurrent ? 'selected' : ''}`}
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => {
                          if (inspector.editCategory !== cat) {
                            inspector.setEditCategory(cat);
                            inspector.markDirty();
                          }
                          setCategoryComboOpen(false);
                        }}
                      >
                        <span className="row" style={{ gap: 6, minWidth: 0 }}>
                          <span style={{ width: 12, display: 'inline-flex' }}>
                            {isCurrent ? <Check size={12} /> : null}
                          </span>
                          <span className="truncate">{cat}</span>
                        </span>
                        <span className="muted" style={{ fontSize: 10.5 }}>
                          {categoryCounts.get(cat) ?? 0}件
                        </span>
                      </button>
                    );
                  })}
                  {inspector.editCategory.trim() !== '' && (
                    <button
                      type="button"
                      role="option"
                      aria-selected={false}
                      className="category-combo-option category-combo-clear"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => {
                        inspector.setEditCategory('');
                        inspector.markDirty();
                        setCategoryComboOpen(false);
                      }}
                    >
                      <span>（カテゴリーを解除）</span>
                    </button>
                  )}
                </div>
              )}
          </div>

          <span className="form-label">プリセット</span>
          <select
            value={inspector.editPresetId}
            onChange={(e) => {
              inspector.setEditPresetId(e.target.value);
              inspector.markDirty();
            }}
          >
            {(activeChar?.presets ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.base_model.split('/').pop()})
              </option>
            ))}
          </select>

          <span className="form-label">字幕・表示本文</span>
          <div>
            <textarea
              ref={editTextRef}
              rows={2}
              style={{ width: '100%' }}
              value={inspector.editText}
              onChange={(e) => {
                inspector.setEditText(e.target.value);
                inspector.markDirty();
              }}
            />
            <div className="row" style={{ justifyContent: 'space-between', marginTop: 4, gap: 6 }}>
              <span className="muted" style={{ fontSize: 10.5 }}>
                ルビ記法：<code className="mono">|赤い花《レッドフラワー》</code>（音声は《》内のみ発話）
              </span>
              <div className="row" style={{ gap: 4, flexShrink: 0 }}>
                <button
                  type="button"
                  className="small"
                  onClick={() =>
                    insertRubyTemplate(editTextRef.current, inspector.editText, (next) => {
                      inspector.setEditText(next);
                      inspector.markDirty();
                    })
                  }
                >
                  |ルビ挿入《》
                </button>
                <EmojiPalettePicker
                  emojis={diagnostics?.style_emojis}
                  align="right"
                  onInsert={(emoji) =>
                    insertTextAtCursor(editTextRef.current, inspector.editText, emoji, (next) => {
                      inspector.setEditText(next);
                      inspector.markDirty();
                    })
                  }
                />
              </div>
            </div>
          </div>

          <span className="form-label">手動読み上げ文</span>
          <div className="row" style={{ gap: 4 }}>
            <input
              ref={editTtsTextRef}
              type="text"
              style={{ flex: 1 }}
              placeholder="空欄なら字幕本文を使用（字幕に絵文字を出したくない場合はこちらへ挿入）"
              value={inspector.editTtsText}
              onChange={(e) => {
                inspector.setEditTtsText(e.target.value);
                inspector.markDirty();
              }}
            />
            <EmojiPalettePicker
              emojis={diagnostics?.style_emojis}
              align="right"
              onInsert={(emoji) =>
                insertTextAtCursor(editTtsTextRef.current, inspector.editTtsText, emoji, (next) => {
                  inspector.setEditTtsText(next);
                  inspector.markDirty();
                })
              }
            />
          </div>

          <span className="form-label">ユーザー辞書</span>
          <div className="row-wrap">
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={inspector.editDictEnabled}
                onChange={(e) => {
                  inspector.setEditDictEnabled(e.target.checked);
                  inspector.markDirty();
                }}
              />
              辞書適用ON
            </label>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={inspector.editApplyToManual}
                onChange={(e) => {
                  inspector.setEditApplyToManual(e.target.checked);
                  inspector.markDirty();
                }}
              />
              手動読み文にも適用
            </label>
          </div>

          <span className="form-label">Caption方式</span>
          <select
            value={inspector.editCaptionMode}
            onChange={(e) => {
              inspector.setEditCaptionMode(e.target.value);
              inspector.markDirty();
            }}
          >
            <option value="preset_plus_character_line">基本 + セリフ固有を追加</option>
            <option value="preset_only">キャラクター基本Captionのみ</option>
            <option value="preset_plus_dialogue">基本 + セリフ共通を追加</option>
            <option value="override">セリフ固有で完全上書き</option>
            <option value="none">Captionを使用しない</option>
          </select>

          <span className="form-label">セリフ固有Caption</span>
          <textarea
            rows={2}
            placeholder="例：驚きながら、少し早口で話す。"
            value={inspector.editCaption}
            onChange={(e) => {
              inspector.setEditCaption(e.target.value);
              inspector.markDirty();
            }}
          />

          <span className="form-label">長さ制御（生成時）</span>
          <div>
            <select
              value={inspector.editDurationMode}
              onChange={(e) => {
                inspector.setEditDurationMode(e.target.value);
                inspector.markDirty();
              }}
            >
              <option value="">
                プリセット継承（実効:{' '}
                {effective?.duration_mode === 'seconds'
                  ? `目標${effective.seconds ?? '-'}s`
                  : effective?.duration_mode === 'speed'
                    ? `話速${effective.speed.toFixed(2)}x`
                    : '自動'}
                ）
              </option>
              <option value="auto">自動（モデル推定）</option>
              <option value="speed">生成時話速倍率 (duration_scale)</option>
              <option value="seconds">生成時目標音声長（秒）で固定指定</option>
            </select>
            <div className="muted" style={{ fontSize: 10.5, marginTop: 3 }}>
              ※ 生成時設定は Take 生成に適用されます。生成済み音声の調整は Take 一覧の「話速加工」、試聴のみの変更は下部ドックの再生速度で行えます。
            </div>
          </div>

          {inspector.editDurationMode === 'speed' && (
            <>
              <span className="form-label">生成時話速倍率</span>
              <div>
                <div className="row">
                  <input
                    type="range"
                    className="studio-range"
                    min="0.6"
                    max="1.6"
                    step="0.05"
                    value={numericEditSpeed}
                    style={speedSliderStyle}
                    onChange={(e) => {
                      inspector.setEditSpeed(e.target.value);
                      inspector.markDirty();
                    }}
                  />
                  <input
                    type="number"
                    step="0.05"
                    min="0.5"
                    max="2.0"
                    value={inspector.editSpeed}
                    onChange={(e) => {
                      inspector.setEditSpeed(e.target.value);
                      inspector.markDirty();
                    }}
                    style={{ width: 60 }}
                  />
                  <span className="mono muted">scale={speedToDurationScale(numericEditSpeed)}</span>
                </div>
                <div className="speed-pills" style={{ marginTop: 4 }}>
                  {[0.8, 0.9, 1.0, 1.1, 1.2, 1.35].map((sp) => (
                    <button
                      key={sp}
                      type="button"
                      className={`speed-pill ${Math.abs(numericEditSpeed - sp) < 1e-4 ? 'active' : ''}`}
                      onClick={() => {
                        inspector.setEditSpeed(String(sp));
                        inspector.markDirty();
                      }}
                    >
                      {sp.toFixed(2)}x
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          {inspector.editDurationMode === 'seconds' && (
            <>
              <span className="form-label">目標音声長（秒）</span>
              <div>
                <div className="row" style={{ gap: 6 }}>
                  <input
                    type="number"
                    step="0.1"
                    min="0.5"
                    max="30"
                    style={{ width: 92 }}
                    value={inspector.editTargetSec}
                    onChange={(e) => {
                      inspector.setEditTargetSec(e.target.value);
                      inspector.markDirty();
                    }}
                  />
                  <span className="muted" style={{ fontSize: 11 }}>
                    秒（推奨目安:{' '}
                    {Math.max(
                      0.6,
                      Math.round((inspector.editText.replace(/\s+/g, '').length / 8) * 10) / 10,
                    ).toFixed(1)}
                    〜
                    {Math.max(
                      1.2,
                      Math.round((inspector.editText.replace(/\s+/g, '').length / 4) * 10) / 10,
                    ).toFixed(1)}
                    秒）
                  </span>
                </div>
                {diagnostics?.worker_probe &&
                  diagnostics.worker_probe.has_length_check === false && (
                    <div className="muted" style={{ fontSize: 10.5, marginTop: 3 }}>
                      ※ 現在のローカル Irodori-TTS には自動音声長検証（length_check）が未収録のため、生成後に実測秒数と聴感でご確認ください。
                    </div>
                  )}
              </div>
            </>
          )}
        </div>
      </div>

      {effective && (
        <EffectivePreviewPanel
          selectedProjectId={selectedProjectId}
          activeRow={activeRow}
          activeRowRubyPairsCount={activeRowRubyPairsCount}
          effective={effective}
          readingOverrides={readingOverrides}
          skipLoraOnce={skipLoraOnce}
          onEnqueueSelected={onEnqueueSelected}
          onOpenStalenessModal={onOpenStalenessModal}
          onOpenReadingModal={onOpenReadingModal}
          loadDialogues={loadDialogues}
          loadInspector={loadInspector}
          onNotify={onNotify}
        />
      )}
    </>
  );
}
