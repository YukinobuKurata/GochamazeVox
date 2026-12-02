import { useEffect, useMemo, useState } from 'react';
import { BookPlus, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import type { DictionaryInfo } from '../../types/api';
import { extractRubyPairs } from '../../utils/format';
import { ModalDialog } from './ModalDialog';
import { RubyText } from './RubyText';

interface QuickDictionaryRetakeModalProps {
  open: boolean;
  dcId: string | null;
  dialogueText: string;
  characterName: string;
  onClose: () => void;
  onCompleted: (retakeQueued: boolean) => Promise<void>;
  onNotify: (msg: string, isError?: boolean) => void;
}

const SCOPE_LABELS: Record<string, string> = {
  global: '共通',
  domain: '分野別',
  character: 'キャラ専用',
  project: 'プロジェクト専用',
};

export function QuickDictionaryRetakeModal({
  open,
  dcId,
  dialogueText,
  characterName,
  onClose,
  onCompleted,
  onNotify,
}: QuickDictionaryRetakeModalProps) {
  const [surface, setSurface] = useState('');
  const [reading, setReading] = useState('');
  const [scope, setScope] = useState<'global' | 'dictionary' | 'dialogue' | 'dialogue_character'>(
    'global',
  );
  const [dictionaries, setDictionaries] = useState<DictionaryInfo[]>([]);
  const [selectedDictId, setSelectedDictId] = useState<string>('');
  const [matchType, setMatchType] = useState<'exact' | 'word_boundary' | 'case_insensitive'>('exact');
  const [busy, setBusy] = useState(false);

  const rubyPairs = useMemo(() => extractRubyPairs(dialogueText), [dialogueText]);

  useEffect(() => {
    if (open) {
      void api
        .listDictionaries()
        .then((list) => {
          setDictionaries(list);
          const nonGlobal = list.find((d) => d.scope !== 'global') ?? list[0];
          if (nonGlobal) setSelectedDictId(nonGlobal.id);
        })
        .catch(() => {});

      const selected = window.getSelection()?.toString().trim() ?? '';
      const matchedRuby = selected
        ? rubyPairs.find((p) => p.surface === selected || selected.includes(p.surface))
        : undefined;
      if (matchedRuby) {
        setSurface(matchedRuby.surface);
        setReading(matchedRuby.reading);
      } else if (selected && selected.length <= 40) {
        setSurface(selected);
        setReading('');
      } else if (rubyPairs.length > 0) {
        setSurface(rubyPairs[0].surface);
        setReading(rubyPairs[0].reading);
      } else {
        setSurface('');
        setReading('');
      }
      setScope('global');
    }
  }, [open, dcId, rubyPairs]);

  // Instant client-side conversion preview before saving
  const liveConvertedPreview = useMemo(() => {
    const s = surface.trim();
    const r = reading.trim();
    if (!s || !r) return null;
    if (!dialogueText.includes(s)) return null;
    return dialogueText.split(s).join(`【${r}】`);
  }, [dialogueText, surface, reading]);

  const submitAllRubyToGlobal = async () => {
    if (!dcId || rubyPairs.length === 0) return;
    setBusy(true);
    try {
      for (const pair of rubyPairs) {
        await api.createReadingOverride(dcId, {
          surface: pair.surface,
          reading: pair.reading,
          scope: scope === 'dictionary' ? 'dictionary' : 'global',
          dictionary_id: scope === 'dictionary' ? selectedDictId : null,
          match_type: matchType,
        });
      }
      await onCompleted(false);
      onClose();
      onNotify(`セリフ内のルビ ${rubyPairs.length} 件を辞書へ登録しました。`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const submit = async (withRetake: boolean) => {
    if (!dcId) return;
    if (!surface.trim() || !reading.trim()) {
      onNotify('誤読された表記と、正しい読み（ひらがな・カタカナ）を入力してください。', true);
      return;
    }
    if (scope === 'dictionary' && !selectedDictId) {
      onNotify('登録先の辞書を選択してください。', true);
      return;
    }
    setBusy(true);
    try {
      await api.createReadingOverride(dcId, {
        override_type: 'replace',
        surface: surface.trim(),
        reading: reading.trim(),
        scope,
        dictionary_id: scope === 'dictionary' ? selectedDictId : null,
        match_type: matchType,
      });
      if (withRetake) {
        await api.retake(dcId, {
          seed_mode: 'new',
          use_latest_preset: true,
          num_candidates: 1,
        });
      }
      await onCompleted(withRetake);
      onClose();
      onNotify(
        withRetake
          ? `「${surface.trim()} → ${reading.trim()}」を登録し、リテイクをキューに追加しました。`
          : `「${surface.trim()} → ${reading.trim()}」を登録しました。`,
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      title={`読み修正＆即リテイク（${characterName}）`}
      onClose={onClose}
      maxWidth={580}
      footer={
        <>
          <button type="button" onClick={onClose} disabled={busy}>
            キャンセル
          </button>
          <button type="button" disabled={busy} onClick={() => void submit(false)}>
            <BookPlus size={13} /> 読みだけ保存
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => void submit(true)}
          >
            <RefreshCw size={13} /> 保存してすぐリテイク
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        <div className="dict-preview-box">
          <div className="form-label" style={{ marginBottom: 4 }}>
            対象セリフ（字幕本文はそのまま保持されます）
          </div>
          <div>
            <RubyText text={dialogueText} />
          </div>
          {liveConvertedPreview && (
            <div
              style={{
                marginTop: 6,
                paddingTop: 6,
                borderTop: '1px dashed var(--border)',
                fontSize: 12,
              }}
            >
              <span className="muted">登録後の変換イメージ：</span>
              <span className="mono" style={{ color: 'var(--accent)', fontWeight: 600 }}>
                {liveConvertedPreview}
              </span>
            </div>
          )}
        </div>

        {rubyPairs.length > 0 && (
          <div className="card-subtle" style={{ padding: '8px 10px' }}>
            <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
              <span className="form-label">
                このセリフ内のルビから選択（クリックで表記・読みを入力）
              </span>
              {rubyPairs.length >= 2 && (scope === 'global' || scope === 'dictionary') && (
                <button
                  type="button"
                  className="small"
                  disabled={busy}
                  onClick={() => void submitAllRubyToGlobal()}
                >
                  <BookPlus size={11} /> {rubyPairs.length}件すべて辞書へ登録
                </button>
              )}
            </div>
            <div className="emoji-strip">
              {rubyPairs.map((p) => {
                const active = surface === p.surface && reading === p.reading;
                return (
                  <button
                    key={`${p.surface}-${p.reading}`}
                    type="button"
                    className={`emoji-btn ${active ? 'primary' : ''}`}
                    title={`表記「${p.surface}」・読み「${p.reading}」を入力欄へセット`}
                    onClick={() => {
                      setSurface(p.surface);
                      setReading(p.reading);
                    }}
                  >
                    {p.surface} → {p.reading}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="form-grid">
          <span className="form-label">誤読された表記 *</span>
          <input
            autoFocus
            type="text"
            placeholder="例：役小角 / 大仏殿 / LoRA"
            value={surface}
            onChange={(e) => setSurface(e.target.value)}
          />

          <span className="form-label">正しい読み *</span>
          <input
            type="text"
            placeholder="例：えんのおづぬ / だいぶつでん / ローラ"
            value={reading}
            onChange={(e) => setReading(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                void submit(true);
              }
            }}
          />

          <span className="form-label">反映範囲</span>
          <div style={{ display: 'grid', gap: 6 }}>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'global'}
                onChange={() => setScope('global')}
              />
              <span>
                <strong>共通辞書へ登録</strong>（おすすめ・全プロジェクトに適用）
              </span>
            </label>
            {dictionaries.length > 1 && (
              <label className="row" style={{ cursor: 'pointer' }}>
                <input
                  type="radio"
                  name="override-scope"
                  checked={scope === 'dictionary'}
                  onChange={() => setScope('dictionary')}
                />
                <span>指定の辞書へ登録（分野別・プロジェクト専用・キャラ専用）</span>
              </label>
            )}
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'dialogue'}
                onChange={() => setScope('dialogue')}
              />
              <span>このセリフだけ上書き（全キャラクター共通 / Tier 2）</span>
            </label>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'dialogue_character'}
                onChange={() => setScope('dialogue_character')}
              />
              <span>このセリフの「{characterName}」だけ一時上書き（最優先 / Tier 1）</span>
            </label>
          </div>

          {scope === 'dictionary' && (
            <>
              <span className="form-label">登録先辞書</span>
              <select
                value={selectedDictId}
                onChange={(e) => setSelectedDictId(e.target.value)}
              >
                {dictionaries.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}（{SCOPE_LABELS[d.scope] ?? d.scope}）
                  </option>
                ))}
              </select>
            </>
          )}

          {(scope === 'global' || scope === 'dictionary') && (
            <>
              <span className="form-label">一致方式</span>
              <select
                value={matchType}
                onChange={(e) =>
                  setMatchType(e.target.value as 'exact' | 'word_boundary' | 'case_insensitive')
                }
              >
                <option value="exact">完全一致（日本語標準）</option>
                <option value="word_boundary">英単語境界（AI・LoRA等の英単語向け）</option>
                <option value="case_insensitive">大文字小文字を区別しない</option>
              </select>
            </>
          )}
        </div>
      </div>
    </ModalDialog>
  );
}
