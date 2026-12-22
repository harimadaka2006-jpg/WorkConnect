import { describe, expect, it } from 'vitest'
import { closingDateToIso, emptyJobForm, formToCreate, formToUpdate, jobFormSchema } from './employer/jobForm'
import { storedScreening } from './admin/risk'
import { notificationTarget } from './notifications/target'
import { pickMimeType } from './voice/recorder'
import type { NotificationResponse } from '../types/contracts'

const filled = { ...emptyJobForm('te'), title: 'Mason helper', description: 'Brick work for a house.', wage_amount: '750', location: 'Guntur' }

describe('job form', () => {
  it('builds a create request that matches the contract', () => {
    expect(jobFormSchema.safeParse(filled).success).toBe(true)
    expect(formToCreate(filled)).toMatchObject({
      title: 'Mason helper', wage_amount: 750, wage_type: 'daily', workers_required: 1, experience_required: 0,
      currency: 'INR', language: 'te', category: null, latitude: null, longitude: null, expires_at: null,
    })
  })

  it('rejects values the backend would refuse', () => {
    const bad = { ...filled, title: 'abc', wage_amount: '0', workers_required: '2.5' }
    const result = jobFormSchema.safeParse(bad)
    expect(result.success).toBe(false)
    expect(result.error?.issues.map(i => i.path[0]).sort()).toEqual(['title', 'wage_amount', 'workers_required'])
  })

  it('sends only changed fields on edit, coordinates as a pair', () => {
    const edited = { ...filled, wage_amount: '800', latitude: '16.3', longitude: '80.4' }
    expect(formToUpdate(edited, filled)).toEqual({ wage_amount: 800, latitude: 16.3, longitude: 80.4 })
    expect(formToUpdate(filled, filled)).toEqual({})
  })

  it('only accepts closing dates after today', () => {
    const now = new Date(2026, 11, 22, 10)
    expect(closingDateToIso('2026-12-21', now)).toBeNull()
    expect(closingDateToIso('2026-12-22', now)).not.toBeNull()
    expect(closingDateToIso('not-a-date', now)).toBeNull()
  })
})

describe('stored risk screening', () => {
  it('reads the rule score out of 13 and flags', () => {
    const reason = JSON.stringify({ review_priority: 'high_review', rule_score: 8, flags: [{ code: 'upfront_payment', weight: 3, evidence: 'pay fee' }] })
    expect(storedScreening({ risk_reason: reason, risk_score: '0.61538' })).toEqual({
      review_priority: 'high_review', rule_score: 8, flags: [{ code: 'upfront_payment', weight: 3, evidence: 'pay fee' }],
    })
  })

  it('returns null for unscreened or unexpected text', () => {
    expect(storedScreening({ risk_reason: null, risk_score: null })).toBeNull()
    expect(storedScreening({ risk_reason: 'free text', risk_score: null })).toBeNull()
  })
})

describe('notification links', () => {
  const n = (type: NotificationResponse['notification_type'], payload: Record<string, unknown> | null) =>
    ({ id: 1, notification_type: type, title: '', message: '', payload, is_read: false, read_at: null, created_at: '2026-12-22T00:00:00' }) as NotificationResponse
  it('sends employers to the applicants of the job', () => {
    expect(notificationTarget(n('application_received', { job_id: 5 }))).toBe('/my-work/postings/5/applicants')
  })
  it('sends workers to their applications', () => {
    expect(notificationTarget(n('application_accepted', { job_id: 5, status: 'accepted' }))).toBe('/my-work')
  })
  it('has no link for system messages', () => {
    expect(notificationTarget(n('system', null))).toBeNull()
  })
})

describe('voice recorder', () => {
  it('prefers Opus in WebM and falls back', () => {
    expect(pickMimeType(t => t.startsWith('audio/webm'))).toBe('audio/webm;codecs=opus')
    expect(pickMimeType(t => t === 'audio/mp4')).toBe('audio/mp4')
    expect(pickMimeType(() => false)).toBeUndefined()
  })
})

describe('job place', async () => {
  const { jobPlace } = await import('./jobs/jobPlace')
  it('does not repeat city and state already in the location', () => {
    expect(jobPlace({ location: 'Vijayawada, Andhra Pradesh', city: 'Vijayawada', state: 'Andhra Pradesh' })).toBe('Vijayawada, Andhra Pradesh')
    expect(jobPlace({ location: 'Brodipet', city: 'guntur', state: 'Andhra Pradesh' })).toBe('Brodipet, guntur, Andhra Pradesh')
    expect(jobPlace({ location: 'Guntur ', city: 'Guntur', state: null })).toBe('Guntur')
  })
})

describe('Indian states', async () => {
  const { canonicalState, displayState, INDIAN_STATES, UNION_TERRITORIES } = await import('../lib/indianStates')
  it('lists 28 states and 8 union territories', () => {
    expect(INDIAN_STATES).toHaveLength(28)
    expect(UNION_TERRITORIES).toHaveLength(8)
  })
  it('recognises common spellings', () => {
    for (const typed of ['andhrapradesh', 'Andhra Pradesh', ' andhra  pradesh ', 'AP', 'andhra-pradesh']) expect(canonicalState(typed)).toBe('Andhra Pradesh')
    expect(canonicalState('orissa')).toBe('Odisha')
    expect(canonicalState('J&K')).toBe('Jammu and Kashmir')
    expect(canonicalState('Atlantis')).toBeNull()
  })
  it('keeps unknown saved values as they were', () => {
    expect(displayState('Atlantis ')).toBe('Atlantis')
    expect(displayState(null)).toBe('')
  })
})
