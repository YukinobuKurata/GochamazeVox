import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import {
  files, google, pasteApi, projectLocations, projects as projectsApi, restoreProject, sync,
  type GoogleStatus, type PastePreviewResult, type SourcePick,
} from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { speakerGroups, speakers as speakersApi, type SpeakerGroup, type SpeakerSummary } from '../../api/speakers'
import { ComboBox } from '../ui/ComboBox'
import { Dialog } from '../ui/Dialog'
import type { DialogName } from './ProjectBar'
import { speakerOptions } from './speakerOptions'

type Kind = 'google' | 'xlsx' | 'ods' | 'csv'
type Picked = SourcePick | null
export type PendingProject = { name: string; source: SourcePick }

const GOOGLE_OAUTH_GUIDE_URL = {
  ja: 'https://developers.google.com/workspace/guides/create-credentials?hl=ja#oauth-client-id',
  en: 'https://developers.google.com/workspace/guides/create-credentials#oauth-client-id',
} as const
// The Google Sheets setup guide; its path stays the same even when the README changes (0.9.0 linked to the README).
const SHEETS_SETUP_GUIDE_URL = {
  ja: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/ja/GOOGLE_SHEETS_SETUP.md',
  en: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/GOOGLE_SHEETS_SETUP.md',
} as const

function useErrorText() {
  const { t } = useI18n()
  return (error: unknown): string => (error instanceof ApiError ? t(error.messageKey, error.params as Record<string, string | number>) : String(error))
}
const kindOf = (path: string): Kind => (path.toLowerCase().endsWith('.xlsx') || path.toLowerCase().endsWith('.xlsm') ? 'xlsx' : path.toLowerCase().endsWith('.ods') ? 'ods' : 'csv')

