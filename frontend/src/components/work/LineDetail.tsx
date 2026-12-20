import { usePddMode } from '../../app/PddMode'
import { useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type Ref } from 'react'
import { lines as linesApi, type Line, type SendPreview } from '../../api/work'
import { goToSpeaker, speakerGroups, speakers as speakersApi, type SpeakerGroup, type SpeakerSummary } from '../../api/speakers'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork, type DetailSaver } from '../../state/WorkProvider'
import { ComboBox } from '../ui/ComboBox'
import { SpeakerAvatar } from '../speakers/SpeakerAvatar'
import { TagPicker } from '../tags/TagPicker'
import { speakerOptions } from './speakerOptions'
import { Toggletip } from '../ui/Toggletip'

const CFG: { key: string; label: MessageKey; hint: MessageKey; def: number }[] = [
  { key: 'text', label: 'work.cfg.text', hint: 'work.cfg.text.hint', def: 3 },
  { key: 'speaker', label: 'work.cfg.speaker', hint: 'work.cfg.speaker.hint', def: 5 },
  { key: 'voice', label: 'work.cfg.voice', hint: 'work.cfg.voice.hint', def: 3 },
  { key: 'style', label: 'work.cfg.style', hint: 'work.cfg.style.hint', def: 5 },
  { key: 'tag', label: 'work.cfg.tag', hint: 'work.cfg.tag.hint', def: 5 },
]
const TOKEN_HINT = 700 // characters: a rough warning before v5's 1024-token limit (decision 18-5)

type Draft = { speaker: string; text: string; reading: string; voice_caption: string; ref_set_name: string; style_caption: string; speed: string; seed: string }
const toDraft = (l: Line): Draft => ({ speaker: l.speaker, text: l.text, reading: l.reading, voice_caption: l.voice_caption, ref_set_name: l.ref_set_name, style_caption: l.style_caption, speed: l.speed == null ? '' : String(l.speed), seed: l.seed == null ? '' : String(l.seed) })

/** Local warnings about the reading text (decisions 21-2, 24-3, 3-6). */
export function warningsFor(line: Line, draft: Draft): MessageKey[] {
  const out: MessageKey[] = []
  const reading = draft.reading
  if (/\[[^\]]*[぀-ヿ㐀-鿿][^\]]*\]/.test(reading)) out.push('work.warn.tag_japanese')
  const open = (reading.match(/<(whisper|emphasis|soft|fast|slow|stress|forceful)>/g) ?? []).length
  const close = (reading.match(/<\/(whisper|emphasis|soft|fast|slow|stress|forceful)>/g) ?? []).length
  if (open !== close) out.push('work.warn.tag_unclosed')
  if (/[<\[][^>\]]*[>\]]/.test(draft.text)) out.push('work.warn.tag_in_text')
  if ((draft.reading || draft.text).length > TOKEN_HINT) out.push('work.warn.long')
  if (line.voice.warnings.includes('voice_varies_per_line')) out.push('work.warn.vc')
  if (line.voice.warnings.includes('voice_caption_column_ignored')) out.push('work.warn.vc_ignored')
  if (line.voice.warnings.includes('lora_skipped_model')) out.push('work.warn.lora_skipped')
  if (line.voice.error === 'ref_set_not_found') out.push('work.warn.ref_missing')
  if (line.voice.error === 'ref_set_empty') out.push('work.warn.ref_empty')
  if (line.voice.error === 'speaker_inversion_needs_normal_model') out.push('work.warn.si_model')
  return out
}

type DraftSave = {
  projectId: string
  line: Line
  pending: Record<string, unknown>
  active: Record<string, unknown>
  result?: Promise<boolean>
  failed?: boolean
}

