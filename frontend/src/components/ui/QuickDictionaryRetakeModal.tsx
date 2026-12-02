import { useEffect, useMemo, useState } from 'react';
import { BookPlus, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import { useI18n } from '../../i18n';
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

export function QuickDictionaryRetakeModal({
  open,
  dcId,
  dialogueText,
  characterName,
  onClose,
  onCompleted,
  onNotify,
}: QuickDictionaryRetakeModalProps) {
  const { t, td } = useI18n();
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
    return dialogueText.split(s).join(t('modal.quickDict.convertedToken', { reading: r }));
  }, [dialogueText, surface, reading, t]);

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
      onNotify(t('modal.quickDict.allRubyAddedNotify', { count: rubyPairs.length }));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err), true);
    } finally {
      setBusy(false);
    }
  };

  const submit = async (withRetake: boolean) => {
    if (!dcId) return;
    if (!surface.trim() || !reading.trim()) {
      onNotify(t('modal.quickDict.missingFieldsError'), true);
      return;
    }
    if (scope === 'dictionary' && !selectedDictId) {
      onNotify(t('modal.quickDict.missingDictError'), true);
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
          ? t('modal.quickDict.savedWithRetakeNotify', {
              surface: surface.trim(),
              reading: reading.trim(),
            })
          : t('modal.quickDict.savedOnlyNotify', {
              surface: surface.trim(),
              reading: reading.trim(),
            }),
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
      title={t('modal.quickDict.title', { character: characterName })}
      onClose={onClose}
      maxWidth={580}
      footer={
        <>
          <button type="button" onClick={onClose} disabled={busy}>
            {t('common.cancel')}
          </button>
          <button type="button" disabled={busy} onClick={() => void submit(false)}>
            <BookPlus size={13} /> {t('modal.quickDict.saveOnlyBtn')}
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => void submit(true)}
          >
            <RefreshCw size={13} /> {t('modal.quickDict.saveAndRetakeBtn')}
          </button>
        </>
      }
    >
      <div style={{ display: 'grid', gap: 12 }}>
        <div className="dict-preview-box">
          <div className="form-label" style={{ marginBottom: 4 }}>
            {t('modal.quickDict.targetDialogueLabel')}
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
              <span className="muted">{t('modal.quickDict.convertedPreviewLabel')}</span>
              <span className="mono" style={{ color: 'var(--accent)', fontWeight: 600 }}>
                {liveConvertedPreview}
              </span>
            </div>
          )}
        </div>

        {rubyPairs.length > 0 && (
          <div className="card-subtle" style={{ padding: '8px 10px' }}>
            <div className="row" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
              <span className="form-label">{t('modal.quickDict.rubySelectLabel')}</span>
              {rubyPairs.length >= 2 && (scope === 'global' || scope === 'dictionary') && (
                <button
                  type="button"
                  className="small"
                  disabled={busy}
                  onClick={() => void submitAllRubyToGlobal()}
                >
                  <BookPlus size={11} />{' '}
                  {t('modal.quickDict.addAllRubyBtn', { count: rubyPairs.length })}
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
                    title={t('modal.quickDict.rubyChipTitle', {
                      surface: p.surface,
                      reading: p.reading,
                    })}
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
          <span className="form-label">{t('modal.quickDict.surfaceLabel')}</span>
          <input
            autoFocus
            type="text"
            placeholder={t('modal.quickDict.surfacePlaceholder')}
            value={surface}
            onChange={(e) => setSurface(e.target.value)}
          />

          <span className="form-label">{t('modal.quickDict.readingLabel')}</span>
          <input
            type="text"
            placeholder={t('modal.quickDict.readingPlaceholder')}
            value={reading}
            onChange={(e) => setReading(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                void submit(true);
              }
            }}
          />

          <span className="form-label">{t('modal.quickDict.scopeLabel')}</span>
          <div style={{ display: 'grid', gap: 6 }}>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'global'}
                onChange={() => setScope('global')}
              />
              <span>
                <strong>{t('modal.quickDict.scopeGlobalStrong')}</strong>
                {t('modal.quickDict.scopeGlobalDesc')}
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
                <span>{t('modal.quickDict.scopeSpecificDict')}</span>
              </label>
            )}
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'dialogue'}
                onChange={() => setScope('dialogue')}
              />
              <span>{t('modal.quickDict.scopeDialogue')}</span>
            </label>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="radio"
                name="override-scope"
                checked={scope === 'dialogue_character'}
                onChange={() => setScope('dialogue_character')}
              />
              <span>{t('modal.quickDict.scopeDialogueChar', { character: characterName })}</span>
            </label>
          </div>

          {scope === 'dictionary' && (
            <>
              <span className="form-label">{t('modal.quickDict.targetDictLabel')}</span>
              <select
                value={selectedDictId}
                onChange={(e) => setSelectedDictId(e.target.value)}
              >
                {dictionaries.map((d) => (
                  <option key={d.id} value={d.id}>
                    {t('modal.quickDict.dictOption', {
                      name: d.name,
                      scope: td(`modal.quickDict.scope.${d.scope}`, d.scope),
                    })}
                  </option>
                ))}
              </select>
            </>
          )}

          {(scope === 'global' || scope === 'dictionary') && (
            <>
              <span className="form-label">{t('modal.quickDict.matchTypeLabel')}</span>
              <select
                value={matchType}
                onChange={(e) =>
                  setMatchType(e.target.value as 'exact' | 'word_boundary' | 'case_insensitive')
                }
              >
                <option value="exact">{t('modal.quickDict.matchExact')}</option>
                <option value="word_boundary">{t('modal.quickDict.matchWordBoundary')}</option>
                <option value="case_insensitive">{t('modal.quickDict.matchCaseInsensitive')}</option>
              </select>
            </>
          )}
        </div>
      </div>
    </ModalDialog>
  );
}