/** Choose where the script comes from: Google Sheets or a file, then the tab (decision 27-1). */
export function SourcePicker({ onPick }: { onPick: (value: Picked) => void }) {
  const { t, locale } = useI18n()
  const errorText = useErrorText()
  const [mode, setMode] = useState<'google' | 'file'>('google')
  const [locator, setLocator] = useState('')
  const [tabs, setTabs] = useState<{ name: string; id: string | null }[]>([])
  const [tab, setTab] = useState('')
  const [prefix, setPrefix] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [account, setAccount] = useState<GoogleStatus | null>(null)
  const [showGuide, setShowGuide] = useState(false)
  const kind: Kind = mode === 'google' ? 'google' : locator ? kindOf(locator) : 'csv'
  useEffect(() => { if (mode === 'google') google.status().then(setAccount).catch(() => undefined) }, [mode])
  useEffect(() => {
    if (account?.sign_in !== 'pending') return
    const timer = window.setInterval(() => { google.status().then(setAccount).catch(() => undefined) }, 2000)
    return () => window.clearInterval(timer)
  }, [account?.sign_in])
  useEffect(() => { onPick(locator && (kind === 'csv' || tab) ? { kind, locator, tab_name: tab, id_prefix: prefix } : null) }, [kind, locator, tab, prefix]) // eslint-disable-line react-hooks/exhaustive-deps
  const inspect = async (value = locator) => {
    setError(null); setTabs([]); setTab('')
    if (!value.trim()) return
    try {
      const result = await sync.inspect(mode === 'google' ? 'google' : kindOf(value), value.trim())
      setTabs(result.tabs)
      const selected = result.tabs.find((x) => x.id && x.id === result.selected_tab_id) ?? result.tabs[0]
      setTab(selected?.name ?? '')
    } catch (e) { setError(errorText(e)) }
  }
  const choose = async () => {
    // Open where the chosen file already is (Q-12b).
    const result = await files.choose('file', 'script', mode === 'file' ? locator : '').catch(() => ({ path: null }))
    if (result.path) { setLocator(result.path); await inspect(result.path) }
  }
  const choosePath = async () => {
    const result = await files.choose('file', 'json').catch(() => ({ path: null }))
    if (result.path) setAccount(await google.clientSecret(result.path).catch(() => account))
  }
  return (
    <div>
      <div className="choice" role="radiogroup" aria-label={t('np.from')}>
        <label><input type="radio" name="src-mode" checked={mode === 'google'} onChange={() => { setMode('google'); setLocator(''); setTabs([]); setTab('') }} />{t('np.google')}</label>
        <label><input type="radio" name="src-mode" checked={mode === 'file'} onChange={() => { setMode('file'); setLocator(''); setTabs([]); setTab(''); setShowGuide(false) }} />{t('np.file')}</label>
      </div>
      {mode === 'google' && account && !account.signed_in && (
        <>
          <div className="note" role="note" style={{ margin: '.5rem 0' }}>
            {account.has_client_secret ? t('np.google.signin') : t('np.google.secret')}
            {account.has_client_secret
              ? <button className="btn small" type="button" disabled={account.sign_in === 'pending'} onClick={() => { void google.signIn().then(setAccount) }}>{account.sign_in === 'pending' ? t('np.google.waiting') : t('np.google.button')}</button>
              : <>
                <button className="btn small" type="button" onClick={() => { void choosePath() }}>{t('np.google.choose')}</button>
                <button className="btn small help-btn" type="button" aria-expanded={showGuide} aria-controls="oauth-guide" onClick={() => setShowGuide((v) => !v)}>{t('np.google.howto')}</button>
              </>}
            {account.error && <span style={{ color: 'var(--bad)' }}> {account.error}</span>}
          </div>
          {!account.has_client_secret && showGuide && (
            <div id="oauth-guide" className="oauth-guide">
              <h4>{t('np.google.howto.title')}</h4>
              <ol>
                <li>{t('np.google.howto.step1')}</li>
                <li>{t('np.google.howto.step2')}</li>
                <li>{t('np.google.howto.step3')}</li>
                <li>{t('np.google.howto.step4')}</li>
                <li>{t('np.google.howto.step5')}</li>
              </ol>
              <div className="guide-links">
                <a href={GOOGLE_OAUTH_GUIDE_URL[locale]} target="_blank" rel="noopener noreferrer">{t('np.google.howto.official')}</a>
                <a href={SHEETS_SETUP_GUIDE_URL[locale]} target="_blank" rel="noopener noreferrer">{t('np.google.howto.readme')}</a>
              </div>
            </div>
          )}
        </>
      )}
      <div className="formrow"><label htmlFor="np-loc">{mode === 'google' ? t('np.url') : t('np.path')}</label>
        <div style={{ display: 'flex', gap: '.4rem' }}>
          <input autoComplete="off" id="np-loc" type="text" value={locator} placeholder={mode === 'google' ? 'https://docs.google.com/spreadsheets/d/…' : 'C:\\…\\台本.xlsx'} onChange={(e) => setLocator(e.target.value)} onBlur={() => { void inspect() }} />
          {mode === 'file' && <button className="btn" type="button" onClick={() => { void choose() }}>{t('np.choose')}</button>}
          {mode === 'google' && <button className="btn" type="button" onClick={() => { void inspect() }}>{t('np.tabs.load')}</button>}
        </div></div>
      {tabs.length > 0 && <div className="formrow"><label htmlFor="np-tab">{t('np.tab')}</label>
        <select id="np-tab" className="field" value={tab} onChange={(e) => setTab(e.target.value)}>{tabs.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}</select></div>}
      <div className="formrow"><label htmlFor="np-prefix">{t('np.prefix')}</label><input autoComplete="off" id="np-prefix" type="text" value={prefix} placeholder="ep2-" onChange={(e) => setPrefix(e.target.value)} /></div>
      <p className="muted">{t('np.prefix.note')}</p>
      {error && <p role="alert" className="error" style={{ margin: 0 }}>{error}</p>}
    </div>
  )
}

