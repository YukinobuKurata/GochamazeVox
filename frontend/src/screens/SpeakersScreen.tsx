import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { ApiError } from '../api/client'
import { rememberSpeaker, selectedSpeakerId, speakerGroups, speakers, type Speaker, type SpeakerGroup, type SpeakerSummary } from '../api/speakers'
import { FileButton } from '../components/speakers/SpeakerControls'
import { SpeakerList } from '../components/speakers/SpeakerList'
import { SpeakerSettingsPanel } from '../components/speakers/SpeakerSettingsPanel'
import { AddVoiceDialog } from '../components/speakers/AddVoiceDialog'
import { TrialPanel } from '../components/speakers/TrialPanel'
import { Dialog } from '../components/ui/Dialog'
import { Item, Menu, Sep } from '../components/ui/Menu'
import { IconSprite } from '../components/work/ProjectBar'
import { useI18n, type MessageKey } from '../i18n'

function Divider({ value, min, max, label, onChange }: {
  value: number
  min: number
  max: number
  label: string
  onChange: (value: number) => void
}) {
  const resize = (value: number) => onChange(Math.round(Math.max(min, Math.min(max, value))))
  return <div role="separator" className="splitter" tabIndex={0} aria-orientation="vertical" aria-label={label}
    aria-valuemin={min} aria-valuemax={max} aria-valuenow={value}
    onPointerDown={(e) => { if (e.button === 0) e.currentTarget.setPointerCapture(e.pointerId) }}
    onPointerMove={(e) => {
      if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
      const rect = e.currentTarget.parentElement?.getBoundingClientRect()
      if (rect) resize((e.clientX - rect.left) * 100 / rect.width)
    }}
    onKeyDown={(e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
      e.preventDefault()
      const next = { ArrowLeft: value - 2, ArrowRight: value + 2, Home: min, End: max }
      resize(next[e.key as keyof typeof next])
    }} />
}

