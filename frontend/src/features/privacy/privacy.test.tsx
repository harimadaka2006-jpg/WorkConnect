import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderApp } from '../../test/renderApp'
import { mockApi, sampleUser, tokens, type Call } from '../../test/mockAdapter'
import { clearTokens, storeTokens } from '../../services/api/client'
import { NOTICE_VERSION } from './notice'

const job = {
  id: 11, employer_id: 3, title: 'Paddy worker', description: 'Harvest rice.', category: null, subcategory: null,
  wage_amount: '650.00', wage_type: 'daily', currency: 'INR', workers_required: 5, experience_required: '0.0',
  required_skills: null, location: 'Road', city: 'Guntur', state: 'Andhra Pradesh', country: 'India', latitude: null,
  longitude: null, language: 'en', status: 'open', published_at: null, expires_at: null,
  created_at: '2026-12-10T08:00:00', updated_at: '2026-12-10T08:00:00',
}
const consent = (allowed: boolean, answered: boolean) => ({ allowed, answered, notice_version: NOTICE_VERSION, decided_at: null })
const empty = { items: [], total: 0, count: 0, page: 1, page_size: 20, indexed_candidates: 0, unindexed_candidates: 0 }

function backend(state: ReturnType<typeof consent> | 'broken', results: object = empty) {
  return mockApi(({ method, url, body }: Call) => {
    if (url === '/auth/refresh') return { status: 200, data: tokens(2) }
    if (url === '/auth/me') return { status: 200, data: sampleUser }
    if (url === '/privacy/training-consent') {
      if (state === 'broken') return { status: 500 }
      if (method === 'PUT') state = consent((body as { allowed: boolean }).allowed, true)
      return { status: 200, data: state }
    }
    if (url === '/ai/search') return { status: 200, data: results }
    if (url === '/jobs/11') return { status: 200, data: job }
    if (url === '/jobs/11/applications') return { status: 201, data: {} }
    if (url === '/saved-jobs/11') return { status: 200, data: { job_id: 11, saved: method === 'PUT', changed: true } }
    if (url === '/interactions') return { status: 201, data: {} }
    if (['/jobs', '/saved-jobs', '/applications/me', '/ai/recommendations'].includes(url)) return { status: 200, data: empty }
    return { status: 404, data: { detail: 'Not found' } }
  })
}

beforeEach(() => {
  clearTokens()
  storeTokens(tokens(1))
})

describe('permission to keep searches', () => {
  it.each([['Yes, I agree', true], ['No, thanks', false]])('asks once on Home: %s', async (button, allowed) => {
    const calls = backend(consent(false, false))
    renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: button }))
    await waitFor(() => expect(screen.queryByTestId('training-consent')).not.toBeInTheDocument())
    expect(calls.find(c => c.method === 'PUT')?.body).toEqual({ allowed, notice_version: NOTICE_VERSION, language: 'en' })
  })

  it('stays out of the way when the backend cannot answer', async () => {
    const calls = backend('broken')
    renderApp('/')
    await waitFor(() => expect(calls.some(c => c.url === '/privacy/training-consent')).toBe(true))
    expect(await screen.findByText('Hello, Test Worker')).toBeInTheDocument()
    expect(screen.queryByTestId('training-consent')).not.toBeInTheDocument()
  })

  it('can be turned off in Settings', async () => {
    backend(consent(true, true))
    renderApp('/settings')
    await userEvent.click(await screen.findByRole('button', { name: 'Turn off and delete' }))
    expect(await screen.findByText(/^Off:/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Yes, I agree' })).toBeInTheDocument()
  })
})

it('links opening, saving and applying to the search', async () => {
  const calls = backend(consent(true, true), { ...empty, count: 1, shown_list_id: 77, items: [{ job, ranking_score: 1 }] })
  renderApp('/search?mode=ai&q=paddy')
  await userEvent.click(await screen.findByRole('link', { name: 'Paddy worker' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Save' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Apply now' }))
  await userEvent.click(screen.getByRole('button', { name: 'Send application' }))
  await waitFor(() => expect(calls.find(c => c.url === '/jobs/11/applications')?.body).toEqual({ cover_message: null, shown_list_id: 77 }))
  expect(calls.find(c => c.url === '/interactions')?.body).toMatchObject({ interaction_type: 'click', shown_list_id: 77 })
  expect(calls.find(c => c.url === '/saved-jobs/11' && c.method === 'PUT')?.params).toEqual({ shown_list_id: 77 })
})

it('shows the privacy notice without signing in', async () => {
  clearTokens()
  backend(consent(false, false))
  renderApp('/privacy')
  expect(await screen.findByRole('heading', { name: 'How WorkConnect uses your information' })).toBeInTheDocument()
  expect(screen.getByText(/up to 2 years/)).toBeInTheDocument()
})