export function NewProjectDialog({ open, onClose, onPendingImport, onReadZip }: {
  open: boolean; onClose: () => void; onPendingImport: (draft: PendingProject) => void; onReadZip: () => void
}) {
  const { t } = useI18n()
  const work = useWork()
  const errorText = useErrorText()
  const nameRef = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [nameError, setNameError] = useState(false)
  const [useSource, setUseSource] = useState(true)
  const [picked, setPicked] = useState<Picked>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) { setName(''); setNameError(false); setError(null); setPicked(null); setUseSource(true) } }, [open])
  const create = async () => {
    if (!name.trim()) {
      setNameError(true)
      nameRef.current?.focus()
      return
    }
    setNameError(false)
    if (useSource && picked) {
      onPendingImport({ name: name.trim(), source: picked })
      return
    }
    setBusy(true); setError(null)
    try {
      const project = await projectsApi.create(name.trim())
      await work.reloadProjects()
      await work.selectProject(project.id)
      onClose()
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const ready = !useSource || picked !== null
  return (
    <Dialog open={open} onClose={onClose} wide title={t('np.title')}
      footer={<><button className="btn" type="button" onClick={onReadZip} disabled={busy} title={busy ? t('backup.working') : undefined}>{t('backup.project.read')}</button>
        <span className="spacer" /><button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={!ready || busy} onClick={() => { void create() }}>{useSource ? t('np.create.import') : t('np.create')}</button></>}>
      <div className="formrow">
        <label htmlFor="np-name">{t('np.name')}</label>
        <div className="field-stack">
          <input autoComplete="off" ref={nameRef} id="np-name" type="text" value={name} autoFocus maxLength={200}
            aria-invalid={nameError} aria-describedby={nameError ? 'np-name-error' : undefined}
            onChange={(e) => { setName(e.target.value); if (nameError && e.target.value.trim()) setNameError(false) }} />
          {nameError && <p id="np-name-error" className="field-error" role="alert">{t('np.name.required')}</p>}
        </div>
      </div>
      <div className="choice" style={{ margin: '.6rem 0' }} role="radiogroup" aria-label={t('np.how')}>
        <label><input type="radio" name="np-how" checked={useSource} onChange={() => setUseSource(true)} />{t('np.how.source')}</label>
        <label><input type="radio" name="np-how" checked={!useSource} onChange={() => setUseSource(false)} />{t('np.how.empty')}</label>
      </div>
      {useSource && <SourcePicker onPick={setPicked} />}
      {!useSource && <p className="muted">{t('np.empty.note')}</p>}
      {error && <p role="alert" className="error" style={{ margin: 0 }}>{error}</p>}
    </Dialog>
  )
}

export function SourceDialog({ open, onClose, onOpen }: { open: boolean; onClose: () => void; onOpen: (name: DialogName) => void }) {
  const { t } = useI18n()
  const work = useWork()
  const errorText = useErrorText()
  const [picked, setPicked] = useState<Picked>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { if (open) { setPicked(null); setError(null) } }, [open])
  const openSourceLocation = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.revealSource(work.projectId).catch((e) => setError(errorText(e)))
  }
  const openProjectFolder = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.openFolder(work.projectId).catch((e) => setError(errorText(e)))
  }
  return (
    <Dialog open={open} onClose={onClose} wide title={t('work.source.connect')} subtitle={t('np.switch.note')}
      footer={<><span className="spacer" /><button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={!picked} onClick={() => { void (async () => {
          try { await sync.connect(work.projectId!, picked!); onClose(); await work.reloadProjects(); window.setTimeout(() => onOpen('import'), 150) } catch (e) { setError(errorText(e)) } })() }}>{t('np.connect.import')}</button></>}>
      {work.projectId && (
        <div className="dialog-locations">
          <button className="btn small" type="button" disabled={!work.project?.source_kind} onClick={openSourceLocation}>{t('work.source.open')}</button>
          <button className="btn small" type="button" onClick={openProjectFolder}>{t('work.project.openFolder')}</button>
        </div>
      )}
      <SourcePicker onPick={setPicked} />
      {error && <p role="alert" className="error" style={{ margin: 0 }}>{error}</p>}
    </Dialog>
  )
}

export function EditProjectDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const nameRef = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [nameError, setNameError] = useState(false)
  const [description, setDescription] = useState('')
  useEffect(() => { if (open && work.project) { setName(work.project.name); setNameError(false); setDescription(work.project.description) } }, [open, work.project])
  const save = () => {
    if (!name.trim()) {
      setNameError(true)
      nameRef.current?.focus()
      return
    }
    setNameError(false)
    void work.run(async () => { await projectsApi.patch(work.projectId!, { name: name.trim(), description }); await work.reloadProjects(); onClose() })
  }
  return (
    <Dialog open={open} onClose={onClose} title={t('work.rename')} subtitle={work.project ? `${t('work.folder')}：${work.project.folder_name}（${t('work.folder.fixed')}）` : undefined}
      footer={<><span className="spacer" /><button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" onClick={save}>{t('common.save')}</button></>}>
      <div className="formrow">
        <label htmlFor="ep-name">{t('np.name')}</label>
        <div className="field-stack">
          <input autoComplete="off" ref={nameRef} id="ep-name" type="text" value={name} maxLength={200}
            aria-invalid={nameError} aria-describedby={nameError ? 'ep-name-error' : undefined}
            onChange={(e) => { setName(e.target.value); if (nameError && e.target.value.trim()) setNameError(false) }} />
          {nameError && <p id="ep-name-error" className="field-error" role="alert">{t('np.name.required')}</p>}
        </div>
      </div>
      <div className="formrow"><label htmlFor="ep-desc">{t('work.desc')}</label><textarea autoComplete="off" id="ep-desc" rows={4} value={description} maxLength={4000} onChange={(e) => setDescription(e.target.value)} /></div>
    </Dialog>
  )
}

