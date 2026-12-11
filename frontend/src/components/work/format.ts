export const stars = (rating: number | null): string => (rating ? '★'.repeat(rating) + '☆'.repeat(5 - rating) : '')
export const seconds = (value: number | null): string => (value == null ? '—' : `${value.toFixed(1)}`)
export const takeLabel = (n: number): string => `t${String(n).padStart(3, '0')}`
export function clock(total: number | null): string {
  if (total == null) return ''
  const minutes = Math.floor(total / 60)
  return minutes >= 1 ? `${minutes}` : '<1'
}
export const initial = (name: string): string => (name.trim() ? [...name.trim()][0] : '—')
const HUES = ['akari', 'uki']
export function avatarClass(name: string, hasCharacter: boolean): string {
  if (!hasCharacter) return 'vc'
  let sum = 0
  for (const ch of name) sum += ch.codePointAt(0) ?? 0
  return HUES[sum % 2]
}
