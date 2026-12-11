/**
 * Irodori-TTS v5 tag definitions and delivery instruction examples (H-1, Q-17).
 * Verified against Irodori-TTS commit 8761685dfca6fa5fd56a4f1db0316f8254a4ee6a
 * (docs/tags.csv, docs/tag_examples.md, docs/inference.md).
 */

export const TAG_SOURCE_COMMIT = '8761685dfca6fa5fd56a4f1db0316f8254a4ee6a'
export const TAG_CSV_URL = `https://github.com/Aratako/Irodori-TTS/blob/${TAG_SOURCE_COMMIT}/docs/tags.csv`
export const TAG_EXAMPLES_URL = `https://github.com/Aratako/Irodori-TTS/blob/${TAG_SOURCE_COMMIT}/docs/tag_examples.md`

export type TagKind = 'scoped' | 'free'

export type TagEntry = {
  id: string
  kind: TagKind
  open: string
  close: string
  display: string
  copyText: string
  descJa: string
  descEn: string
  tipJa?: string
  tipEn?: string
  quick?: boolean
}

export type DeliveryExample = {
  id: string
  labelJa: string
  labelEn: string
  styleJa: string
  styleEn: string
  reading: string
  noteJa: string
  noteEn: string
}

const scoped = (
  name: string,
  descJa: string,
  descEn: string,
  opts?: { tipJa?: string; tipEn?: string; quick?: boolean },
): TagEntry => ({
  id: `scoped:${name}`,
  kind: 'scoped',
  open: `<${name}>`,
  close: `</${name}>`,
  display: `<${name}>…</${name}>`,
  copyText: `<${name}></${name}>`,
  descJa,
  descEn,
  ...opts,
})

const free = (
  name: string,
  descJa: string,
  descEn: string,
  opts?: { tipJa?: string; tipEn?: string; quick?: boolean },
): TagEntry => ({
  id: `free:${name}`,
  kind: 'free',
  open: `[${name}]`,
  close: '',
  display: `[${name}]`,
  copyText: `[${name}]`,
  descJa,
  descEn,
  ...opts,
})

/** All 7 scoped tags supported by Irodori-TTS v5 (matches LineDetail's local validation). */
export const SCOPED_TAGS: readonly TagEntry[] = [
  scoped('whisper', 'ささやく', 'Whisper', {
    tipJa: '強さ 7 くらいでよく効きます',
    tipEn: 'Works well around tag strength 7',
    quick: true,
  }),
  scoped('emphasis', '強調する', 'Emphasize a word or phrase', { quick: true }),
  scoped('soft', 'やわらかく', 'Soft, gentle voice', { quick: true }),
  scoped('fast', '速く', 'Spoken quickly', { quick: true }),
  scoped('slow', 'ゆっくり', 'Spoken slowly', { quick: true }),
  scoped('stress', '語に力を込める', 'Strong stress on a word'),
  scoped('forceful', '力強く', 'Forceful, projected voice'),
]

/**
 * 30 curated tier-1 free-form tags from docs/tags.csv & docs/tag_examples.md,
 * ordered by frequency and practical usefulness across pauses, breaths, gasps/surprise,
 * sighs, laughter, and delivery/emotion.
 */