export function SpeakersScreen({ normalModel = true }: { normalModel?: boolean }) {
  const { t } = useI18n()
  const [rows, setRows] = useState<SpeakerSummary[] | null>(null)
  const [groups, setGroups] = useState<SpeakerGroup[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const selectedRef = useRef(selectedSpeakerId())
  const [detail, setDetail] = useState<Speaker | null>(null)
  const [addVoice, setAddVoice] = useState<{ trialId: string; speakerId: string | null } | null>(null)
  const [error, setError] = useState<MessageKey | null>(null)
  const [pending, setPending] = useState(0)
  const [saved, setSaved] = useState(false)
  const [left, setLeft] = useState(25)
  const [right, setRight] = useState(78)
  const [dialog, setDialog] = useState<'add' | 'delete' | null>(null)
  const [name, setName] = useState('')
  const queue = useRef(Promise.resolve())
  const select = (id: string | null) => {
    selectedRef.current = id
    setSelected(id)
    if (id) rememberSpeaker(id)
  }
  const fail = (error: unknown) => setError(error instanceof ApiError ? error.messageKey : 'work.save.error')
  const refresh = async () => {
    const [items, groupList] = await Promise.all([speakers.list(), speakerGroups.list()])
    setRows(items)
    setGroups(groupList)
    if (!items.some((item) => item.id === selectedRef.current)) select(items[0]?.id ?? null)
  }
  useEffect(() => {
    let active = true
    Promise.all([speakers.list(), speakerGroups.list()]).then(([items, groupList]) => {
      if (!active) return
      setRows(items)
      setGroups(groupList)
      select(items.find((item) => item.id === selectedRef.current)?.id ?? items[0]?.id ?? null)
    }).catch((error) => { if (active) fail(error) })
    return () => { active = false }
  }, [])
  useEffect(() => {
    if (!selected) return
    let active = true
    // A newly created speaker already has a response. Other selections load their full settings.
    speakers.detail(selected).then((item) => { if (active && selectedRef.current === item.id) setDetail(item) })
      .catch((error) => { if (active && selectedRef.current === selected) fail(error) })
    return () => { active = false }
  }, [selected])

  const run = (operation: () => Promise<void>, handleError?: (error: unknown) => boolean) => {
    setPending((count) => count + 1)
    queue.current = queue.current.then(async () => {
      setError(null)
      try {
        await operation()
        setSaved(true)
      } catch (error) {
        if (!handleError?.(error)) fail(error)
      } finally {
        setPending((count) => count - 1)
      }
    })
  }
  const save = (operation: () => Promise<Speaker>, selectResult = false, handleError?: (error: unknown) => boolean) => run(async () => {
    const updated = await operation()
    if (selectResult) select(updated.id)
    if (selectedRef.current === updated.id) setDetail(updated)
    await refresh()
  }, handleError)
  const speaker = detail?.id === selected ? detail : null
  const revealClip = (speakerId: string, groupId: string, clipId: string) => {
    setError(null)
    void speakers.revealClip(speakerId, groupId, clipId).catch((error) => {
      if (selectedRef.current === speakerId) fail(error)
    })
  }
  const defaultGroup = t('speaker.initialGroup')
  const close = () => setDialog(null)

  return <div className="screen speaker-screen">
    <IconSprite />
    {error && <p className="speaker-error" role="alert">{t(error) ?? t('work.save.error')}</p>}
    <div className="speaker-split" style={{ '--speaker-left': `${left}%`, '--speaker-right': `${100 - right}%` } as CSSProperties}>
      <section className="speaker-pane speaker-list" aria-label={t('tab.characters')}>
        <h2>{t('tab.characters')}</h2>
        <div className="speaker-actions">
          <button type="button" className="btn primary" onClick={() => { setName(''); setDialog('add') }}>{t('speaker.add')}</button>
          <FileButton accept=".zip" label={t('speaker.import')}
            onFiles={([file]) => save(() => speakers.import(file, defaultGroup), true)} />
        </div>
        {rows?.length === 0 && <p className="speaker-muted">{t('screen.characters.empty')}</p>}
        {rows && <SpeakerList rows={rows} groups={groups} selected={selected}
          onSelect={(id) => { setError(null); select(id) }}
          onReorder={(ids) => run(async () => { await speakers.reorder(ids); await refresh() })}
          onMove={(id, groupId, ids) => run(async () => {
            const updated = await speakers.patch(id, { speaker_group_id: groupId })
            if (selectedRef.current === updated.id) setDetail(updated)
            await speakers.reorder(ids)
            await refresh()
          })}
          onGroups={(groupList) => { setGroups(groupList); void refresh() }} run={run} />}
      </section>
      <Divider value={left} min={15} max={right - 30} label={t('speaker.leftSplitter')} onChange={setLeft} />
      <section className="speaker-pane" aria-label={t('speaker.settings')}>
        <header className="speaker-heading">
          <h2>{t('speaker.settings')}</h2>
          <span role="status" className="speaker-muted">{pending ? t('work.saving') : saved && !error ? t('work.saved') : ''}</span>
          {speaker && <Menu id="speaker-options" label={t('speaker.actions')} trigger="…">
            <Item onClick={() => save(() => speakers.duplicate(speaker.id, defaultGroup), true)}>{t('speaker.duplicate')}</Item>
            <Item onClick={() => run(() => speakers.download(speaker))}>{t('speaker.export')}</Item>
            <Item onClick={() => run(async () => { await speakers.open(speaker.id) })}>{t('speaker.openFolder')}</Item>
            <Sep />
            <Item danger onClick={() => setDialog('delete')}>{t('speaker.delete')}</Item>
          </Menu>}
        </header>
        {speaker && <SpeakerSettingsPanel key={speaker.id} speaker={speaker} speakerGroups={groups}
          save={(operation, handleError) => save(operation, false, handleError)}
          onRevealClip={(groupId, clipId) => revealClip(speaker.id, groupId, clipId)} normalModel={normalModel} />}
      </section>
      <Divider value={right} min={left + 30} max={88} label={t('speaker.rightSplitter')} onChange={setRight} />
      <section className="speaker-pane" aria-label={t('speaker.trial')}>
        <h2>{t('speaker.trial')}</h2>
        <TrialPanel speaker={speaker} normalModel={normalModel} resultAction={(trial) => (
          <button type="button" className="btn small" onClick={() => setAddVoice({ trialId: trial.id, speakerId: trial.character_id })}>{t('voice.add.open')}</button>
        )} />
        {addVoice && <AddVoiceDialog source={{ trial_id: addVoice.trialId }} speakerId={addVoice.speakerId} onClose={() => setAddVoice(null)}
          onAdded={(updated) => { if (selectedRef.current === updated.id) setDetail(updated); void refresh() }} />}
      </section>
    </div>
    <Dialog open={dialog === 'add'} title={t('speaker.addTitle')} onClose={close}
      footer={<>
        <button className="btn" type="button" onClick={close}>{t('speaker.cancel')}</button>
        <button className="btn primary" type="submit" form="new-speaker" disabled={!name.trim()}>{t('speaker.addTitle')}</button>
      </>}>
      <form id="new-speaker" onSubmit={(e) => {
        e.preventDefault()
        if (!name.trim()) return
        close()
        save(() => speakers.add(name.trim(), defaultGroup), true)
      }}>
        <label className="speaker-field"><span>{t('speaker.name')}</span>
          <input autoComplete="off" autoFocus required value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
        </label>
      </form>
    </Dialog>
    <Dialog open={dialog === 'delete' && Boolean(speaker)} title={t('speaker.delete')} onClose={close}
      footer={<>
        <button className="btn" type="button" autoFocus onClick={close}>{t('speaker.cancel')}</button>
        <button className="btn" type="button" onClick={() => {
          if (!speaker) return
          close()
          run(async () => { await speakers.delete(speaker.id); await refresh() })
        }}>{t('speaker.delete')}</button>
      </>}>
      <p>{t('speaker.deleteConfirm', { name: speaker?.display_name ?? '' })}</p>
    </Dialog>
  </div>
}
