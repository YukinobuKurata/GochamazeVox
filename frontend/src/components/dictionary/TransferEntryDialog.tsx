import { useEffect, useId, useState } from 'react'
import { ApiError } from '../../api/client'
import { dictionaries, type Dictionary, type Entry, type TransferLook } from '../../api/dictionaries'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'

const KINDS = ['common', 'character', 'project'] as const

/**
 * 「別の辞書へ移す・コピーする」 (docs/STAGE_S.md S-8). Opened by dropping an entry on a dictionary in the left column
 * (`to` given) or from the entry editor (the target is chosen here). Before anything is saved it shows how many lines
 * would read differently when moved and when copied, and whether the target already has the same word.
 */
export function TransferEntryDialog({ entry, from, to, all, onClose, onDone }: {
  entry: Entry
  from: Dictionary
  to?: Dictionary
  all: Dictionary[]
  onClose: () => void
  onDone: (target: Dictionary, mode: 'move' | 'copy') => void
}) {
  const { t } = useI18n()
  const id = useId()
  const [targetId, setTargetId] = useState(to?.id ?? '')
  const [looks, setLooks] = useState<{ move: TransferLook; copy: TransferLook } | null>(null)
  const [overwrite, setOverwrite] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey>()
  const target = all.find((item) => item.id === targetId)
  const fail = (err: unknown) => setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')

  useEffect(() => {
    setLooks(null)
    setOverwrite(false)
    if (!targetId) return
    let active = true
    const look = (mode: 'move' | 'copy') => dictionaries.transfer(from.id, entry.id, { target_id: targetId, mode })
    Promise.all([look('move'), look('copy')]).then(([move, copy]) => { if (active) setLooks({ move, copy }) })
      .catch((err: unknown) => { if (active) fail(err) })
    return () => { active = false }
  }, [targetId, from.id, entry.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const conflict = Boolean(looks?.move.conflict)
  const ready = Boolean(target && looks) && (!conflict || overwrite) && !busy
  const run = async (mode: 'move' | 'copy') => {
    if (!target || !ready) return
    setBusy(true)
    setError(undefined)
    try {
      await dictionaries.transfer(from.id, entry.id, { target_id: target.id, mode, overwrite, apply: true })
      onDone(target, mode)
    } catch (err) {
      fail(err)
      setBusy(false)
    }
  }

  return <Dialog open title={t('dict.transfer.title')} onClose={onClose} footer={<>
    <button type="button" className="btn" onClick={onClose}>{t('dict.transfer.cancel')}</button>
    <button type="button" className="btn" disabled={!ready} onClick={() => { void run('copy') }}>{t('dict.transfer.copy')}</button>
    <button type="button" className="btn primary" disabled={!ready} onClick={() => { void run('move') }}>{t('dict.transfer.move')}</button>
  </>}>
    <div className="dict-transfer">
      <p>{t('dict.transfer.intro', { word: entry.surface, from: from.name })}</p>
      {to ? <p><strong>{t('dict.transfer.to', { name: to.name })}</strong></p> : <label className="dict-field">{t('dict.transfer.target')}
        <select autoFocus value={targetId} onChange={(event) => setTargetId(event.target.value)}>
          <option value="">{t('dict.transfer.choose')}</option>
          {KINDS.map((kind) => <optgroup key={kind} label={t(`dict.kind.${kind}`)}>
            {all.filter((item) => item.kind === kind && item.id !== from.id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </optgroup>)}
        </select>
      </label>}
      {target && !looks && !error && <p role="status">{t('dict.transfer.looking')}</p>}
      {looks && <ul className="dict-transfer-looks" role="status">
        <li>{t('dict.transfer.lookMove', { n: looks.move.impact.count })}</li>
        <li>{t('dict.transfer.lookCopy', { n: looks.copy.impact.count })}</li>
      </ul>}
      {conflict && target && <div className="dict-transfer-conflict">
        <p role="alert">{t('dict.transfer.conflict', { to: target.name, word: entry.surface })}</p>
        <label><input id={`${id}-overwrite`} type="checkbox" checked={overwrite} onChange={(event) => setOverwrite(event.target.checked)} />
          {' '}{t('dict.transfer.overwrite', { to: target.name, word: entry.surface })}</label>
      </div>}
      {error && <p role="alert" className="error">{t(error)}</p>}
    </div>
  </Dialog>
}
