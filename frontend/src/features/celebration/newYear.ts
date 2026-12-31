/** The celebration runs on 31 December 2026 and 1 January 2027, India time, whatever the device's time zone. */
const START = Date.parse('2026-12-31T00:00:00+05:30')
export const MIDNIGHT = Date.parse('2027-01-01T00:00:00+05:30')
const END = Date.parse('2027-01-02T00:00:00+05:30')

export type NewYearPhase = 'eve' | 'day'

export function newYearPhase(now: number): NewYearPhase | null {
  if (now < START || now >= END) return null
  return now < MIDNIGHT ? 'eve' : 'day'
}

export function timeToMidnight(now: number) {
  const seconds = Math.max(0, Math.ceil((MIDNIGHT - now) / 1000))
  return { hours: Math.floor(seconds / 3600), minutes: Math.floor(seconds / 60) % 60, seconds: seconds % 60 }
}
