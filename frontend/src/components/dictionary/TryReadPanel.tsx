import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { dictionaries, type AppliedText, type Dictionary, type Entry } from '../../api/dictionaries'
import { getSettings } from '../../api/settings'
import { speakers, type SpeakerSummary } from '../../api/speakers'
import { useI18n, type MessageKey } from '../../i18n'
import { TrialResults } from '../trials/TrialResults'
import { useTrials } from '../trials/useTrials'

export const TRY_READ_LIMIT = 500
const VOICE_KEY = 'gochamazevox.try-read-voice'
const PREVIEW_DELAY_MS = 250

function previousVoice(): string | null {
  try { return localStorage.getItem(VOICE_KEY) } catch { return null }
}

function voiceOptions(registered: SpeakerSummary[]) {
  return registered.flatMap((speaker) => {
    const groups = speaker.voice_mode === 'reference' ? speaker.ref_sets : [undefined]
    return groups.map((group) => ({ speaker, group, key: JSON.stringify([speaker.id, group]) }))
  })
}

function HighlightedText({ value }: { value: AppliedText }) {
  const chars = Array.from(value.text)
  let offset = 0
  const chunks = value.spans.map(([start, end]) => {
    const plain = chars.slice(offset, start).join('')
    offset = end
    return <span key={start}>{plain}<mark>{chars.slice(start, end).join('')}</mark></span>
  })
  return <p className="dict-trial-preview">{chunks}{chars.slice(offset).join('')}</p>
}

export function TryReadPanel({ item, text, onTextChange, entries }: {
  item: Dictionary; text: string; onTextChange: (text: string) => void; entries: Entry[]
}) {
  const { t } = useI18n()
  const state = useTrials({ kind: 'try_read', dictionary_id: item.id })
  const [registered, setRegistered] = useState<SpeakerSummary[]>()
  const [voiceKey, setVoiceKey] = useState<string>()
  const [location, setLocation] = useState<'local' | 'colab'>()
  const [voiceError, setVoiceError] = useState<MessageKey>()
  const [locationError, setLocationError] = useState<MessageKey>()
  const [preview, setPreview] = useState<AppliedText>()
  const [previewError, setPreviewError] = useState<MessageKey>()
  const submitting = useRef(false)
  const voices = voiceOptions(registered ?? [])
  const ownVoice = (item.kind === 'character' && item.owner_id)
    ? voices.find(({ speaker, group }) => speaker.id === item.owner_id && group === (speaker.default_ref_set ?? undefined))
      ?? voices.find(({ speaker }) => speaker.id === item.owner_id)
    : undefined
  const voice = voices.find(({ key }) => key === voiceKey) ?? ownVoice ?? voices[0]
  const tooLong = Array.from(text).length > TRY_READ_LIMIT

  useEffect(() => {
    let active = true
    void speakers.list().then((rows) => {
      if (!active) return
      setRegistered(rows)
      if (item.kind !== 'character') setVoiceKey(previousVoice() ?? undefined)
    }).catch((err: unknown) => {
      if (active) setVoiceError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    })
    void getSettings().then((settings) => {
      if (active) setLocation(settings.generation_location ?? 'local')
    }).catch((err: unknown) => {
      if (active) setLocationError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    })
    return () => { active = false }
  }, [item.kind])

  useEffect(() => {
    setPreview(undefined)
    setPreviewError(undefined)
    if (tooLong || !text.trim()) return
    let active = true
    const timer = window.setTimeout(() => {
      void dictionaries.applyText(item.id, text).then((applied) => {
        if (active) setPreview(applied)
      }).catch((err: unknown) => {
        if (active) setPreviewError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
      })
    }, PREVIEW_DELAY_MS)
    return () => { active = false; window.clearTimeout(timer) }
  }, [item.id, text, tooLong, entries])

  function chooseVoice(key: string) {
    setVoiceKey(key)
    try { localStorage.setItem(VOICE_KEY, key) } catch { /* Storage may be unavailable. */ }
  }

  async function tryRead() {
    if (!voice || !location || !text.trim() || tooLong || submitting.current) return
    submitting.current = true
    try {
      chooseVoice(voice.key)
      await state.create({
        kind: 'try_read', dictionary_id: item.id, count: 1, text,
        character_id: voice.speaker.id, speaker: voice.speaker.display_name,
        ref_set_name: voice.group,
      })
    } finally {
      submitting.current = false
    }
  }

  return <section className="dict-trial">
    <h3>{t('dict.tryRead')}</h3>
    <label className="dict-field">{t('dict.tryText')}
      <textarea autoComplete="off" rows={3} value={text} aria-invalid={tooLong} onChange={(e) => onTextChange(e.target.value)} />
    </label>
    {tooLong && <p className="error" role="status">{t('dict.tryLimit', { n: TRY_READ_LIMIT })}</p>}
    <div aria-live="polite">
      <h4>{t('dict.tryPreview')}</h4>
      {preview ? <HighlightedText value={preview} /> : <p>—</p>}
      {previewError && <p className="error" role="alert">{t(previewError)}</p>}
    </div>
    {voice && <label className="dict-field">{t('dict.tryVoice')}
      <select value={voice.key} onChange={(e) => chooseVoice(e.target.value)}>
        {voices.map(({ speaker, group, key }) => <option key={key} value={key}>
          {group ? t('dict.tryVoiceGroup', { name: speaker.display_name, group }) : speaker.display_name}
        </option>)}
      </select>
    </label>}
    {registered && !voice && <p>{t(registered.length ? 'dict.tryNoGroups' : 'dict.tryNoSpeakers')}</p>}
    {voiceError && <p className="error" role="alert">{t(voiceError)}</p>}
    {locationError && <p className="error" role="alert">{t(locationError)}</p>}
    {(!registered && !voiceError || !location && !locationError) && <p role="status">{t('dict.loading')}</p>}
    <button type="button" className="btn primary" disabled={!voice || !location || !text.trim() || tooLong || state.busy}
      title={!text.trim() ? t('dict.tryNeedText') : undefined} onClick={() => { void tryRead() }}>
      {t('dict.trySubmit')}
    </button>
    {location && <p>{t(location === 'colab' ? 'dict.tryColab' : 'dict.tryLocal')}</p>}
    <TrialResults title={t('dict.tryResults')} state={state} label={(trial, n) => t('dict.tryResult', {
      n, name: trial.input.speaker || registered?.find((speaker) => speaker.id === trial.character_id)?.display_name || t('work.nospeaker'),
    })} />
  </section>
}
