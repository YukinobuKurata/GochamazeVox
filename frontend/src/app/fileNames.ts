/**
 * Suffix for exported file names: "_YYYYMMDD_HHMMSS" in local time (Q-11a), e.g. 地名辞典_20261210_173825.csv,
 * so a new export never takes the name of an older one.
 */
export function timestampSuffix(date: Date = new Date()): string {
  const two = (n: number) => String(n).padStart(2, '0')
  return `_${date.getFullYear()}${two(date.getMonth() + 1)}${two(date.getDate())}_${two(date.getHours())}${two(date.getMinutes())}${two(date.getSeconds())}`
}