export function DeleteDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const location = work.project?.folder_path ?? work.project?.folder_name
  const remove = () => {
    const id = work.projectId
    const name = work.project?.name ?? ''
    if (!id) return
    void work.run(async () => {
      await projectsApi.remove(id)
      onClose()
      await work.reloadProjects()
      work.showToast({
        key: 'work.project.removed',
        params: { name },
        tone: 'ok',
        undoMessage: 'work.project.restored',
        undo: async () => {
          await restoreProject(id)
          await work.reloadProjects()
          await work.selectProject(id)
        },
      })
    })
  }
  return (
    <Dialog open={open} onClose={onClose} title={t('work.delete.title')}
      footer={<><span className="spacer" /><button className="btn" type="button" autoFocus onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" onClick={remove}>{t('work.delete.confirm')}</button></>}>
      <p>{t('work.delete.note', { name: work.project?.name ?? '' })}</p>
      {location && (
        <div className="path-box">
          <div className="path-label">{t('work.delete.location')}</div>
          <code className="path-value">{location}</code>
        </div>
      )}
    </Dialog>
  )
}

const WarnIcon = () => (
  <svg className="i warn-icon" viewBox="0 0 24 24" aria-hidden="true">
    <path d="M12 3 2.5 20h19L12 3z" />
    <path d="M12 9v5" />
    <circle cx="12" cy="17" r=".8" fill="currentColor" stroke="none" />
  </svg>
)

export function PasteDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const errorText = useErrorText()
  const [text, setText] = useState('')
  const [renumberDuplicates, setRenumberDuplicates] = useState(false)
  const [preview, setPreview] = useState<PastePreviewResult | null>(null)
  const [previewing, setPreviewing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const reqId = useRef(0)
  useEffect(() => {
    if (!open) return
    setText(''); setRenumberDuplicates(false); setPreview(null); setPreviewing(false); setError(null)
  }, [open])
  useEffect(() => {
    if (!open) return
    if (!text.trim() || !work.projectId) {
      reqId.current += 1
      setPreview(null); setPreviewing(false); setError(null)
      return
    }
    const id = ++reqId.current
    setPreviewing(true); setError(null)
    const timer = window.setTimeout(() => {
      pasteApi.preview(work.projectId!, text, renumberDuplicates)
        .then((res) => { if (reqId.current === id) { setPreview(res); setPreviewing(false) } })
        .catch((e) => { if (reqId.current === id) { setError(errorText(e)); setPreview(null); setPreviewing(false) } })
    }, 120)
    return () => window.clearTimeout(timer)
  }, [open, text, work.projectId, renumberDuplicates]) // eslint-disable-line react-hooks/exhaustive-deps

  const renumbered = preview?.renumbered ?? 0
  const countText = !text.trim()
    ? t('paste.count', { n: 0 })
    : previewing && !preview
      ? t('work.loading')
      : preview && renumbered > 0
        ? t('paste.count.renumbered', { n: preview.add, r: renumbered })
        : preview && preview.skip > 0
          ? t('paste.count.skip', { n: preview.add, m: preview.skip })
          : preview && preview.mode === 'table'
            ? t('paste.count.add', { n: preview.add })
            : preview
              ? t('paste.count', { n: preview.add })
              : ''
  const detectedCols = preview?.mode === 'table' ? [...preview.columns, ...preview.passthrough] : []
  const addCount = preview && !previewing ? preview.add : 0
  const addLabel = addCount > 0 ? t('paste.add.count', { n: addCount }) : t('paste.add.empty')
  const showRenumberOption = Boolean(preview && (preview.skip > 0 || renumbered > 0 || (renumberDuplicates && preview.mode === 'table')))
  return (
    <Dialog open={open} onClose={onClose} title={t('work.paste')} subtitle={t('paste.note')}
      footer={<><span className="num" role="status">{countText}</span><span className="spacer" /><button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={!preview || preview.add === 0 || previewing} onClick={() => { void work.run(async () => { await pasteApi.apply(work.projectId!, text, null, renumberDuplicates); await work.reload(); onClose() }) }}>{addLabel}</button></>}>
      {detectedCols.length > 0 && <div className="paste-info" role="status">{t('paste.table.detected', { cols: detectedCols.join('、') })}</div>}
      <textarea autoComplete="off" rows={12} value={text} aria-label={t('work.paste')} placeholder={'あかり：おはよう！\nうき：ねえ、ちょっと聞いてくれる？'} onChange={(e) => setText(e.target.value)} style={{ inlineSize: '100%' }} />
      {preview && preview.skip > 0 && (
        <div className="note paste-warn" role="status">
          <WarnIcon />
          <span>{preview.add === 0 ? t('paste.skip.all', { m: preview.skip }) : t('paste.skip.some', { n: preview.add, m: preview.skip })}</span>
        </div>
      )}
      {showRenumberOption && (
        <label className="paste-option">
          <input type="checkbox" checked={renumberDuplicates} onChange={(e) => setRenumberDuplicates(e.target.checked)} />
          {t('paste.renumber')}
        </label>
      )}
      {error && <p role="alert" className="error" style={{ margin: '.4rem 0 0' }}>{error}</p>}
    </Dialog>
  )
}

