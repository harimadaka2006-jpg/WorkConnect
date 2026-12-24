import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderApp } from '../test/renderApp'
import { mockApi, sampleUser, tokens, type Call } from '../test/mockAdapter'
import { clearTokens, storeTokens } from '../services/api/client'
import { aiApi } from '../services/api/endpoints'

const job = {
  id: 11, employer_id: 3, title: 'Paddy harvesting worker', description: 'Harvest rice.', category: 'Agriculture',
  subcategory: null, wage_amount: '650.00', wage_type: 'daily', currency: 'INR', workers_required: 5,
  experience_required: '0.0', required_skills: null, location: 'Village road', city: 'Guntur', state: 'Andhra Pradesh',
  country: 'India', latitude: null, longitude: null, language: 'en', status: 'open',
  published_at: '2026-12-10T08:00:00', expires_at: null, created_at: '2026-12-10T08:00:00', updated_at: '2026-12-10T08:00:00',
}
const myJob = { ...job, id: 21, employer_id: sampleUser.id, title: 'Mason helper', status: 'draft', moderation_status: 'approved', risk_score: null, risk_reason: null, moderation_reason: null, content_hash: 'a'.repeat(64) }
const application = { id: 31, job_id: 21, applicant_id: 318, cover_message: 'I can start Monday.', status: 'pending', employer_note: null, reviewed_at: null, created_at: '2026-12-13T08:00:00', updated_at: '2026-12-13T08:00:00', employer_phone: null as string | null, job: { ...job, id: 21, title: 'Mason helper' } as typeof job | null, job_state: 'open' }
const { employer_phone: _phone, job: _job, job_state: _state, ...sharedFields } = application
const applicant = { ...sharedFields, applicant_name: 'Lakshmi Devi', applicant_phone: null as string | null }
const profile = { id: 1, user_id: 7, bio: null, location: null, city: null, state: null, country: 'India', latitude: null, longitude: null, preferred_language: 'en', experience_years: '0.00', is_available_for_work: true, profile_image_url: null, created_at: '2026-12-01T10:00:00', updated_at: '2026-12-01T10:00:00' }
const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 })

type Reply = ReturnType<Parameters<typeof mockApi>[0]>
function backend(overrides: (call: Call) => Reply | undefined = () => undefined, user = sampleUser) {
  return mockApi(call => {
    const custom = overrides(call)
    if (custom) return custom
    const { method, url } = call
    if (url === '/auth/refresh') return { status: 200, data: tokens(2) }
    if (url === '/auth/me') return { status: 200, data: user }
    if (url === '/skills/categories') return { status: 200, data: ['Agriculture', 'Construction'] }
    if (url === '/jobs' && method === 'GET') return { status: 200, data: page([job]) }
    if (url === '/jobs/11') return { status: 200, data: job }
    if (url === '/profiles/me' && method === 'GET') return { status: 200, data: profile }
    if (url === '/profiles/me/completeness') return { status: 200, data: { completeness_percentage: 40, completed_fields: [], missing_fields: ['skills'], is_complete: false } }
    if (url === '/profiles/me/skills') return { status: 200, data: [] }
    if (url === '/saved-jobs' && method === 'GET') return { status: 200, data: page([]) }
    if (url === '/saved-jobs/11' && method === 'GET') return { status: 200, data: { job_id: 11, saved: false, changed: false } }
    if (url === '/applications/me') return { status: 200, data: page([]) }
    if (url === '/notifications/unread-count') return { status: 200, data: { unread_count: 2 } }
    if (url === '/interactions') return { status: 201, data: {} }
    if (url === '/ai/recommendations') return { status: 200, data: { items: [], count: 0, indexed_candidates: 0, unindexed_candidates: 0 } }
    return { status: 404, data: { detail: 'Not found' } }
  })
}

beforeEach(() => {
  clearTokens()
  storeTokens(tokens(1))
})

