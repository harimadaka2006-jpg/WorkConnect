import type { JobPublicResponse } from '../../types/contracts'
import { displayState } from '../../lib/indianStates'

const key = (s: string) => s.trim().replace(/\s+/g, ' ').toLowerCase()

/**
 * Human-readable place without repeats. Locations often already contain the
 * city and state ("Vijayawada, Andhra Pradesh"), so every comma-separated part
 * is compared case-insensitively and shown once, in order.
 */
export function jobPlace(job: { location: string | null } & Pick<JobPublicResponse, 'city' | 'state'>): string {
  const seen = new Set<string>()
  const out: string[] = []
  for (const value of [job.location, job.city, job.state ? displayState(job.state) : null]) {
    for (const part of (value ?? '').split(',')) {
      const k = key(part)
      if (k && !seen.has(k)) {
        seen.add(k)
        out.push(part.trim().replace(/\s+/g, ' '))
      }
    }
  }
  return out.join(', ')
}
