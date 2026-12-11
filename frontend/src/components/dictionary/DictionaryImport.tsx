import { useState } from 'react'
import { ApiError } from '../../api/client'
import { dictionaries, type FileFormat, type ImportPreview } from '../../api/dictionaries'
import { sync } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { timestampSuffix } from '../../app/fileNames'
import { Dialog } from '../ui/Dialog'

export function DictionaryImport({ id, format, onClose, onSaved }: {
  id: string; format: FileFormat | 'google'; onClose: () => void; onSaved: () => Promise<void>
}) {
  const { t } = useI18n()
  const [file, setFile] = useState<File>()
  const [locator, setLocator] = useState('')
  const [sheet, setSheet] = useState('')
  const [tabs, setTabs] = useState<{ id: string | null; name: string }[]>()
  const [preview, setPreview] = useState<ImportPreview>()
  const [error, setError] = useState<MessageKey>()
  const [busy, setBusy] = useState(false)

  async function advance() {
    setBusy(true)
    setError(undefined)
    try {
      if (preview) {
        await dictionaries.importApply(id, preview)
        await onSaved()
        onClose()
      } else if (format === 'google') {
        if (!tabs) {
          const info = await sync.inspect('google', locator.trim())
          setTabs(info.tabs)
          setSheet(info.tabs.find((tab) => tab.id === info.selected_tab_id)?.name ?? info.tabs[0]?.name ?? '')
        } else {
          setPreview(await dictionaries.importPreview(id, { format, locator: locator.trim(), tab_name: sheet }))
        }
      } else if (file) {
        if (file.size > 10_000_000) throw new ApiError('dictionary_invalid', 422)
        setPreview(await dictionaries.importPreview(id, { format, content: await file.text() }))
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === 'preview_expired') setPreview(undefined)
      setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    } finally {
      setBusy(false)
    }
  }

  const canAdvance = preview ? preview.add + preview.replace > 0 : format === 'google' ? Boolean(tabs ? sheet : locator.trim()) : Boolean(file)
  return <Dialog open title={t(`dict.import.${format}`)} onClose={onClose} footer={<>
    <button type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>
    <button type="button" className="btn primary" disabled={busy || !canAdvance} onClick={() => { void advance() }}>
      {t(preview ? 'dict.applyImport' : format === 'google' && !tabs ? 'dict.loadTabs' : 'dict.reviewImport')}
    </button>
  </>}>
    {preview ? <p role="status">{t('dict.importCounts', { add: preview.add, replace: preview.replace })}</p> : format === 'google' ? (
      <fieldset disabled={busy} className="dict-fields">
        <label className="dict-field">{t('dict.sheetLocator')}
          <input autoFocus autoComplete="off" value={locator} onChange={(e) => { setLocator(e.target.value); setTabs(undefined); setSheet('') }} />
        </label>
        {tabs && <label className="dict-field">{t('dict.sheetTab')}
          <select value={sheet} onChange={(e) => setSheet(e.target.value)}>
            {tabs.map((tab) => <option key={tab.name}>{tab.name}</option>)}
          </select>
        </label>}
      </fieldset>
    ) : <label className="dict-field">{t('dict.importFile')}
      <input autoFocus type="file" accept={format === 'csv' ? '.csv,text/csv' : '.json,application/json'} disabled={busy}
        onChange={(e) => setFile(e.target.files?.[0])} />
    </label>}
    {busy && <p role="status">{t('dict.loading')}</p>}
    {error && <p role="alert" className="error">{t(error)}</p>}
  </Dialog>
}

export async function downloadDictionary(id: string, name: string, format: FileFormat) {
  const { content } = await dictionaries.export(id, format)
  const url = URL.createObjectURL(new Blob([content], { type: format === 'csv' ? 'text/csv;charset=utf-8' : 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${name.replace(/[<>:"/\\|?*]/g, '_')}${timestampSuffix()}.${format}`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
