import { usePddMode } from '../../app/PddMode'
import { useId, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { speakers, type Speaker, type SpeakerGroup, type SpeakerSettings, type VoiceMode } from '../../api/speakers'
import { useI18n } from '../../i18n'
import { Item, Menu } from '../ui/Menu'
import { SpeakerAvatar } from './SpeakerAvatar'
import { AutoField, FileButton, ReorderList } from './SpeakerControls'
import { adapterUpload, referenceDuration, squareSpeakerImage } from './files'

const MODELS: VoiceMode[] = ['reference', 'voice_caption', 'speaker_inversion', 'none']
const STRENGTHS = { text: 3, speaker: 5, voice: 3, style: 5, tag: 5 } as const
const AUDIO_TYPES = '.wav,.flac,.mp3,.ogg,.opus,.m4a,.aac,.webm'
export type SaveSpeaker = (operation: () => Promise<Speaker>, handleError?: (error: unknown) => boolean) => void
type RevealClip = (groupId: string, clipId: string) => void

export function SpeakerSettingsPanel({ speaker, save, onRevealClip, normalModel, speakerGroups = [] }: {
  speaker: Speaker; save: SaveSpeaker; onRevealClip: RevealClip; normalModel: boolean
  /** The speaker groups to choose from (docs/STAGE_S.md S-3d). */
  speakerGroups?: SpeakerGroup[]
}) {
  const { t } = useI18n()
  const pdd = usePddMode()
  const [confirmed, setConfirmed] = useState(false)
  const [strengthRevision, setStrengthRevision] = useState(0)
  const { id } = speaker
  const patch = (values: Partial<SpeakerSettings>) => save(() => speakers.patch(id, values))
  const numericValue = (value: string) => value.trim() ? Number(value) : null
  return <div className="speaker-settings">
    <div className="speaker-actions speaker-image">
      <SpeakerAvatar name={speaker.display_name} registered image={speaker.image_url} />
      <FileButton label={t('speaker.changeImage')} accept="image/png,image/jpeg,image/webp"
        onFiles={([file]) => save(async () => speakers.image(id, await squareSpeakerImage(file)))} />
      <button type="button" className="btn" disabled={!speaker.image_url}
        onClick={() => save(() => speakers.removeAsset(id, 'image'))}>{t('speaker.remove')}</button>
    </div>
    <AutoField label={t('speaker.name')} value={speaker.display_name} required onSave={(display_name) => patch({ display_name })} />
    <SpeakerIdField speaker={speaker} save={save} />
    <label className="speaker-field"><span>{t('speakerGroup.field')}</span>
      <select value={speaker.speaker_group_id ?? ''} onChange={(e) => {
        // Read the choice now: the save runs later, after the select has been redrawn.
        const speaker_group_id = e.target.value || null
        save(() => speakers.patch(id, { speaker_group_id }))
      }}>
        <option value="">{t('speakerGroup.none')}</option>
        {speakerGroups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}
      </select>
      {!speakerGroups.length && <small className="speaker-muted">{t('speakerGroup.fieldHint')}</small>}
    </label>
    <AutoField label={t('speaker.style')} value={speaker.default_style_caption} multiline onSave={(default_style_caption) => patch({ default_style_caption })} />
    <AutoField label={t('speaker.speed')} value={String(speaker.default_speed ?? '')}
      type="number" min={0.25} max={4} step="any" onSave={(value) => patch({ default_speed: numericValue(value) })} />
    <label className="speaker-field"><span>{t('work.seed')}</span>
      <select value={speaker.seed_mode} onChange={(e) => patch({ seed_mode: e.target.value === 'fixed' ? 'fixed' : 'random' })}>
        <option value="random">{t('speaker.seedRandom')}</option>
        <option value="fixed">{t('speaker.seedFixed')}</option>
      </select>
    </label>
    {speaker.seed_mode === 'fixed' && <AutoField label={t('speaker.fixedValue')} type="number" min={0} max={0xffffffff} step={1}
      required value={String(speaker.fixed_seed ?? 0)} onSave={(value) => patch({ fixed_seed: Number(value) })} />}
    <label className="speaker-field"><span>{t('speaker.voiceMode')}</span>
      <select value={speaker.voice_mode} onChange={(e) => patch({ voice_mode: e.target.value as VoiceMode })}>
        {MODELS.map((mode) => <option key={mode} value={mode}>{t(`speaker.mode.${mode}`)}</option>)}
      </select>
    </label>
    {speaker.voice_mode === 'voice_caption' &&
      <AutoField label={t('speaker.mode.voice_caption')} value={speaker.voice_caption} multiline onSave={(voice_caption) => patch({ voice_caption })} />}
    {speaker.voice_mode === 'reference' && <ReferenceGroups speaker={speaker} save={save} onRevealClip={onRevealClip} />}
    <fieldset className="speaker-fieldset" disabled={!normalModel}>
      <legend>Speaker Inversion</legend>
      {speaker.si_name && <div className="speaker-actions">
        <span>{speaker.si_name}</span>
        <button type="button" className="btn" onClick={() => save(() => speakers.removeAsset(id, 'si'))}>{t('speaker.remove')}</button>
      </div>}
      <label className="speaker-actions"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />{t('speaker.v5Confirm')}</label>
      <FileButton label={t('speaker.chooseInversion')} accept=".safetensors" disabled={!confirmed || !normalModel}
        onFiles={([file]) => {
          setConfirmed(false)
          save(() => speakers.inversion(id, file, 'Irodori-TTS-v5-Small'))
        }} />
      {!normalModel && <p className="speaker-muted">{t('error.character_normal_only')}</p>}
    </fieldset>
    <fieldset className="speaker-fieldset" disabled={!normalModel}>
      <legend>LoRA</legend>
      {speaker.lora_name && <div className="speaker-actions">
        <span>{speaker.lora_name}</span>
        <button type="button" className="btn" onClick={() => save(() => speakers.removeAsset(id, 'lora'))}>{t('speaker.remove')}</button>
      </div>}
      <FileButton directory disabled={!normalModel} label={t('speaker.chooseLora')}
        onFiles={(files) => save(async () => speakers.lora(id, adapterUpload(files)))} />
      {!normalModel && <p className="speaker-muted">{t('error.character_normal_only')}</p>}
    </fieldset>
    <details className="speaker-fieldset">
      <summary>{t('speaker.advanced')}</summary>
      {pdd && <p className="speaker-muted">{t('settings.engine.pddCfg')}</p>}
      <fieldset className="speaker-settings" disabled={pdd} key={strengthRevision}>
        <legend>{t('work.cfg')}</legend>
        {Object.entries(STRENGTHS).map(([key, value]) => <AutoField key={key}
          label={t(`work.cfg.${key as keyof typeof STRENGTHS}`)} type="number" min={0} max={20} step="any" required
          value={String(speaker.cfg[key] ?? value)}
          onSave={(entry) => patch({ cfg: { [key]: Number(entry) } })} />)}
        <button className="btn" type="button" onClick={() => save(async () => {
          const updated = await speakers.patch(id, { cfg: {} })
          setStrengthRevision((n) => n + 1)
          return updated
        })}>{t('speaker.resetStrengths')}</button>
      </fieldset>
    </details>
  </div>
}

function SpeakerIdField({ speaker, save }: { speaker: Speaker; save: SaveSpeaker }) {
  const { t } = useI18n()
  const id = useId()
  const errorId = `${id}-error`
  const [draft, setDraft] = useState<string | null>(null)
  const [invalid, setInvalid] = useState(false)
  const lastRequest = useRef<{ slug: string } | null>(null)
  const input = useRef<HTMLInputElement>(null)

  return <div className="speaker-field speaker-slug">
    <label htmlFor={id}>ID</label>
    <input id={id} ref={input} autoComplete="off" spellCheck={false} autoCapitalize="none" required
      pattern="[a-zA-Z0-9]{1,60}" maxLength={200} value={draft ?? speaker.slug}
      aria-invalid={invalid} aria-describedby={invalid ? errorId : undefined}
      onChange={(e) => {
        setDraft(e.currentTarget.value)
        if (e.currentTarget.value === speaker.slug && lastRequest.current === null) setInvalid(false)
      }}
      onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) e.currentTarget.blur() }}
      onBlur={(e) => {
        const slug = e.currentTarget.value
        if (slug === (lastRequest.current?.slug ?? speaker.slug) || !e.currentTarget.reportValidity()) return
        const request = { slug }
        lastRequest.current = request
        save(async () => {
          const updated = await speakers.patch(speaker.id, request)
          if (lastRequest.current === request) {
            lastRequest.current = null
            setInvalid(false)
            setDraft((value) => value === slug ? null : value)
          }
          return updated
        }, (error) => {
          const conflict = error instanceof ApiError && error.messageKey === 'error.character_slug_taken'
          if (lastRequest.current === request) {
            lastRequest.current = null
            if (conflict && input.current?.value !== speaker.slug) setInvalid(true)
          }
          return conflict
        })
      }} />
    <span id={errorId} className="speaker-slug-error" aria-live="polite" aria-atomic="true">
      {invalid ? t('speaker.slugInvalid') : ''}
    </span>
  </div>
}

