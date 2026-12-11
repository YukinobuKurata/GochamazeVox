import { useEffect, useState } from 'react'
import { bySpeakerGroup, speakerGroups, type SpeakerGroup, type SpeakerSummary } from '../../api/speakers'
import { useI18n } from '../../i18n'
import { Dialog } from '../ui/Dialog'
import { Item, Menu, Sep } from '../ui/Menu'
import { SideSearch, SideSection, matchesQuery, normalizeQuery, useSections } from '../ui/SideSections'
import { SpeakerAvatar } from './SpeakerAvatar'
import { ReorderList, dropSide } from './SpeakerControls'

type GroupDialog = { kind: 'add' } | { kind: 'rename' | 'delete'; group: SpeakerGroup }
type Drag = { kind: 'speaker' | 'group'; id: string }
type Over = { row: string; side: 'before' | 'after' } | { head: string; side?: 'before' | 'after' }

/**
 * The left column of the speakers screen (docs/STAGE_S.md S-3c): speakers under their speaker group, each group
 * opening and closing like the dictionary screen, a search box, and the speaker groups' own actions.
 * Speakers are dragged within their group, onto another group's head (to its end) or between another group's speakers
 * (S-9); speaker groups are dragged by the grip on their head (S-10). The settings field and the 「⋯」 menus do the same
 * without dragging.
 */