export const FREE_TAGS: readonly TagEntry[] = [
  free('pause', '間を置く', 'Pause', { quick: true }),
  free('brief pause', '短い間を置く', 'Brief pause'),
  free('long pause', '長めの間を置く', 'Long pause'),
  free('soft inhalation', 'そっと息を吸う', 'Soft inhalation'),
  free('soft exhalation', 'そっと息を吐く', 'Soft exhalation'),
  free('quick breath', 'すばやく息を吸う', 'Quick breath'),
  free('sharp gasp', 'はっと息をのむ', 'Sharp gasp', { quick: true }),
  free('shaky inhale', '震えながら息を吸う', 'Shaky inhale'),
  free('sigh', 'ため息', 'Sigh', { quick: true }),
  free('soft breathy sigh', '息まじりの静かなため息', 'Soft breathy sigh'),
  free('breathy sigh', '息まじりのため息', 'Breathy sigh'),
  free('soft breathy giggle', '息まじりにくすっと笑う', 'Soft breathy giggle', {
    tipJa: '効きすぎて不自然になることがあります',
    tipEn: 'May over-apply and sound unnatural',
    quick: true,
  }),
  free('breathy chuckle', '息まじりにふっと笑う', 'Breathy chuckle'),
  free('soft breathy chuckle', 'やわらかくくすっと笑う', 'Soft breathy chuckle'),
  free('laughing', '声を立てて笑う', 'Laughing aloud'),
  free('surprised', '驚いて', 'Surprised', { quick: true }),
  free('startled', 'ぎくりと驚いて', 'Startled'),
  free('flustered', 'あわてて、うろたえて', 'Flustered'),
  free('cheerful', '明るく楽しく', 'Cheerful', { quick: true }),
  free('cheerful and energetic', '明るく元気よく', 'Cheerful and energetic'),
  free('calm', '落ち着いて', 'Calm', { quick: true }),
  free('gentle', 'やさしく穏やかに', 'Gentle'),
  free('serious', '真剣に、まじめに', 'Serious'),
  free('playful', 'いたずらっぽく楽しく', 'Playful'),
  free('shy', '照れて、恥ずかしそうに', 'Shy'),
  free('hesitant', 'ためらいがちに', 'Hesitant'),
  free('tearful', '涙声で', 'Tearful'),
  free('weary', '疲れたように、うんざりして', 'Weary'),
  free('angry', '怒って', 'Angry'),
  free('sniffle', '鼻をすする', 'Sniffle'),
]

export const ALL_TAGS: readonly TagEntry[] = [...SCOPED_TAGS, ...FREE_TAGS]
export const QUICK_SCOPED_TAGS: readonly TagEntry[] = SCOPED_TAGS.filter((tag) => tag.quick)
export const QUICK_FREE_TAGS: readonly TagEntry[] = FREE_TAGS.filter((tag) => tag.quick)

/** Five paired delivery-instruction + tagged-reading examples from STAGE5B (Q-17). */
export const DELIVERY_EXAMPLES: readonly DeliveryExample[] = [
  {
    id: 'example:cheerful',
    labelJa: '明るく元気',
    labelEn: 'Bright and energetic',
    styleJa: '明るく元気な話し方。弾むようなリズムで抑揚を豊かに、テンポよく話す。',
    styleEn: 'Bright, energetic delivery with a lively rhythm, expressive intonation, and brisk pace.',
    reading: '[cheerful, playful]今日は本当にありがとう！また明日ね！',
    noteJa: 'はっきり効く',
    noteEn: 'Clearly effective',
  },
  {
    id: 'example:sad',
    labelJa: '悲しく切ない',
    labelEn: 'Sad and wistful',
    styleJa: '元気がなく、悲しげな話し方。ゆっくり小さな声で、最後は消え入るように。',
    styleEn: 'Low-energy, sorrowful delivery. Slow and quiet, fading out at the end.',
    reading: '[melancholic, soft sigh]今日は本当にありがとう。[brief pause]また明日ね。',
    noteJa: '参照音声に引っぱられやすい',
    noteEn: 'Tends to follow reference tone',
  },
  {
    id: 'example:whisper',
    labelJa: 'ひそひそ話',
    labelEn: 'Whispering',
    styleJa: '声をひそめて、相手の耳元でささやくように話す。',
    styleEn: 'Hushed voice, whispering close to the listener.',
    reading: '<whisper>今日は本当にありがとう。また明日ね。</whisper>',
    noteJa: 'はっきり効く',
    noteEn: 'Clearly effective',
  },
  {
    id: 'example:angry',
    labelJa: '怒り',
    labelEn: 'Angry',
    styleJa: '怒っていて、強い口調。速めのテンポで、語気を強めて言い切る。',
    styleEn: 'Angry, firm tone. Fast pace with forceful emphasis.',
    reading: '[angry, irritated]今日は本当にありがとう。また明日ね。',
    noteJa: '参照音声に引っぱられやすい',
    noteEn: 'Tends to follow reference tone',
  },
  {
    id: 'example:shy',
    labelJa: '照れ',
    labelEn: 'Shy',
    styleJa: '照れて恥ずかしそうに、ためらいがちに話す。',
    styleEn: 'Bashful, embarrassed, and hesitant delivery.',
    reading: '[shy, hesitant]え、えっと……今日は本当にありがとう。また明日ね。',
    noteJa: 'はっきり効く',
    noteEn: 'Clearly effective',
  },
]