describe('job details', () => {
  it('saves a job and applies with a message', async () => {
    const calls = backend(call => {
      if (call.url === '/saved-jobs/11' && call.method === 'PUT') return { status: 200, data: { job_id: 11, saved: true, changed: true } }
      if (call.url === '/jobs/11/applications') return { status: 201, data: { ...application, job_id: 11, applicant_id: 7 } }
      return undefined
    })
    renderApp('/jobs/11')
    await userEvent.click(await screen.findByRole('button', { name: 'Save', pressed: false }))
    await waitFor(() => expect(calls.some(c => c.method === 'PUT' && c.url === '/saved-jobs/11')).toBe(true))
    expect(await screen.findByRole('button', { name: 'Saved', pressed: true })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Apply now' }))
    expect(screen.getByText(/The employer will see your name/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Message to employer (optional)'), 'I have 3 years experience.')
    await userEvent.click(screen.getByRole('button', { name: 'Send application' }))
    await waitFor(() => expect(calls.find(c => c.url === '/jobs/11/applications')?.body).toEqual({ cover_message: 'I have 3 years experience.' }))
  })

  it('does not offer apply or save on your own job', async () => {
    backend(call => (call.url === '/jobs/11' ? { status: 200, data: { ...job, employer_id: sampleUser.id } } : undefined))
    renderApp('/jobs/11')
    expect(await screen.findByText('This is your job post.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Apply now' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  })

  it('shows the unread count on the bell', async () => {
    backend()
    renderApp('/jobs/11')
    expect(await screen.findByRole('link', { name: 'Notifications, 2 unread' })).toBeInTheDocument()
  })
})

describe('employer', () => {
  it('reviews an applicant with a note', async () => {
    const calls = backend(call => {
      if (call.url === '/jobs/me/21/recruitment') return { status: 200, data: { job_id: 21, job_title: 'Mason helper', job_status: 'open', workers_required: 5, total_applications: 1, pending: 1, shortlisted: 0, accepted: 0, rejected: 0, withdrawn: 0, remaining_positions: 5, hiring_complete: false } }
      if (call.url === '/jobs/me/21/applications') return { status: 200, data: page([applicant]) }
      if (call.url === '/jobs/me/21/applications/31/review') return { status: 200, data: { ...applicant, status: 'shortlisted' } }
      return undefined
    })
    renderApp('/my-work/postings/21/applicants')
    const card = await screen.findByTestId('applicant')
    expect(within(card).getByText('Lakshmi Devi')).toBeInTheDocument()
    expect(within(card).getByText('Applicant #318')).toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'Shortlist' }))
    expect(screen.getByRole('dialog', { name: 'Shortlist Lakshmi Devi?' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Note to the applicant (optional)'), 'Call on Tuesday')
    await userEvent.click(screen.getAllByRole('button', { name: 'Shortlist' }).at(-1)!)
    await waitFor(() =>
      expect(calls.find(c => c.url.endsWith('/review'))?.body).toEqual({ status: 'shortlisted', employer_note: 'Call on Tuesday' }),
    )
  })

  it('publishes an approved draft', async () => {
    const calls = backend(call => {
      if (call.url === '/jobs/me') return { status: 200, data: page([myJob]) }
      if (call.url === '/jobs/me/21/publish') return { status: 200, data: { ...myJob, status: 'open' } }
      return undefined
    })
    renderApp('/my-work/postings')
    await userEvent.click(await screen.findByRole('button', { name: 'Publish now' }))
    await userEvent.click(screen.getByRole('button', { name: 'Publish' }))
    await waitFor(() => expect(calls.find(c => c.url === '/jobs/me/21/publish')?.body).toEqual({ expires_at: null }))
  })

  it('posts a job through the wizard with the AI category suggestion', async () => {
    const calls = backend(call => {
      if (call.url === '/ai/classify') return { status: 200, data: { category: 'construction_helper', similarity: 0.8, method: 'occupation_rules', needs_confirmation: false, evidence: {}, suggested_marketplace_category: 'Construction', advisory_only: true } }
      if (call.url === '/jobs' && call.method === 'POST') return { status: 201, data: myJob }
      if (call.url === '/jobs/me') return { status: 200, data: page([myJob]) }
      return undefined
    })
    const { router } = renderApp('/post')
    await userEvent.type(await screen.findByLabelText('Job title'), 'Mason helper')
    await userEvent.type(screen.getByLabelText('Describe the work'), 'Brick work for a two floor house.')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Yes, use Construction' }))
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.type(screen.getByLabelText('Pay (₹)'), '750')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.type(screen.getByLabelText('Work location'), 'Guntur')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Save and send for review' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/my-work/postings'))
    expect(calls.find(c => c.url === '/ai/classify')?.body).toEqual({ title: 'Mason helper', description: 'Brick work for a two floor house.' })
    expect(calls.find(c => c.url === '/jobs' && c.method === 'POST')?.body).toMatchObject({ title: 'Mason helper', category: 'Construction', wage_amount: 750, location: 'Guntur' })
  })
})

describe('phone numbers after hiring', () => {
  const recruitment = { job_id: 21, job_title: 'Mason helper', job_status: 'open', workers_required: 5, total_applications: 2, pending: 1, shortlisted: 0, accepted: 1, rejected: 0, withdrawn: 0, remaining_positions: 4, hiring_complete: false }
  const withPhone = { ...sampleUser, phone: '+919800000007' }

  it('shows the hired worker as a call link and hides everyone else', async () => {
    backend(call => {
      if (call.url === '/jobs/me/21/recruitment') return { status: 200, data: recruitment }
      if (call.url === '/jobs/me/21/applications') return { status: 200, data: page([{ ...applicant, status: 'accepted', applicant_phone: '+919800000001' }, { ...applicant, id: 32, applicant_name: 'Ravi' }]) }
      return undefined
    }, withPhone)
    renderApp('/my-work/postings/21/applicants')
    const [hired, pending] = await screen.findAllByTestId('applicant')
    expect(within(hired).getByRole('link', { name: '+919800000001' })).toHaveAttribute('href', 'tel:+919800000001')
    expect(within(pending).queryByTestId('shared-phone')).toBeNull()
    expect(screen.queryByLabelText('Your phone number')).toBeNull()
  })

  it('tells the employer before accepting that numbers are exchanged', async () => {
    backend(call => {
      if (call.url === '/jobs/me/21/recruitment') return { status: 200, data: { ...recruitment, accepted: 0 } }
      if (call.url === '/jobs/me/21/applications') return { status: 200, data: page([applicant]) }
      return undefined
    }, withPhone)
    renderApp('/my-work/postings/21/applicants')
    await userEvent.click(await screen.findByRole('button', { name: 'Shortlist' }))
    expect(screen.queryByText(/When you accept, this worker will see/)).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
    expect(screen.getByText(/When you accept, this worker will see your phone number/)).toBeInTheDocument()
    expect(screen.getByText('Your number: +919800000007')).toBeInTheDocument()
  })

  it('asks for a short saved number again and refuses another short one', async () => {
    const calls = backend(call => {
      if (call.url === '/users/me') return { status: 200, data: withPhone }
      return undefined
    }, { ...sampleUser, phone: '+91980000000' })
    renderApp('/jobs/11')
    await userEvent.click(await screen.findByRole('button', { name: 'Apply now' }))
    expect(screen.getByText(/\+91980000000 is not a valid 10-digit/)).toBeInTheDocument()
    const input = screen.getByLabelText('Your phone number')
    await userEvent.type(input, '980000000')
    await userEvent.click(screen.getByRole('button', { name: 'Save number' }))
    expect(await screen.findByText('Enter a valid 10-digit Indian mobile number.')).toBeInTheDocument()
    expect(calls.some(c => c.url === '/users/me')).toBe(false)
    await userEvent.type(input, '7')
    await userEvent.click(screen.getByRole('button', { name: 'Save number' }))
    expect(await screen.findByText('Your number: +919800000007')).toBeInTheDocument()
  })

  it('lets someone with a short saved number edit the rest of the profile', async () => {
    const calls = backend(call => (call.url === '/profiles/me' && call.method === 'PATCH' ? { status: 200, data: { ...profile, city: 'Guntur' } } : undefined), { ...sampleUser, phone: '+91980000000' })
    renderApp('/profile/edit')
    const city = await screen.findByLabelText('City')
    await userEvent.clear(city)
    await userEvent.type(city, 'Guntur')
    const save = screen.getByRole('button', { name: /^Save/ })
    await userEvent.click(save)
    await waitFor(() => expect(calls.find(c => c.url === '/profiles/me' && c.method === 'PATCH')?.body).toEqual({ city: 'Guntur' }))
    await userEvent.type(screen.getByLabelText('Phone (optional)'), '{backspace}')
    await userEvent.click(save)
    expect(await screen.findByText('Enter a valid 10-digit Indian mobile number.')).toBeInTheDocument()
    expect(calls.some(c => c.url === '/users/me')).toBe(false)
  })

  it('lets a worker add a missing number while applying, keeping the message', async () => {
    let attempt = 0
    const calls = backend(call => {
      if (call.url !== '/users/me') return undefined
      attempt += 1
      if (attempt === 1) return { status: 422, data: { detail: [{ loc: ['body', 'phone'], msg: 'Value error, Invalid phone number format' }] } }
      if (attempt === 2) return { status: 409, data: { detail: 'Phone number is already in use' } }
      return { status: 200, data: { ...sampleUser, phone: '+919800000007' } }
    })
    renderApp('/jobs/11')
    await userEvent.click(await screen.findByRole('button', { name: 'Apply now' }))
    expect(screen.getByText(/If the employer accepts you, they will see your phone number/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Message to employer (optional)'), 'Hello')
    await userEvent.type(screen.getByLabelText('Your phone number'), '9800000007')
    const save = screen.getByRole('button', { name: 'Save number' })
    await userEvent.click(save)
    expect(await screen.findByText(/Enter a valid 10-digit/)).toBeInTheDocument()
    await userEvent.click(save)
    expect(await screen.findByText('This number is already used by another account.')).toBeInTheDocument()
    await userEvent.click(save)
    expect(await screen.findByText('Your number: +919800000007')).toBeInTheDocument()
    expect(calls.filter(c => c.url === '/users/me').at(-1)?.body).toEqual({ phone: '9800000007' })
    expect(screen.getByLabelText('Message to employer (optional)')).toHaveValue('Hello')
  })

  it('shows the employer number in My Work and asks a hired worker without one to add it', async () => {
    backend(call =>
      call.url === '/applications/me'
        ? { status: 200, data: page([{ ...application, id: 1, job_id: 11, status: 'accepted', employer_phone: '+919800000002' }, { ...application, id: 2, job_id: 12, status: 'accepted' }, { ...application, id: 3, job_id: 13 }]) }
        : undefined,
    )
    renderApp('/my-work')
    expect(await screen.findByRole('link', { name: '+919800000002' })).toHaveAttribute('href', 'tel:+919800000002')
    expect(screen.getAllByTestId('shared-phone')).toHaveLength(2)
    expect(screen.getByText(/It will appear here when the employer adds it/)).toBeInTheDocument()
    expect(screen.getAllByLabelText('Your phone number')).toHaveLength(1)
  })
})

describe('jobs a worker applied for', () => {
  const mine = (items: unknown[]) => (call: Call) => (call.url === '/applications/me' ? { status: 200, data: page(items) } : undefined)
  const hired = { ...application, id: 1, status: 'accepted', job_state: 'filled', employer_phone: '+919800000002' }

  it('keeps title, pay and place in My Work once the job is filled', async () => {
    const calls = backend(mine([hired, { ...application, id: 2, job_id: 22, job: null, job_state: 'unavailable' }]))
    renderApp('/my-work')
    expect(await screen.findByRole('link', { name: 'Mason helper' })).toHaveAttribute('href', '/jobs/21')
    expect(screen.getByText(/650/)).toBeInTheDocument()
    expect(screen.getByText(/Guntur/)).toBeInTheDocument()
    expect(screen.getByText('All places filled')).toBeInTheDocument()
    expect(screen.getByText('Job #22')).toBeInTheDocument()
    expect(screen.getByText('Not available right now')).toBeInTheDocument()
    expect(calls.some(c => c.url.startsWith('/jobs/'))).toBe(false)
  })

  it('opens the details of a filled job for the worker who applied', async () => {
    backend(mine([hired]))
    renderApp('/jobs/21')
    expect(await screen.findByRole('heading', { name: 'Mason helper' })).toBeInTheDocument()
    expect(screen.getByText('Harvest rice.')).toBeInTheDocument()
    expect(screen.getByText('All places filled')).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: '+919800000002' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^saved?( job)?$/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Apply now' })).not.toBeInTheDocument()
  })

  it('says a filled job is unavailable to anyone who did not apply', async () => {
    backend(mine([]))
    renderApp('/jobs/21')
    expect(await screen.findByText('This job is no longer available.')).toBeInTheDocument()
    expect(screen.queryByText('Mason helper')).not.toBeInTheDocument()
  })
})

describe('admin', () => {
  it('approves with the expected content hash and shows the rule score out of 13', async () => {
    const flagged = { ...myJob, moderation_status: 'flagged', risk_score: '0.61538', risk_reason: JSON.stringify({ review_priority: 'high_review', rule_score: 8, flags: [] }) }
    const calls = backend(
      call => {
        if (call.url === '/admin/jobs') return { status: 200, data: page([flagged]) }
        if (call.url === '/admin/jobs/21' && call.method === 'GET') return { status: 200, data: flagged }
        if (call.url === '/admin/jobs/21/moderation') return { status: 200, data: { ...flagged, moderation_status: 'approved' } }
        return undefined
      },
      { ...sampleUser, is_admin: true },
    )
    renderApp('/admin')
    await userEvent.click(await screen.findByRole('button', { name: 'Mason helper' }))
    const review = await screen.findByTestId('admin-review')
    expect(within(review).getByTestId('rule-score')).toHaveTextContent('rule score 8 / 13')
    expect(review).not.toHaveTextContent('%')
    await userEvent.click(within(review).getByRole('button', { name: 'Approve' }))
    await waitFor(() =>
      expect(calls.find(c => c.url === '/admin/jobs/21/moderation')?.body).toEqual({ moderation_status: 'approved', reason: null, expected_content_hash: 'a'.repeat(64) }),
    )
  })
})

describe('profile', () => {
  it('sends only the fields that changed', async () => {
    const calls = backend(call => (call.url === '/profiles/me' && call.method === 'PATCH' ? { status: 200, data: { ...profile, city: 'Guntur' } } : undefined))
    renderApp('/profile/edit')
    await userEvent.type(await screen.findByLabelText('City'), 'Guntur')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls.find(c => c.method === 'PATCH' && c.url === '/profiles/me')?.body).toEqual({ city: 'Guntur' }))
    expect(calls.some(c => c.url === '/users/me')).toBe(false)
  })
})

describe('state picker', () => {
  it('shows an old spelling as the official name and saves the fix', async () => {
    const calls = backend(call => {
      if (call.url === '/profiles/me' && call.method === 'GET') return { status: 200, data: { ...profile, state: 'andhrapradesh' } }
      if (call.url === '/profiles/me' && call.method === 'PATCH') return { status: 200, data: { ...profile, state: 'Andhra Pradesh' } }
      return undefined
    })
    renderApp('/profile/edit')
    const select = await screen.findByLabelText('State')
    expect(select).toHaveValue('Andhra Pradesh')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls.find(c => c.method === 'PATCH' && c.url === '/profiles/me')?.body).toEqual({ state: 'Andhra Pradesh' }))
  })

  it('keeps an unrecognised saved value selectable', async () => {
    backend(call => (call.url === '/profiles/me' && call.method === 'GET' ? { status: 200, data: { ...profile, state: 'Atlantis' } } : undefined))
    renderApp('/profile/edit')
    expect(await screen.findByLabelText('State')).toHaveValue('Atlantis')
    expect(screen.getByRole('option', { name: 'Atlantis (as saved)' })).toBeInTheDocument()
  })
})

describe('voice search API', () => {
  it('sends raw audio bytes with the language in the query string', async () => {
    const calls = backend(call =>
      call.url === '/ai/voice-search'
        ? { status: 200, data: { items: [], count: 0, indexed_candidates: 0, unindexed_candidates: 0, normalized_query: '', transcript: 'వరి కోత', language: 'te', speech_model: 'indic-conformer-rnnt' } }
        : undefined,
    )
    const audio = new Blob([new Uint8Array([1, 2, 3])], { type: 'audio/webm' })
    const result = await aiApi.voiceSearch(audio, 'te')
    expect(result.transcript).toBe('వరి కోత')
    const call = calls.find(c => c.url === '/ai/voice-search')!
    expect(call.body).toBe(audio)
    expect(call.params).toEqual({ language: 'te' })
    expect(call.contentType).toBe('audio/webm')
  })
})