export function SpeakerList({ rows, groups, selected, onSelect, onReorder, onMove, onGroups, run }: {
  rows: SpeakerSummary[]
  groups: SpeakerGroup[]
  selected: string | null
  onSelect: (id: string) => void
  /** The whole order of speakers, every id once. */
  onReorder: (ids: string[]) => void
  /** A speaker moved to another speaker group (null: 「話者グループなし」), with the whole new order. */
  onMove: (id: string, groupId: string | null, order: string[]) => void
  onGroups: (groups: SpeakerGroup[]) => void
  run: (operation: () => Promise<void>) => void
}) {
  const { t } = useI18n()
  const [search, setSearch] = useState('')
  const query = normalizeQuery(search)
  const sections = useSections('speakers.sections', query)
  const [dialog, setDialog] = useState<GroupDialog | null>(null)
  const [name, setName] = useState('')
  const close = () => setDialog(null)
  // The section holding the chosen speaker opens, so the choice is always in view.
  const selectedGroup = rows.find((row) => row.id === selected)?.speaker_group_id
  const known = groups.some((group) => group.id === selectedGroup)
  useEffect(() => {
    if (selected && groups.length) sections.setOpen(known && selectedGroup ? selectedGroup : 'none', true)
  }, [selected, selectedGroup, known]) // eslint-disable-line react-hooks/exhaustive-deps
  const change = (operation: () => Promise<SpeakerGroup[]>) => run(async () => { onGroups(await operation()) })
  const [drag, setDrag] = useState<Drag | null>(null)
  const [over, setOver] = useState<Over | null>(null)
  const endDrag = () => { setDrag(null); setOver(null) }
  const groupOf = (speaker: SpeakerSummary | undefined) =>
    speaker?.speaker_group_id && groups.some((group) => group.id === speaker.speaker_group_id) ? speaker.speaker_group_id : null

  /** Put a speaker into `groupId` next to `target` (or at the group's end), keeping everyone else in place. */
  const place = (id: string, groupId: string | null, target: string | null, side: 'before' | 'after' = 'after') => {
    const order = rows.map((row) => row.id).filter((other) => other !== id)
    let at: number
    if (target) at = order.indexOf(target) + (side === 'after' ? 1 : 0)
    else {
      const last = order.map((other) => rows.find((row) => row.id === other)).reduce((index, row, i) => groupOf(row) === groupId ? i : index, -1)
      at = last < 0 ? order.length : last + 1
    }
    order.splice(at, 0, id)
    if (groupOf(rows.find((row) => row.id === id)) !== groupId) onMove(id, groupId, order)
    else onReorder(order)
  }

  const item = (speaker: SpeakerSummary) => <button type="button" className="speaker-list-item" aria-current={speaker.id === selected}
    onClick={() => onSelect(speaker.id)}>
    <SpeakerAvatar name={speaker.display_name} registered image={speaker.image_url} />
    <span>
      <strong>{speaker.display_name}</strong>
      <small>{t(`speaker.mode.${speaker.voice_mode}`)} · {t('speaker.groupCount', { n: speaker.ref_sets.length })}</small>
    </span>
  </button>
  const grouped = (members: SpeakerSummary[], groupId: string | null, label: string) => query
    ? <ul className="speaker-order speaker-found">{members.map((speaker) => <li key={speaker.id}>{item(speaker)}</li>)}</ul>
    : <ul className="speaker-order" aria-label={label}>{members.map((speaker, index) => {
      const sameGroup = drag?.kind === 'speaker' && groupOf(rows.find((row) => row.id === drag.id)) === groupId
      return <li key={speaker.id} data-drop={over && 'row' in over && over.row === speaker.id ? over.side : undefined}
        onDragOver={(event) => {
          if (drag?.kind !== 'speaker' || drag.id === speaker.id) return
          event.preventDefault()
          event.dataTransfer.dropEffect = 'move'
          const box = event.currentTarget.getBoundingClientRect()
          const side = sameGroup ? dropSide(members, drag.id, index) : event.clientY < box.top + box.height / 2 ? 'before' : 'after'
          if (side) setOver({ row: speaker.id, side })
        }}
        onDrop={(event) => {
          if (drag?.kind !== 'speaker' || !over || !('row' in over)) return
          event.preventDefault()
          place(drag.id, groupId, speaker.id, over.side)
          endDrag()
        }}>
        <button type="button" className="speaker-grip" draggable aria-label={t('speaker.reorderItem', { label, n: index + 1 })}
          title={t('speakerGroup.dragHint')}
          onDragStart={(event) => {
            setDrag({ kind: 'speaker', id: speaker.id })
            event.dataTransfer.effectAllowed = 'move'
            event.dataTransfer.setData('text/plain', speaker.display_name)
          }}
          onDragEnd={endDrag}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
            event.preventDefault()
            const target = members[index + (event.key === 'ArrowUp' ? -1 : 1)]
            if (target) place(speaker.id, groupId, target.id, event.key === 'ArrowUp' ? 'before' : 'after')
          }}>⠿</button>
        {item(speaker)}
      </li>
    })}</ul>
  const list = (members: SpeakerSummary[], label: string) => query
    ? <ul className="speaker-order speaker-found">{members.map((speaker) => <li key={speaker.id}>{item(speaker)}</li>)}</ul>
    : <ReorderList items={members} label={label} render={item} onReorder={(ids) => {
      // Put the group's new order back into the places its members held in the whole list.
      const moved = new Set(ids)
      const order = [...ids]
      onReorder(rows.map((row) => moved.has(row.id) ? order.shift()! : row.id))
    }} />

  const found = rows.filter((row) => matchesQuery(row.display_name, query))
  const sectionsShown = groups.length ? bySpeakerGroup(found, groups).filter((group) => !query || group.items.length) : []
  const move = (group: SpeakerGroup, offset: number) => {
    const ids = groups.map((entry) => entry.id)
    const index = ids.indexOf(group.id)
    const to = index + offset
    if (index < 0 || to < 0 || to >= ids.length) return
    ids.splice(index, 1)
    ids.splice(to, 0, group.id)
    change(() => speakerGroups.reorder(ids))
  }

  return <>
    <SideSearch label={t('speaker.search')} value={search} onChange={setSearch} />
    {groups.length === 0
      ? list(found, t('tab.characters'))
      : sectionsShown.map(({ id, name: groupName, items }) => {
        const group = groups.find((entry) => entry.id === id)
        const title = groupName ?? t('speakerGroup.none')
        const sectionId = id || 'none'
        const groupId = id || null
        const index = groups.findIndex((entry) => entry.id === id)
        const draggedFrom = drag?.kind === 'speaker' ? groupOf(rows.find((row) => row.id === drag.id)) : undefined
        const headOver = over && 'head' in over && over.head === sectionId ? over : null
        return <SideSection key={sectionId} title={title} count={items.length}
          open={sections.isOpen(sectionId)}
          onToggle={(open) => sections.setOpen(sectionId, open)}
          grip={group && !query && <button type="button" className="speaker-grip" draggable={groups.length > 1} disabled={groups.length < 2}
            aria-label={t('speakerGroup.reorder', { name: group.name })} title={t('speaker.reorderHint')}
            onDragStart={(event) => {
              setDrag({ kind: 'group', id: group.id })
              event.dataTransfer.effectAllowed = 'move'
              event.dataTransfer.setData('text/plain', group.name)
            }}
            onDragEnd={endDrag}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
              event.preventDefault()
              move(group, event.key === 'ArrowUp' ? -1 : 1)
            }}>⠿</button>}
          headProps={query ? undefined : {
            'data-drop': headOver?.side,
            'data-entry-target': headOver && !headOver.side ? '' : undefined,
            onDragOver: (event) => {
              if (drag?.kind === 'speaker' && draggedFrom !== groupId) {
                // A speaker dropped on another group's head goes to the end of that group.
                event.preventDefault()
                setOver({ head: sectionId })
              } else if (drag?.kind === 'group' && group && drag.id !== group.id) {
                event.preventDefault()
                const side = dropSide(groups, drag.id, index)
                if (side) setOver({ head: sectionId, side })
              }
            },
            onDragLeave: () => { if (headOver) setOver(null) },
            onDrop: (event) => {
              if (!drag || !headOver) return
              event.preventDefault()
              if (drag.kind === 'speaker') place(drag.id, groupId, null)
              else if (group) {
                const ids = groups.map((entry) => entry.id).filter((other) => other !== drag.id)
                ids.splice(ids.indexOf(group.id) + (headOver.side === 'after' ? 1 : 0), 0, drag.id)
                change(() => speakerGroups.reorder(ids))
              }
              endDrag()
            },
          }}
          actions={group && <Menu id={`speaker-group-${group.id}`} label={t('speakerGroup.actions', { name: group.name })} trigger="⋯" triggerClassName="btn small">
            <Item onClick={() => { setName(group.name); setDialog({ kind: 'rename', group }) }}>{t('speakerGroup.rename')}</Item>
            <Item disabled={groups[0]?.id === group.id} onClick={() => move(group, -1)}>{t('speaker.groupUp')}</Item>
            <Item disabled={groups.at(-1)?.id === group.id} onClick={() => move(group, 1)}>{t('speaker.groupDown')}</Item>
            <Sep />
            <Item danger onClick={() => setDialog({ kind: 'delete', group })}>{t('speakerGroup.delete')}</Item>
          </Menu>}>
          {items.length ? grouped(items, groupId, title) : <p className="speaker-muted">{t('speakerGroup.empty')}</p>}
        </SideSection>
      })}
    {query && !found.length && <p className="speaker-muted">{t('speaker.searchNone')}</p>}
    <button type="button" className="btn speaker-group-add" onClick={() => { setName(''); setDialog({ kind: 'add' }) }}>{t('speakerGroup.add')}</button>

    <Dialog open={dialog?.kind === 'add' || dialog?.kind === 'rename'}
      title={t(dialog?.kind === 'rename' ? 'speakerGroup.rename' : 'speakerGroup.addTitle')} onClose={close}
      footer={<>
        <button className="btn" type="button" onClick={close}>{t('speaker.cancel')}</button>
        <button className="btn primary" type="submit" form="speaker-group-name" disabled={!name.trim()}>
          {t(dialog?.kind === 'rename' ? 'speakerGroup.save' : 'speakerGroup.addTitle')}</button>
      </>}>
      <form id="speaker-group-name" onSubmit={(event) => {
        event.preventDefault()
        const value = name.trim()
        if (!value || !dialog) return
        close()
        if (dialog.kind === 'rename') change(() => speakerGroups.rename(dialog.group.id, value))
        else change(() => speakerGroups.add(value))
      }}>
        <label className="speaker-field"><span>{t('speakerGroup.name')}</span>
          <input autoComplete="off" autoFocus required maxLength={200} value={name} onChange={(event) => setName(event.target.value)} />
        </label>
      </form>
    </Dialog>
    <Dialog open={dialog?.kind === 'delete'} title={t('speakerGroup.delete')} onClose={close}
      footer={<>
        <button className="btn" type="button" autoFocus onClick={close}>{t('speaker.cancel')}</button>
        <button className="btn" type="button" onClick={() => {
          if (dialog?.kind !== 'delete') return
          const { group } = dialog
          close()
          change(() => speakerGroups.delete(group.id))
        }}>{t('speakerGroup.deleteButton')}</button>
      </>}>
      <p>{dialog?.kind === 'delete' ? t('speakerGroup.deleteConfirm', { name: dialog.group.name }) : ''}</p>
    </Dialog>
  </>
}
