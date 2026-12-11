import { useState } from 'react'
import { avatarClass, initial } from '../work/format'

export function SpeakerAvatar({ name, registered, image, label, title }: {
  name: string
  registered: boolean
  image?: string | null
  label?: string
  title?: string
}) {
  const [failed, setFailed] = useState<string>()
  return (
    <span className={`av speaker-avatar ${avatarClass(name, registered)}`} role={label ? 'img' : undefined}
      aria-label={label} aria-hidden={label ? undefined : true} title={title}>
      {image && image !== failed ? <img src={image} alt="" onError={() => setFailed(image)} /> : initial(name)}
    </span>
  )
}
