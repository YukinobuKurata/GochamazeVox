import { useEffect, useId, useState } from 'react'
import { ApiError } from '../../api/client'
import { bySpeakerGroup, speakerGroups, speakers, type Speaker, type SpeakerGroup, type SpeakerSummary } from '../../api/speakers'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'

export type VoiceSource = { trial_id: string } | { take_id: string }

const NEW_GROUP = '__new__'

/**
 * 「この声を、参照音声グループに追加する」 (docs/STAGE5B.md V-2). The audio is copied into the speaker's folder;
 * the trial or take itself stays. After adding, the dialog says where it went and only 「閉じる」 is left.
 */
export function AddVoiceDialog({ source, speakerId, speakerName, onClose, onAdded }: {
  source: VoiceSource
  /** The speaker chosen first: the one tried (trials) … */
  speakerId?: string | null
  /** … or the line's speaker, by name (takes). */
  speakerName?: string
  onClose: () => void
  onAdded?: (speaker: Speaker) => void
}) {
  const { t } = useI18n()
  const id = useId()
  const [list, setList] = useState<SpeakerSummary[] | null>(null)
  const [groups, setGroups] = useState<SpeakerGroup[]>([])
  const [chosen, setChosen] = useState('')
  const [detail, setDetail] = useState<Speaker | null>(null)
  const [group, setGroup] = useState('')
  const [newName, setNewName] = useState('')
  const [useReference, setUseReference] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey | null>(null)
  const [done, setDone] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    speakers.list().then((items) => {
      if (!active) return
      setList(items)
      const first = items.find((item) => item.id === speakerId)
        ?? items.find((item) => speakerName && item.display_name.trim() === speakerName.trim())
        ?? items[0]
      setChosen(first?.id ?? '')
    }).catch((err: unknown) => { if (active) setError(err instanceof ApiError ? err.messageKey : 'error.internal_error') })
    speakerGroups.list().then((items) => { if (active) setGroups(items) }).catch(() => undefined)
    return () => { active = false }
  }, [speakerId, speakerName])

  useEffect(() => {
    if (!chosen) { setDetail(null); return }
    let active = true
    setDetail(null)
    speakers.detail(chosen).then((item) => {
      if (!active) return
      setDetail(item)
      setGroup(item.ref_sets.find((g) => g.is_default)?.id ?? item.ref_sets[0]?.id ?? NEW_GROUP)
      setUseReference(false)
    }).catch((err: unknown) => { if (active) setError(err instanceof ApiError ? err.messageKey : 'error.internal_error') })
    return () => { active = false }
  }, [chosen])

  const isNew = group === NEW_GROUP
  const ready = Boolean(detail) && (!isNew || newName.trim().length > 0) && !busy
  const submit = async () => {
    if (!detail || !ready) return
    setBusy(true)
    setError(null)
    try {
      const updated = await speakers.addVoice(detail.id, {
        ...source,
        ...(isNew ? { new_group: newName.trim() } : { group_id: group }),
        use_reference: detail.voice_mode !== 'reference' && useReference,
      })
      const name = isNew ? newName.trim() : detail.ref_sets.find((g) => g.id === group)?.name ?? ''
      setDone(t('voice.add.done', { speaker: updated.display_name, group: name }))
      onAdded?.(updated)
    } catch (err) {
      setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open title={t('voice.add.title')} onClose={onClose} footer={done ? (
      <button autoFocus type="button" className="btn primary" onClick={onClose}>{t('voice.add.close')}</button>
    ) : <>
      <button type="button" className="btn" onClick={onClose}>{t('voice.add.cancel')}</button>
      <button type="submit" form={`${id}-form`} className="btn primary" disabled={!ready}>{t('voice.add.submit')}</button>
    </>}>
      {done ? <p role="status" className="voice-add-done">✓ {done}</p> : (
        <form id={`${id}-form`} className="voice-add" onSubmit={(event) => { event.preventDefault(); void submit() }}>
          <p className="speaker-muted">{t('voice.add.note')}</p>
          <label className="speaker-field">
            <span>{t('voice.add.speaker')}</span>
            <select autoFocus value={chosen} disabled={!list?.length} onChange={(e) => { setChosen(e.target.value); setNewName('') }}>
              {list?.length === 0 && <option value="">{t('voice.add.noSpeakers')}</option>}
              {list && (groups.length
                // S-3f: under each speaker group's heading.
                ? bySpeakerGroup(list, groups).filter((group) => group.items.length).map((group) => (
                  <optgroup key={group.id || 'none'} label={group.name ?? t('speakerGroup.none')}>
                    {group.items.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}
                  </optgroup>))
                : list.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>))}
            </select>
          </label>
          <label className="speaker-field">
            <span>{t('voice.add.group')}</span>
            <select value={group} disabled={!detail} onChange={(e) => setGroup(e.target.value)}>
              {detail?.ref_sets.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              <option value={NEW_GROUP}>{t('voice.add.newGroup')}</option>
            </select>
          </label>
          {isNew && <label className="speaker-field">
            <span>{t('voice.add.newName')}</span>
            <input autoComplete="off" required maxLength={200} value={newName} onChange={(e) => setNewName(e.target.value)} />
          </label>}
          {detail && detail.voice_mode !== 'reference' && <div className="voice-add-switch">
            <input id={`${id}-switch`} type="checkbox" checked={useReference} aria-describedby={`${id}-switch-note`}
              onChange={(e) => setUseReference(e.target.checked)} />
            <label htmlFor={`${id}-switch`}>{t('voice.add.useReference')}</label>
            <small id={`${id}-switch-note`} className="speaker-muted">{t('voice.add.useReferenceNote')}</small>
          </div>}
          {error && <p role="alert" className="error">{t(error)}</p>}
        </form>
      )}
    </Dialog>
  )
}
