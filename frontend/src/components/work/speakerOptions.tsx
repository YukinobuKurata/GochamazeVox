import { bySpeakerGroup, type SpeakerGroup, type SpeakerSummary } from '../../api/speakers'
import type { MessageKey } from '../../i18n'
import { SpeakerAvatar } from '../speakers/SpeakerAvatar'

type Translate = (key: MessageKey, params?: Record<string, string | number>) => string

/**
 * Speaker suggestions for a ComboBox (S-3e): this project's speakers first (registered or not), then the other
 * registered speakers under their speaker groups, each with its picture. Shared by the line details and the bulk edit
 * dialog (Q-13b) so both lists look the same.
 */
export function speakerOptions({ t, projectSpeakers, characters, groups, isRegistered }: {
  t: Translate
  projectSpeakers: string[]
  characters: SpeakerSummary[] | null
  groups: SpeakerGroup[]
  isRegistered: (name: string) => boolean
}) {
  const inProject = [...new Set(projectSpeakers.map((name) => name.trim()).filter(Boolean))]
  const others = (characters ?? []).filter((character) => character.display_name.trim() && !inProject.includes(character.display_name.trim()))
  const sections: { name: string; section: string }[] = [
    ...inProject.map((name) => ({ name, section: t('work.speaker.inProject') })),
    ...(groups.length
      ? bySpeakerGroup(others, groups).flatMap((group) => group.items.map((item) => ({ name: item.display_name.trim(), section: group.name ?? t('speakerGroup.none') })))
      : others.map((item) => ({ name: item.display_name.trim(), section: t('work.speaker.otherRegistered') }))),
  ]
  const registration = (name: string) => t(isRegistered(name) ? 'work.speaker.registered' : 'work.speaker.unregistered')
  return sections.map(({ name, section }) => ({
    value: name,
    section,
    label: <span className="combo-speaker" title={registration(name)}>
      <SpeakerAvatar name={name} registered={isRegistered(name)} image={characters?.find((item) => item.display_name.trim() === name)?.image_url} />
      <span className={isRegistered(name) ? 'speaker-tag' : undefined}>{name}</span>
      <span className="visually-hidden"> ({registration(name)})</span>
    </span>,
  }))
}