function ReferenceGroups({ speaker, save, onRevealClip }: { speaker: Speaker; save: SaveSpeaker; onRevealClip: RevealClip }) {
  const { t } = useI18n()
  const [name, setName] = useState('')
  const { id, ref_sets: groups } = speaker
  const reorder = (ids: string[]) => save(() => speakers.reorderGroups(id, ids))
  const step = (groupId: string, offset: number) => {
    const ids = groups.map((group) => group.id)
    const index = ids.indexOf(groupId)
    ids.splice(index, 1)
    ids.splice(index + offset, 0, groupId)
    reorder(ids)
  }
  return <section aria-label={t('speaker.groups')} className="speaker-groups">
    <h3>{t('speaker.groups')}</h3>
    <div className="speaker-group-order"><ReorderList items={groups} label={t('speaker.groups')} onReorder={reorder}
      render={(group) => <fieldset className="speaker-fieldset">
        <legend>{group.name}</legend>
        <div className="speaker-actions">
          <button type="button" className="btn" aria-pressed={group.is_default}
            onClick={() => save(() => speakers.patchGroup(id, group.id, { is_default: true }))}>
            {group.is_default ? `★ ${t('speaker.defaultGroup')}` : `☆ ${t('speaker.setDefaultGroup')}`}
          </button>
          <button type="button" className="btn" disabled={groups.length === 1}
            onClick={() => save(() => speakers.deleteGroup(id, group.id))}>{t('speaker.deleteGroup')}</button>
          <Menu id={`speaker-group-options-${group.id}`} label={t('speaker.groupActions', { name: group.name })} trigger="⋯">
            <Item disabled={groups[0]?.id === group.id} onClick={() => step(group.id, -1)}>{t('speaker.groupUp')}</Item>
            <Item disabled={groups.at(-1)?.id === group.id} onClick={() => step(group.id, 1)}>{t('speaker.groupDown')}</Item>
          </Menu>
        </div>
        <AutoField label={t('speaker.groupName')} value={group.name} required
          onSave={(name) => save(() => speakers.patchGroup(id, group.id, { name }))} />
        <ReorderList items={group.clips} label={t('speaker.references')}
          onReorder={(ids) => save(() => speakers.reorderClips(id, group.id, ids))}
          render={(clip) => {
            const revealLabel = t('speaker.revealClip', { name: clip.name })
            return <>
              <span className="speaker-clip-name">{clip.name}</span>
              <span title={t(clip.verified ? 'speaker.verified' : 'speaker.unreadable')} aria-label={t(clip.verified ? 'speaker.verified' : 'speaker.unreadable')}>
                {clip.verified ? '✓' : '✕'}
              </span>
              <button type="button" className="btn small icon-btn speaker-clip-reveal"
                aria-label={revealLabel} title={revealLabel} onClick={() => onRevealClip(group.id, clip.id)}>
                <svg className="i" aria-hidden="true"><use href="#i-folder" /></svg>
              </button>
              <button type="button" className="btn small" aria-label={t('speaker.removeClip', { name: clip.name })}
                onClick={() => save(() => speakers.deleteClip(id, group.id, clip.id))}>✕</button>
            </>
          }} />
        <div className="speaker-actions">
          <FileButton label={t('speaker.addClips')} multiple accept={AUDIO_TYPES}
            onFiles={(files) => {
              for (const file of files) save(async () => speakers.addClip(id, group.id, file, await referenceDuration(file)))
            }} />
          <span className="speaker-muted">{t('speaker.groupDuration', {
            n: group.clips.reduce((total, clip) => total + (clip.verified ? clip.duration_sec ?? 0 : 0), 0).toFixed(1),
          })}</span>
        </div>
      </fieldset>} />
    </div>
    <form className="speaker-actions" onSubmit={(e) => {
      e.preventDefault()
      const value = name.trim()
      if (!value) return
      save(async () => {
        const updated = await speakers.addGroup(id, value)
        setName((draft) => draft.trim() === value ? '' : draft)
        return updated
      })
    }}>
      <label className="speaker-field"><span>{t('speaker.newGroupName')}</span>
        <input autoComplete="off" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <button type="submit" className="btn" disabled={!name.trim()}>{t('speaker.addGroup')}</button>
    </form>
  </section>
}
