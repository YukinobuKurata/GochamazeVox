import { usePddMode } from '../../app/PddMode'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { getSettings } from '../../api/settings'
import type { Speaker } from '../../api/speakers'
import type { Trial, TrialRequest } from '../../api/trials'
import { useI18n, type MessageKey } from '../../i18n'
import { TagPicker } from '../tags/TagPicker'
import { TrialResults } from '../trials/TrialResults'
import { useTrials } from '../trials/useTrials'
import { Item, Menu } from '../ui/Menu'
import { CompareStrengths, strengthChanges } from './CompareStrengths'
import { TRIAL_SAMPLES } from './trialSamples'

const MAX_TEXT = 500
const SAMPLE_KEYS = Object.keys(TRIAL_SAMPLES) as (keyof typeof TRIAL_SAMPLES)[]

type Draft = {
  text: string
  reading: string
  count: number
}
type Submit = (work: () => Promise<void>) => Promise<void>

export function TrialPanel({ speaker, normalModel, resultAction }: {
  speaker: Speaker | null
  normalModel: boolean
  resultAction?: (trial: Trial) => ReactNode
}) {
  const { t } = useI18n()
  const [draft, setDraft] = useState<Draft>({ text: '', reading: '', count: 3 })
  const [location, setLocation] = useState<'local' | 'colab' | 'unavailable' | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const locked = useRef(false)

  useEffect(() => {
    let active = true
    getSettings().then((settings) => {
      if (active) setLocation(settings.generation_location ?? 'local')
    }).catch(() => {
      if (active) setLocation('unavailable')
    })
    return () => { active = false }
  }, [])

  const submit: Submit = async (work) => {
    if (locked.current) return
    locked.current = true
    setSubmitting(true)
    try {
      await work()
    } finally {
      locked.current = false
      setSubmitting(false)
    }
  }

  return speaker
    ? <SpeakerTrial key={speaker.id} speaker={speaker} normalModel={normalModel} draft={draft} setDraft={setDraft}
      locationNote={location ? t(`speaker.trial.location.${location}`) : ''} submitting={submitting} submit={submit} resultAction={resultAction} />
    : null
}

