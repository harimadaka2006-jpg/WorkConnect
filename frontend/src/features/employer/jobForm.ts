import { z } from 'zod'
import type { JobCreateRequest, JobResponse, JobUpdateRequest } from '../../types/contracts'
import { experienceYears } from '../../lib/format'
import { displayState } from '../../lib/indianStates'

const num = (min: number, max: number, message: string, { exclusiveMin = false } = {}) =>
  z.string().refine(v => {
    const n = Number(v)
    return v.trim() !== '' && Number.isFinite(n) && (exclusiveMin ? n > min : n >= min) && n <= max
  }, message)

/** Field limits copied from JobCreateRequest in the OpenAPI contract. */
export const jobFormSchema = z.object({
  title: z.string().trim().min(5, 'validation.titleLength').max(255, 'validation.titleLength'),
  description: z.string().trim().min(10, 'validation.descriptionLength').max(5000, 'validation.descriptionLength'),
  category: z.string().max(100),
  subcategory: z.string().trim().max(150, 'validation.tooLong'),
  wage_amount: num(0, 9_999_999_999.99, 'validation.wage', { exclusiveMin: true }),
  wage_type: z.enum(['hourly', 'daily', 'monthly']),
  workers_required: num(1, 10_000, 'validation.workers').refine(v => Number.isInteger(Number(v)), 'validation.workers'),
  experience_required: num(0, 80, 'validation.years'),
  required_skills: z.string().trim().max(2000, 'validation.tooLong'),
  language: z.enum(['en', 'te', 'hi']),
  location: z.string().trim().min(2, 'validation.locationLength').max(255, 'validation.locationLength'),
  city: z.string().trim().max(100, 'validation.tooLong'),
  state: z.string().trim().max(100, 'validation.tooLong'),
  latitude: z.string(),
  longitude: z.string(),
  /** yyyy-mm-dd from a date input; empty means no closing date. */
  expires_on: z.string().refine(v => v === '' || closingDateToIso(v) !== null, 'validation.futureDate'),
})

export type JobFormValues = z.infer<typeof jobFormSchema>

/** Which fields each wizard step validates before moving on. */
export const STEP_FIELDS: Array<Array<keyof JobFormValues>> = [
  ['title', 'description'],
  ['category', 'subcategory'],
  ['wage_amount', 'wage_type', 'workers_required'],
  ['experience_required', 'required_skills', 'language'],
  ['location', 'city', 'state', 'expires_on'],
  [],
]

/** The end of the chosen day in the user's time zone, as an aware ISO timestamp; null if not in the future. */
export function closingDateToIso(date: string, now = new Date()): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date)
  if (!match) return null
  const end = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), 23, 59, 59)
  if (Number.isNaN(end.getTime()) || end <= now) return null
  return end.toISOString()
}

function isoToDateInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function emptyJobForm(language: 'en' | 'te' | 'hi'): JobFormValues {
  return {
    title: '',
    description: '',
    category: '',
    subcategory: '',
    wage_amount: '',
    wage_type: 'daily',
    workers_required: '1',
    experience_required: '0',
    required_skills: '',
    language,
    location: '',
    city: '',
    state: '',
    latitude: '',
    longitude: '',
    expires_on: '',
  }
}

/**
 * Form values for editing. The state is shown with its official name; pass
 * `raw` for the diff base so saving also fixes an old spelling.
 */
export function jobToForm(job: JobResponse, { raw = false }: { raw?: boolean } = {}): JobFormValues {
  const lang = job.language === 'te' || job.language === 'hi' ? job.language : 'en'
  return {
    title: job.title,
    description: job.description,
    category: job.category ?? '',
    subcategory: job.subcategory ?? '',
    wage_amount: String(Number(job.wage_amount)),
    wage_type: job.wage_type,
    workers_required: String(job.workers_required),
    experience_required: String(experienceYears(job.experience_required) ?? 0),
    required_skills: job.required_skills ?? '',
    language: lang,
    location: job.location,
    city: job.city ?? '',
    state: raw ? (job.state ?? '') : displayState(job.state),
    latitude: job.latitude ?? '',
    longitude: job.longitude ?? '',
    expires_on: isoToDateInput(job.expires_at),
  }
}

const orNull = (v: string) => (v.trim() === '' ? null : v.trim())

export function formToCreate(v: JobFormValues): JobCreateRequest {
  const hasCoords = v.latitude !== '' && v.longitude !== ''
  return {
    title: v.title.trim(),
    description: v.description.trim(),
    category: orNull(v.category),
    subcategory: orNull(v.subcategory),
    wage_amount: Number(v.wage_amount),
    wage_type: v.wage_type,
    currency: 'INR',
    workers_required: Number(v.workers_required),
    experience_required: Number(v.experience_required),
    required_skills: orNull(v.required_skills),
    location: v.location.trim(),
    city: orNull(v.city),
    state: orNull(v.state),
    country: 'India',
    latitude: hasCoords ? Number(v.latitude) : null,
    longitude: hasCoords ? Number(v.longitude) : null,
    language: v.language,
    expires_at: v.expires_on ? closingDateToIso(v.expires_on) : null,
  }
}

/** Only fields that changed, so an unchanged save is a no-op on the server. */
export function formToUpdate(v: JobFormValues, original: JobFormValues): JobUpdateRequest {
  const full = formToCreate(v)
  const before = formToCreate(original)
  const patch: Record<string, unknown> = {}
  for (const key of Object.keys(full) as Array<keyof JobCreateRequest>) {
    if (key === 'latitude' || key === 'longitude' || key === 'expires_at') continue
    if (full[key] !== before[key]) patch[key] = full[key]
  }
  if (full.latitude !== before.latitude || full.longitude !== before.longitude) {
    patch.latitude = full.latitude
    patch.longitude = full.longitude
  }
  if (v.expires_on !== original.expires_on) patch.expires_at = full.expires_at
  return patch as JobUpdateRequest
}
