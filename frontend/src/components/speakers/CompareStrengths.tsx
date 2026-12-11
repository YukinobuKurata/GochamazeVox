import { useId, useState } from 'react'
import { useI18n } from '../../i18n'

const DEFAULT_STRENGTHS = { text: 3, speaker: 5, voice: 3, style: 5, tag: 5 }
const STRENGTH_KEYS = Object.keys(DEFAULT_STRENGTHS) as (keyof typeof DEFAULT_STRENGTHS)[]

export function strengthChanges(cfg: Record<string, number>, describe: (key: `work.cfg.${keyof typeof DEFAULT_STRENGTHS}`) => string): string {
  return STRENGTH_KEYS.filter((key) => cfg[key] !== undefined)
    .map((key) => `${describe(`work.cfg.${key}`)} ${cfg[key]}`).join('・')
}

export function CompareStrengths({ cfg, disabled, onCompare }: {
  cfg: Record<string, number>
  disabled: boolean
  onCompare: (changes: Record<string, number>) => void
}) {
  const { t } = useI18n()
  const id = useId()
  const [draft, setDraft] = useState<Partial<Record<keyof typeof DEFAULT_STRENGTHS, string>>>({})
  const values = STRENGTH_KEYS.map((key) => {
    const current = cfg[key] ?? DEFAULT_STRENGTHS[key]
    return { key, current, value: draft[key] ?? String(current) }
  })
  const invalid = values.some(({ value }) => !value.trim() || !Number.isFinite(Number(value)) || Number(value) < 0 || Number(value) > 20)
  const changed = values.filter(({ value, current }) => Number(value) !== current)
  const reason = invalid ? t('speaker.compare.invalid') : changed.length === 0 ? t('speaker.compare.unchanged') : ''
  return <form className="speaker-trial-fields" aria-labelledby={id} onSubmit={(e) => {
    e.preventDefault()
    if (!disabled && !reason) onCompare(Object.fromEntries(changed.map(({ key, value }) => [key, Number(value)])))
  }}>
    <fieldset className="speaker-fieldset">
      <legend id={id}>{t('speaker.compare.strengths')}</legend>
      <div className="speaker-compare-fields">
        {values.map(({ key, value }) => <label className="speaker-field" key={key}>
          <span>{t(`work.cfg.${key}`)}</span>
          <input name={key} autoComplete="off" type="number" min={0} max={20} step="any" required value={value}
            onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} />
        </label>)}
      </div>
    </fieldset>
    <div className="speaker-actions">
      <button type="submit" className="btn" disabled={disabled || Boolean(reason)}>{t('speaker.compare.submit')}</button>
      {reason && <span className="speaker-muted">{reason}</span>}
    </div>
  </form>
}