export function LineDetail({ line, saveRef, revision }: { line: Line | null; saveRef?: Ref<DetailSaver>; revision?: string }) {
  const { t } = useI18n()
  const pdd = usePddMode()
  const work = useWork()
  const [draft, setDraft] = useState<Draft | null>(() => line ? toDraft(line) : null)
  const [saved, setSaved] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const [preview, setPreview] = useState<SendPreview | null>(null)
  const [characters, setCharacters] = useState<SpeakerSummary[] | null>(null)
  const [groups, setGroups] = useState<SpeakerGroup[]>([])
  const [registering, setRegistering] = useState(false)
  const registerBusy = useRef(false)
  const timer = useRef<number | undefined>(undefined)
  const readingRef = useRef<HTMLTextAreaElement>(null)
  const edits = useRef(new Map<string, DraftSave>())
  const lineId = line?.id
  const projectId = work.projectId
  const shownLineId = useRef(lineId)
  shownLineId.current = lineId

  useEffect(() => {
    let active = true
    void speakersApi.list().then((characters) => {
      if (active) setCharacters(characters)
    }).catch(() => undefined)
    void speakerGroups.list().then((groups) => { if (active) setGroups(groups) }).catch(() => undefined)
    return () => { active = false }
  }, [work.projectId])

  // Restore unsaved fields on focus changes, history apply, or an explicit overwrite.
  useLayoutEffect(() => {
    const edit = line && edits.current.get(line.id)
    setDraft(line ? toDraft({ ...line, ...edit?.active, ...edit?.pending }) : null)
    setSaved(edit ? edit.failed ? 'error' : 'saving' : 'idle')
  }, [lineId, projectId, revision]) // eslint-disable-line react-hooks/exhaustive-deps

  const workRef = useRef(work)
  workRef.current = work
  const flushLine = useCallback(async (id: string) => {
    const edit = edits.current.get(id)
    if (!edit) return true
    if (edit.result) return edit.result
    if (shownLineId.current === id) {
      window.clearTimeout(timer.current)
      setSaved('saving')
    }
    edit.failed = false
    edit.result = (async () => {
      while (Object.keys(edit.pending).length) {
        edit.active = edit.pending
        edit.pending = {}
        try {
          await workRef.current.patchLine(edit.projectId, edit.line, edit.active,
            { key: 'work.history.action.detail', params: { id: edit.line.source_id } })
        } catch {
          edit.pending = { ...edit.active, ...edit.pending }
          edit.active = {}
          edit.failed = true
          edit.result = undefined
          if (shownLineId.current === id) {
            window.clearTimeout(timer.current)
            setSaved('error')
          }
          return false
        }
      }
      edits.current.delete(id)
      if (shownLineId.current === id) setSaved('saved')
      return true
    })()
    return edit.result
  }, [])
  const flush = useCallback<DetailSaver>(async (ids = lineId ? [lineId] : []) => {
    let dirty = ids.filter((id) => edits.current.has(id))
    while (dirty.length) {
      const results = await Promise.all(dirty.map(flushLine))
      if (results.includes(false)) return false
      dirty = dirty.filter((id) => edits.current.has(id))
    }
    return true
  }, [lineId, flushLine])
  useImperativeHandle(saveRef, () => flush, [flush])
  useLayoutEffect(() => () => {
    window.clearTimeout(timer.current)
    if (lineId && !edits.current.get(lineId)?.failed) void flushLine(lineId)
  }, [lineId, flushLine])

  const stage = (changes: Record<string, unknown>) => {
    if (!projectId || !line) return
    const edit = edits.current.get(line.id) ?? { projectId, line, pending: {}, active: {} }
    edit.pending = { ...edit.pending, ...changes }
    edits.current.set(line.id, edit)
  }
  const edit = (key: keyof Draft, value: string) => {
    if (!draft) return
    setDraft({ ...draft, [key]: value })
    let sent: unknown = value
    if (key === 'speed') sent = value.trim() === '' ? null : Number(value)
    if (key === 'seed') sent = value.trim() === '' ? null : Number(value)
    if ((key === 'speed' || key === 'seed') && sent !== null && Number.isNaN(sent)) return
    stage({ [key]: sent })
    setSaved('saving')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => { void flush() }, 700)
  }
  const patchNow = (changes: Record<string, unknown>) => { stage(changes); void flush() }

  useEffect(() => { setPreview(null) }, [lineId, line?.stale.join(','), line?.takes])
  const loadPreview = (open: boolean) => { if (open && lineId) void linesApi.sendPreview(lineId).then(setPreview).catch(() => undefined) }

  if (!line || !draft) return <div className="card"><div className="empty-note">{t('work.detail.none')}</div></div>
  const warnings = warningsFor(line, draft).filter((warning) => warning !== 'work.warn.ref_missing' && warning !== 'work.warn.ref_empty')
  const ack = () => work.run(async () => { await flush(); await linesApi.bulk(work.projectId!, [line.id], 'ack_stale'); await work.reload() })
  const cfg = line.cfg_override
  const setCfg = (key: string, value: number | null) => {
    const next = { ...cfg }
    if (value === null) delete next[key]; else next[key] = value
    patchNow({ cfg_override_json: next })
  }
  const insertRuby = (open: string, close?: string) => {
    const area = readingRef.current
    const start = area?.selectionStart ?? draft.reading.length
    const end = area?.selectionEnd ?? start
    const selected = draft.reading.slice(start, end)
    edit('reading', draft.reading.slice(0, start) + open + selected + (close ?? '') + draft.reading.slice(end))
  }
  const passthrough = line.passthrough.filter(([, value]) => value.trim())
  const savedText = saved === 'saving' ? t('work.saving') : saved === 'saved' ? t('work.saved') : saved === 'error' ? t('work.save.error') : ''
  const registered = new Set(characters?.map((character) => character.display_name.trim()).filter(Boolean))
  const speaker = draft.speaker.trim()
  const isRegistered = (name: string) => registered.has(name) || (name === line.speaker.trim() && Boolean(line.character))
  const registration = (name: string) => t(isRegistered(name) ? 'work.speaker.registered' : 'work.speaker.unregistered')
  const currentSpeaker = characters?.find((character) => character.display_name.trim() === speaker)
  const refSets = currentSpeaker?.ref_sets ?? []
  const refSetName = draft.ref_set_name.trim()
  const defaultGroup = currentSpeaker?.voice_mode === 'reference' ? currentSpeaker.default_ref_set : null
  const needsDefault = !refSetName && currentSpeaker?.voice_mode === 'reference' && !defaultGroup
  const savedRef = speaker === line.speaker.trim() && refSetName === line.ref_set_name.trim()
  const unknownRef = Boolean(refSetName) && characters !== null && !refSets.includes(refSetName)
  const refWarning = needsDefault ? 'speaker.noDefaultGroup'
    : unknownRef || (savedRef && line.voice.error === 'ref_set_not_found') ? 'work.warn.ref_missing'
      : savedRef && line.voice.error === 'ref_set_empty' ? 'work.warn.ref_empty' : null
  const register = async () => {
    if (registerBusy.current) return
    registerBusy.current = true
    setRegistering(true)
    try {
      if (await flush()) {
        await work.run(async () => {
          const registered = await speakersApi.add(speaker, t('speaker.initialGroup'))
          goToSpeaker(registered.id)
        })
      }
    } finally {
      setRegistering(false)
      registerBusy.current = false
    }
  }

  return (
    <div className="card">
      <h2>
        <SpeakerAvatar name={line.speaker} registered={Boolean(line.character)} image={line.character?.image_url} />
        {t('work.detail')} <span className="meta">ID {line.source_id} ／ {t('work.detail.order')} {line.order}（{t('work.detail.orderfrom')}）</span>
        <span className="saved" role="status" style={saved === 'error' ? { color: 'var(--bad)' } : undefined}>{savedText}</span>
      </h2>
      <div className="fields">
        <label htmlFor="f-speaker">{t('work.f.speaker')}</label>
        <div className="speaker-registration-field"><ComboBox key={line.id} id="f-speaker" label={t('work.f.speaker')}
          className={`input speaker-field line-speaker-field${isRegistered(speaker) ? ' registered' : ''}`}
          describedBy="speaker-registration" value={draft.speaker} onChange={(value) => edit('speaker', value)}
          toggleLabel={t('work.speaker.suggestions')} emptyLabel={t('work.suggestions.empty')}
          leading={<>
            <SpeakerAvatar name={speaker} registered={isRegistered(speaker)} title={registration(speaker)}
              image={currentSpeaker?.image_url ?? (speaker === line.speaker.trim() ? line.character?.image_url : null)} />
            <span id="speaker-registration" hidden>{registration(speaker)}</span>
          </>}
          options={speakerOptions({ t, projectSpeakers: work.lines.map((item) => item.speaker), characters, groups, isRegistered })} />
          {speaker && !isRegistered(speaker) && <button type="button" className="btn small" disabled={registering}
            onClick={() => { void register() }}>{t('speaker.register')}</button>}
        </div>
        <label htmlFor="f-text">{t('work.text')}</label>
        <div className="input"><textarea autoComplete="off" id="f-text" className="grow" rows={1} value={draft.text} onChange={(e) => edit('text', e.target.value)} /></div>
        <label htmlFor="f-reading">{t('work.reading')}</label>
        <div className="input"><textarea ref={readingRef} autoComplete="off" id="f-reading" className="grow" rows={1} value={draft.reading} placeholder={t('work.reading.empty')} onChange={(e) => edit('reading', e.target.value)} />
          <TagPicker targetRef={readingRef} value={draft.reading} onChange={(next) => edit('reading', next)} variant="button" />
          <button className="btn small" type="button" title={t('work.ruby.hint')} onClick={() => insertRuby('｜', '《よみ》')}>{t('work.ruby')}</button></div>
        <label htmlFor="f-refset">{t('work.refset')}</label>
        <div className="ref-field">
          <ComboBox key={line.id} id="f-refset" label={t('work.refset')} className="input"
            value={draft.ref_set_name} placeholder={defaultGroup ? t('speaker.defaultHint', { name: defaultGroup }) : needsDefault ? undefined : t('work.refset.default')} onChange={(value) => edit('ref_set_name', value)}
            toggleLabel={t('work.refset.suggestions')} emptyLabel={t('work.refset.none')}
            options={refSets.map((value) => ({ value }))} invalid={Boolean(refWarning)}
            describedBy={refWarning ? 'f-refset-note' : undefined} />
          {refWarning && <div id="f-refset-note" className="note" role="status">
            <span className="warning-icon" aria-hidden="true">!</span>{t(refWarning)}
          </div>}
        </div>
        <label htmlFor="f-vc">{t('work.vc')}</label>
        <div className="input"><textarea autoComplete="off" id="f-vc" className="grow" rows={1} value={draft.voice_caption} placeholder={t('work.vc.hint')} onChange={(e) => edit('voice_caption', e.target.value)} /></div>
        <label htmlFor="f-style">{t('work.style')}</label>
        <div className="style-field">
          <div className="input"><textarea autoComplete="off" id="f-style" className="grow" rows={1} value={draft.style_caption} onChange={(e) => edit('style_caption', e.target.value)} /></div>
          <p className="field-hint">{t('work.style.hint')}</p>
        </div>
      </div>
      {line.adopted_variant && (
        <div className="field-hint variant-detail" role="note">
          <strong>{t('work.variant.adopted', {
            variant: line.adopted_variant.id, speed: line.adopted_variant.speed,
            model: line.adopted_variant.model_kind === 'pdd4' ? 'PDD' : t('work.variant.normal'),
          })}</strong>
          <div>{line.adopted_variant.style_caption}</div>
        </div>
      )}
      {line.stale.length > 0 && (
        <div className="note" role="status">{t(line.adopted_take_id ? 'work.stale.note' : 'work.stale.latest', { reasons: line.stale.map((r) => t(`work.stale.${r}` as MessageKey)).join('・') })}
          <button className="btn small" type="button" onClick={() => { void ack() }}>{t('work.ack')}</button></div>
      )}
      {warnings.map((w) => <div key={w} className="note" role="note">{t(w)}</div>)}
      <details className="fold" onToggle={(e) => loadPreview((e.target as HTMLDetailsElement).open)}>
        <summary>{t('work.preview')}</summary>
        <div className="body">{preview ? (
          <div className="preview">
            <div><span className="k">{t('work.preview.text')}：</span>{preview.text || '—'}</div>
            <div><span className="k">{t('work.preview.model')}：</span>{preview.model} ／ <span className="k">{t('work.refset')}：</span>{preview.ref_set ?? t(`work.vm.${preview.voice_mode}` as MessageKey)} ／ <span className="k">{t('work.speed')}：</span>{preview.speed}
              ／ <span className="k">{t('work.preview.dict')}：</span>{t('work.preview.dictn', { n: preview.dictionaries_applied })}</div>
          </div>) : t('work.loading')}</div>
      </details>
      <details className="fold">
        <summary>{t('work.advanced')}</summary>
        <div className="body">
          <div className="formrow"><label htmlFor="f-speed">{t('work.speed')}</label><input autoComplete="off" id="f-speed" type="number" step="0.05" min="0.25" max="4" value={draft.speed} placeholder="1.0" onChange={(e) => edit('speed', e.target.value)} /></div>
          <div className="formrow"><label htmlFor="f-seed">{t('work.seed')}</label><input autoComplete="off" id="f-seed" type="number" min="0" value={draft.seed} onChange={(e) => edit('seed', e.target.value)} /></div>
          <div className="formrow"><label>{t('work.generate')}</label><label className="inline"><input type="checkbox" checked={line.generate} onChange={(e) => patchNow({ generate: e.target.checked })} />{t('work.generate.on')}</label></div>
          <h3>{t('work.cfg')} <button className="btn small" type="button" disabled={pdd || Object.keys(cfg).length === 0} onClick={() => patchNow({ cfg_override_json: {} })}>{t('work.cfg.reset')}</button></h3>
          {pdd && <p className="muted">{t('settings.engine.pddCfg')}</p>}
          {CFG.map((c) => (
            <div className="cfgrow" key={c.key}>
              <label>{t(c.label)}</label>
              <input disabled={pdd} autoComplete="off" type="number" min="0" max="10" step="0.5" value={cfg[c.key] ?? ''} placeholder={String(c.def)} aria-label={t(c.label)}
                onChange={(e) => setCfg(c.key, e.target.value === '' ? null : Number(e.target.value))} />
              <span className="num">{t(c.hint)}</span>
            </div>
          ))}
        </div>
      </details>
      <details className="fold">
        <summary>{t('work.more')}{passthrough.length ? `（${passthrough.slice(0, 4).map(([k, v]) => `${k}：${v}`).join('／')}${passthrough.length > 4 ? ' …' : ''}）` : ''}</summary>
        <div className="body">{passthrough.length === 0 ? t('work.more.none') : <dl className="kv">{passthrough.map(([k, v]) => <div key={k} style={{ display: 'contents' }}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}</div>
      </details>
      <div className="foot" style={{ display: 'flex', gap: '.4rem', padding: '.4rem .8rem', flexWrap: 'wrap' }}>
        <button className="btn small" type="button" title={t('work.row.remove.hint')} onClick={async () => { await flush(); await work.removeLine(line.id) }}>{t('work.line.remove')}</button>
      </div>
    </div>
  )
}
export { Toggletip }
