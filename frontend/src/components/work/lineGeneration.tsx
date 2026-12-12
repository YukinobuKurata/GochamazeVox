import { useEffect, useLayoutEffect, useState } from 'react'
import { ApiError } from '../../api/client'
import { patchSettings } from '../../api/settings'
import { colab, generation, type ColabStatus, type Line } from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork, type GenerationRequest } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'

const NO_LORA_KEY = 'work.no-lora'

type Confirmation = { kind: 'count' | 'colab'; request: GenerationRequest }

export function useLineGeneration(chosen: Line[], focused: Line | undefined) {
  const { t } = useI18n()
  const work = useWork()
  const location = work.generationLocation
  const ids = chosen.length ? chosen.map((line) => line.id) : focused ? [focused.id] : []
  const [invalidCount, setInvalidCount] = useState<string | null>(null)
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [noLora, setNoLoraState] = useState(() => {
    try { return localStorage.getItem(NO_LORA_KEY) === '1' } catch { return false }
  })

  useEffect(() => setInvalidCount(null), [work.takeCount])
  useLayoutEffect(() => setConfirmation(null), [work.projectId])

  const setNoLora = (value: boolean) => {
    setNoLoraState(value)
    try { localStorage.setItem(NO_LORA_KEY, value ? '1' : '0') } catch { /* storage may be blocked */ }
  }
  const target = chosen.length ? t('work.gen.target.n', { n: chosen.length })
    : focused ? t('work.gen.target.id', { id: focused.source_id }) : ''
  const extras = [target, noLora ? t('work.gen.tag.nolora') : ''].filter(Boolean).join(t('work.gen.sep'))
  const verb = location === 'colab' ? t('work.gen.verb.colab') : t('work.gen')
  const label = extras ? t('work.gen.label', { verb, extras }) : verb

  const submit = (request: GenerationRequest, consent = false) =>
    work.withSavedLines(request.project_id, request.line_ids, async (isCurrent) => {
      try {
        const result = await generation.create(request)
        if (!isCurrent()) return
        if (result.skipped_line_ids.length) work.showToast({ key: 'work.skipped', params: { n: result.skipped_line_ids.length }, tone: 'ok' })
        await work.reload()
      } catch (error) {
        if (error instanceof ApiError && error.code === 'colab_consent_required') {
          if (isCurrent()) setConfirmation({ kind: 'colab', request })
        } else throw error
      }
    }, consent ? () => patchSettings({ colab_consented: true }) : undefined)

  const blocked = work.generationBusy || confirmation !== null
  const unavailable = blocked || location === null || invalidCount !== null
  const generate = (lineIds: string[]) => {
    if (!work.projectId || !location || unavailable || !lineIds.length) return
    const request = { project_id: work.projectId, line_ids: lineIds, count: work.takeCount, no_lora: noLora, location }
    if (request.count > 50) setConfirmation({ kind: 'count', request })
    else void submit(request)
  }
  const accept = () => {
    if (!confirmation || confirmation.request.project_id !== work.projectId) return
    setConfirmation(null)
    if (confirmation.kind === 'count') void submit({ ...confirmation.request, confirm_over_limit: true })
    else void submit(confirmation.request, true)
  }
  const changeCount = (value: string) => {
    const count = Number(value)
    if (!/^\d+$/.test(value) || count < 1 || count > 200) setInvalidCount(value)
    else { setInvalidCount(null); work.setTakeCount(count) }
  }
  const stepCount = (delta: number) => {
    const count = invalidCount && /^\d+$/.test(invalidCount) ? Number(invalidCount) : work.takeCount
    changeCount(String(Math.min(200, Math.max(1, count + delta))))
  }

  return { ids, label, location, noLora, setNoLora, invalidCount, changeCount, stepCount,
    confirmation, accept, cancel: () => setConfirmation(null), generate, blocked, unavailable }
}

export function LineGenerationDialogs({ confirmation, cancel, accept }: {
  confirmation: Confirmation | null
  cancel: () => void
  accept: () => void
}) {
  const { t } = useI18n()
  const [colabCheck, setColabCheck] = useState<ColabStatus | 'checking' | null>(null)
  const confirmingColab = confirmation?.kind === 'colab'
  useEffect(() => {
    if (!confirmingColab) { setColabCheck(null); return }
    let active = true
    setColabCheck('checking')
    void colab.status(true).then((status) => { if (active) setColabCheck(status) })
      .catch(() => { if (active) setColabCheck(null) })
    return () => { active = false }
  }, [confirmingColab])
  return <>
    <Dialog open={confirmation?.kind === 'count'} onClose={cancel} title={t('work.count.confirm.title')}
      footer={<><span className="spacer" /><button className="btn" type="button" autoFocus onClick={cancel}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" onClick={accept}>{t('work.gen')}</button></>}>
      <p>{t('work.count.confirm.body', { n: confirmation?.request.count ?? 0 })}</p>
    </Dialog>
    <Dialog open={confirmingColab} onClose={cancel} title={t('work.colab.consent.title')}
      footer={<><span className="spacer" /><button className="btn" type="button" autoFocus onClick={cancel}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" onClick={accept}>{t('work.colab.consent.ok')}</button></>}>
      <p>{t('work.colab.consent.body1')}</p>
      <ul>
        <li>{t('work.colab.consent.send')}</li>
        <li>{t('work.colab.consent.units')}</li>
        <li>{t('work.colab.consent.wait')}</li>
        <li>{t('work.colab.consent.cli')}</li>
      </ul>
      <p className="muted" role="status">{colabCheck === 'checking' ? t('work.colab.check.checking')
        : colabCheck?.balance != null ? t('work.colab.check.balance', { n: colabCheck.balance })
        : colabCheck?.cli_found === false ? t('work.colab.check.nocli')
        : colabCheck?.logged_in === false ? t('work.colab.check.login') : ''}</p>
    </Dialog>
  </>
}