export function BulkEditDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const [values, setValues] = useState<Record<string, string>>({})
  useEffect(() => { if (open) setValues({}) }, [open])
  const FIELDS: { key: string; label: MessageKey }[] = [{ key: 'speaker', label: 'work.col.speaker' }, { key: 'ref_set_name', label: 'work.refset' }, { key: 'style_caption', label: 'work.style' }, { key: 'speed', label: 'work.speed' }, { key: 'voice_caption', label: 'work.vc' }]
  const changes = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== undefined).map(([k, v]) => [k, k === 'speed' ? (v === '' ? null : Number(v)) : v]))
  // Q-13: speaker and reference group pick from what exists, or take typed text (the same ComboBox as the line details).
  // Q-13b: the same list as the line details (pictures, speaker groups).
  const [speakers, setSpeakers] = useState<SpeakerSummary[]>([])
  const [groups, setGroups] = useState<SpeakerGroup[]>([])
  useEffect(() => {
    if (!open) return
    let active = true
    speakersApi.list().then((list) => { if (active) setSpeakers(list) }).catch(() => undefined)
    speakerGroups.list().then((list) => { if (active) setGroups(list) }).catch(() => undefined)
    return () => { active = false }
  }, [open])
  const registered = new Set(speakers.map((item) => item.display_name.trim()).filter(Boolean))
  const speakerChoices = speakerOptions({
    t, projectSpeakers: work.lines.map((line) => line.speaker), characters: speakers, groups, isRegistered: (name) => registered.has(name),
  })
  const chosenSpeaker = 'speaker' in values ? values.speaker.trim() : ''
  const speakerNames = chosenSpeaker ? [chosenSpeaker]
    : [...new Set(work.lines.filter((line) => work.selected.has(line.id)).map((line) => line.speaker.trim()))]
  const refOptions = [...new Set(speakers.filter((item) => speakerNames.includes(item.display_name.trim())).flatMap((item) => item.ref_sets))]
    .map((value) => ({ value }))
  return (
    <Dialog open={open} onClose={onClose} title={t('work.bulk')} subtitle={t('bulk.note', { n: work.selected.size })}
      footer={<><span className="spacer" /><button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={Object.keys(changes).length === 0} onClick={() => { void work.run(async () => { await work.bulkLines([...work.selected], 'set', changes); onClose() }) }}>{t('bulk.apply')}</button></>}>
      {FIELDS.map((f) => (
        <div className="formrow" key={f.key}>
          <label><input type="checkbox" checked={f.key in values} onChange={(e) => { const next = { ...values }; if (e.target.checked) next[f.key] = ''; else delete next[f.key]; setValues(next) }} /> {t(f.label)}</label>
          {/* Q-13b: every field can be used straight away; choosing or typing ticks its checkbox. */}
          {f.key === 'speaker' || f.key === 'ref_set_name'
            ? <ComboBox id={`bulk-${f.key}`} label={t(f.label)} className="input" value={values[f.key] ?? ''}
              onChange={(value) => setValues((current) => ({ ...current, [f.key]: value }))}
              toggleLabel={t(f.key === 'speaker' ? 'work.speaker.suggestions' : 'work.refset.suggestions')}
              emptyLabel={t(f.key === 'speaker' ? 'work.suggestions.empty' : 'work.refset.none')}
              options={f.key === 'speaker' ? speakerChoices : refOptions} />
            : <input autoComplete="off" type="text" value={values[f.key] ?? ''} aria-label={t(f.label)} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })} />}
        </div>
      ))}
      <p className="muted">{t('bulk.empty')}</p>
    </Dialog>
  )
}