function SpeakerTrial({ speaker, normalModel, draft, setDraft, locationNote, submitting, submit, resultAction }: {
  speaker: Speaker
  normalModel: boolean
  draft: Draft
  setDraft: (draft: Draft) => void
  locationNote: string
  submitting: boolean
  submit: Submit
  resultAction?: (trial: Trial) => ReactNode
}) {
  const { t } = useI18n()
  const id = useId()
  const [style, setStyle] = useState<string | null>(null)
  const [groupId, setGroupId] = useState('')
  const [comparing, setComparing] = useState(false)
  const pdd = usePddMode()
  const results = useTrials({ kind: 'trial', character_id: speaker.id })
  const hasReference = speaker.voice_mode === 'reference'
  const group = hasReference
    ? speaker.ref_sets.find((group) => group.id === groupId) ?? speaker.ref_sets.find((group) => group.is_default)
    : undefined
  const styleCaption = style ?? speaker.default_style_caption
  const busy = submitting || results.busy
  const problem: MessageKey | null =
    !draft.text.trim() ? 'speaker.trial.enterText'
    : styleCaption.trim().length > 1000 ? 'speaker.trial.styleTooLong'
    : hasReference && !group ? 'speaker.trial.chooseGroup'
    : group && !group.clips.some((clip) => clip.verified) ? 'error.gen.ref_set_empty'
    : speaker.voice_mode === 'speaker_inversion' && !speaker.si_name ? 'error.gen.speaker_inversion_missing'
    : speaker.voice_mode === 'speaker_inversion' && !normalModel ? 'error.gen.speaker_inversion_needs_normal_model'
    : null
  const disabled = Boolean(problem) || busy
  const request: TrialRequest = {
    kind: 'trial',
    character_id: speaker.id,
    text: draft.text.trim(),
    reading: draft.reading.trim(),
    style_caption: styleCaption.trim(),
    ...(group && { ref_set_name: group.name }),
  }
  const label = (trial: Trial, n: number) => {
    // Ordinary requests omit seed. Comparison requests store the shared seed and only B has strengths.
    const changes = strengthChanges(trial.input.cfg_override ?? {}, t)
    if (trial.input.seed != null) {
      return changes ? t('speaker.compare.resultB', { changes }) : t('speaker.compare.resultA')
    }
    return t('speaker.trial.result', {
      n, group: trial.input.ref_set_name || t('speaker.mode.none'),
      strengths: changes || t('speaker.trial.defaultStrengths'),
    })
  }

  return <div className="speaker-trial-panel">
    <form className="speaker-trial-fields" aria-label={t('speaker.trial')} onSubmit={(e) => {
      e.preventDefault()
      if (!disabled) void submit(async () => { await results.create({ ...request, count: draft.count }) })
    }}>
      <div className="speaker-field">
        <div className="speaker-actions">
          <label htmlFor={`${id}-text`}>{t('speaker.trial.text')}</label>
          <Menu id={`${id}-samples`} label={t('speaker.trial.samples')} trigger={`${t('speaker.trial.samples')} ▾`} triggerClassName="btn small">
            {SAMPLE_KEYS.map((key) => <Item key={key} onClick={() => setDraft({ ...draft, text: TRIAL_SAMPLES[key] })}>
              {t(`speaker.trial.sample.${key}`)}
            </Item>)}
          </Menu>
        </div>
        <textarea id={`${id}-text`} name="text" autoComplete="off" rows={3} required maxLength={MAX_TEXT} value={draft.text}
          onChange={(e) => setDraft({ ...draft, text: e.target.value })} />
      </div>
      <TrialReading value={draft.reading} onChange={(reading) => setDraft({ ...draft, reading })} />
      <label className="speaker-field">
        <span>{t('speaker.trial.style')}</span>
        <textarea name="style_caption" autoComplete="off" rows={2} maxLength={1000} value={styleCaption} onChange={(e) => setStyle(e.target.value)} />
      </label>
      {hasReference && <label className="speaker-field">
        <span>{t('speaker.trial.group')}</span>
        <select name="ref_set_name" value={group?.id ?? ''} onChange={(e) => setGroupId(e.target.value)}>
          {!group && <option value="" disabled>{t('speaker.trial.chooseGroup')}</option>}
          {speaker.ref_sets.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
        </select>
      </label>}
      <div className="speaker-actions speaker-trial-buttons">
        <label className="speaker-field">
          <span>{t('speaker.trial.count')}</span>
          <select name="count" value={draft.count} onChange={(e) => setDraft({ ...draft, count: Number(e.target.value) })}>
            {[1, 2, 3, 4].map((count) => <option key={count} value={count}>{count}</option>)}
          </select>
        </label>
        <button type="submit" className="btn primary" disabled={disabled}>{t('speaker.trial.generate')}</button>
      </div>
      {pdd && <p className="speaker-muted">{t('settings.engine.pddCfg')}</p>}
      <button type="button" className="btn speaker-compare-toggle" disabled={disabled || pdd} aria-expanded={comparing}
        aria-controls={`${id}-compare`} onClick={() => setComparing(!comparing)}>{t('speaker.compare.open')}</button>
      <div className="speaker-muted speaker-trial-notes">
        {busy ? <p role="status">{t('speaker.trial.submitting')}</p> : problem && <p>{t(problem)}</p>}
        {locationNote && <p>{locationNote}</p>}
        <p>{t('speaker.trial.dictionary')}</p>
      </div>
    </form>
    <div id={`${id}-compare`} hidden={!comparing || pdd}>
      {comparing && <CompareStrengths cfg={speaker.cfg} disabled={disabled} onCompare={(cfg_override) => {
        void submit(async () => {
          const [seed] = crypto.getRandomValues(new Uint32Array(1))
          const base = { ...request, seed, count: 1 }
          if (await results.create(base) && await results.create({ ...base, cfg_override })) setComparing(false)
        })
      }} />}
    </div>
    <TrialResults title={t('speaker.trial.results')} state={results} label={label} action={resultAction ?? (() => null)} />
  </div>
}

function TrialReading({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const { t } = useI18n()
  const id = useId()
  const readingRef = useRef<HTMLTextAreaElement>(null)
  // K-1 (stage 5b): the shared tag parts, as the 「タグ ▾」 menu and as a row of chips. A tag that would pass the limit is not inserted.
  const change = (next: string) => { if (next.length <= MAX_TEXT) onChange(next) }
  const insertTag = (open: string, close: string) => {
    const field = readingRef.current
    if (!field) return
    const { selectionStart: start, selectionEnd: end } = field
    const next = value.slice(0, start) + open + value.slice(start, end) + close + value.slice(end)
    if (next.length > MAX_TEXT) return
    onChange(next)
    requestAnimationFrame(() => {
      if (readingRef.current !== field) return
      field.focus()
      field.setSelectionRange(start + open.length, end + open.length)
    })
  }
  return <div className="speaker-field">
    <div className="speaker-actions">
      <label htmlFor={id}>{t('speaker.trial.reading')}</label>
      <TagPicker targetRef={readingRef} value={value} onChange={change} variant="button" />
      <button type="button" className="btn small" title={t('work.ruby.hint')} onClick={() => insertTag('｜', '《よみ》')}>{t('work.ruby')}</button>
    </div>
    <textarea id={id} name="reading" autoComplete="off" ref={readingRef} rows={3} maxLength={MAX_TEXT} value={value}
      placeholder={t('speaker.trial.readingPlaceholder')} onChange={(e) => onChange(e.target.value)} />
    <TagPicker targetRef={readingRef} value={value} onChange={change} variant="chips" />
  </div>
}
