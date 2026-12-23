import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderApp } from '../test/renderApp'
import { mockApi, sampleUser, tokens, type Call } from '../test/mockAdapter'
import { clearTokens, storeTokens } from '../services/api/client'

const job = {
  id: 11, employer_id: 3, title: 'Paddy harvesting worker', description: 'Harvest rice.', category: 'Agriculture',
  subcategory: null, wage_amount: '650.00', wage_type: 'daily', currency: 'INR', workers_required: 5,
  experience_required: '0.0', required_skills: null, location: 'Village road', city: 'Guntur', state: 'Andhra Pradesh',
  country: 'India', latitude: null, longitude: null, language: 'en', status: 'open',
  published_at: '2026-12-10T08:00:00', expires_at: null, created_at: '2026-12-10T08:00:00', updated_at: '2026-12-10T08:00:00',
}

/** A small fake backend that follows the real contracts. */
function backend(overrides: (call: Call) => ReturnType<Parameters<typeof mockApi>[0]> | undefined = () => undefined) {
  return mockApi(call => {
    const custom = overrides(call)
    if (custom) return custom
    if (call.url === '/skills/categories') return { status: 200, data: ['Agriculture', 'Construction'] }
    if (call.url === '/jobs') return { status: 200, data: { items: [job], total: 1, page: 1, page_size: 6 } }
    if (call.url === '/auth/login') return { status: 200, data: { ...tokens(1), user: sampleUser } }
    if (call.url === '/auth/refresh') return { status: 200, data: tokens(2) }
    if (call.url === '/auth/me') return { status: 200, data: sampleUser }
    if (call.url === '/auth/logout') return { status: 200, data: { message: 'ok' } }
    if (call.url === '/ai/recommendations') return { status: 200, data: { items: [{ job, ranking_score: 0.9 }], count: 1, indexed_candidates: 1, unindexed_candidates: 0 } }
    return { status: 404, data: { detail: 'Not found' } }
  })
}

beforeEach(() => clearTokens())

describe('routing and guards', () => {
  it('shows public jobs on the home page without signing in', async () => {
    backend()
    renderApp('/')
    expect(await screen.findByRole('link', { name: 'Paddy harvesting worker' })).toBeInTheDocument()
    expect(screen.getByText('Sign in to get personalised job recommendations.')).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Agriculture' })).toHaveAttribute('href', '/search?mode=browse&category=Agriculture')
  })

  it('sends signed-out users from a protected page to sign in, then back', async () => {
    const calls = backend()
    const { router } = renderApp('/settings')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email'), 'worker@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/settings'))
    expect(await screen.findByTestId('settings-name')).toHaveTextContent('Test Worker')
    expect(calls.find(c => c.url === '/auth/login')?.body).toEqual({ email: 'worker@example.com', password: 'correct-horse' })
  })

  it('keeps non-admins out of admin pages', async () => {
    backend()
    storeTokens(tokens(1))
    const { router } = renderApp('/admin')
    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(await screen.findByText('You do not have permission to do this.')).toBeInTheDocument()
  })
})

describe('sign in', () => {
  it('explains wrong credentials without technical text', async () => {
    backend(call => (call.url === '/auth/login' ? { status: 401, data: { detail: 'Invalid email or password' } } : undefined))
    renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email'), 'worker@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Email or password is incorrect.')).toBeInTheDocument()
  })

  it('shows the wait time when rate limited', async () => {
    backend(call => (call.url === '/auth/login' ? { status: 429, data: { detail: 'Too many requests' }, headers: { 'retry-after': '42' } } : undefined))
    renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email'), 'worker@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'any-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Too many attempts. Please wait 42 seconds and try again.')).toBeInTheDocument()
  })

  it('validates the form before calling the backend', async () => {
    const calls = backend()
    renderApp('/register')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Name must be 2 to 100 characters.')).toBeInTheDocument()
    expect(calls.some(c => c.url === '/auth/register')).toBe(false)
  })
})

describe('session restore after reload', () => {
  it('restores the user from the stored refresh token', async () => {
    const calls = backend()
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/')
    expect(await screen.findByText('Hello, Test Worker')).toBeInTheDocument()
    expect(calls.filter(c => c.url === '/auth/refresh')).toHaveLength(1)
    expect(calls.find(c => c.url === '/auth/me')?.authorization).toBe('Bearer access-2')
    // Personalised feed is requested once signed in.
    const recs = await screen.findByRole('region', { name: /Recommended for you/ })
    expect(await within(recs).findByRole('link', { name: 'Paddy harvesting worker' })).toBeInTheDocument()
  })

  it('puts jobs unrelated to the person under their own heading', async () => {
    const other = { ...job, id: 12, title: 'House cleaning maid' }
    backend(call =>
      call.url === '/ai/recommendations'
        ? { status: 200, data: { items: [{ job, ranking_score: 0.9, related: true }, { job: other, ranking_score: 0.7, related: false }], count: 2, indexed_candidates: 2, unindexed_candidates: 0 } }
        : undefined,
    )
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/')
    const others = await screen.findByRole('region', { name: 'Other jobs' })
    expect(within(others).getByRole('link', { name: 'House cleaning maid' })).toBeInTheDocument()
    const recs = screen.getByRole('region', { name: /Recommended for you/ })
    expect(within(recs).getByRole('link', { name: 'Paddy harvesting worker' })).toBeInTheDocument()
    expect(within(recs).queryByRole('link', { name: 'House cleaning maid' })).toBeNull()
  })

  it('says so when no job matches the person', async () => {
    backend(call =>
      call.url === '/ai/recommendations'
        ? { status: 200, data: { items: [{ job, ranking_score: 0.7, related: false }], count: 1, indexed_candidates: 1, unindexed_candidates: 0 } }
        : undefined,
    )
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/')
    expect(await screen.findByText('No open jobs match your skills or searches right now.')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Other jobs' })).toBeInTheDocument()
  })

  it('offers a retry when the backend is down', async () => {
    backend(call => (call.url === '/auth/refresh' ? 'network' : undefined))
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/')
    expect(await screen.findByText('We could not reach the server to restore your session.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('signs out cleanly and forgets the stored session', async () => {
    const calls = backend()
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    const { router } = renderApp('/settings')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out on this device' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(calls.find(c => c.url === '/auth/logout')?.body).toEqual({ refresh_token: 'refresh-2' })
    expect(window.sessionStorage.getItem('wc.session.refresh')).toBeNull()
  })
})

describe('search', () => {
  it('disables minimum pay until a pay period is chosen', async () => {
    backend()
    renderApp('/search?mode=browse')
    const minPay = await screen.findByLabelText('Minimum pay (₹)')
    expect(minPay).toBeDisabled()
    await userEvent.selectOptions(screen.getByLabelText('Pay period'), 'daily')
    expect(minPay).toBeEnabled()
  })

  it('falls back to browsing when AI search is unavailable', async () => {
    backend(call => (call.url === '/ai/search' ? { status: 503, data: { detail: 'AI service unavailable' } } : undefined))
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/search?mode=ai&q=farm')
    expect(await screen.findByText('Smart search is unavailable right now. You can browse all jobs instead.')).toBeInTheDocument()
  })

  it('explains the 1,000-job AI limit instead of a generic error', async () => {
    backend(call => (call.url === '/ai/search' ? { status: 503, data: { detail: 'Catalog exceeds local inference limit; narrow city, category or wage filters' } } : undefined))
    window.sessionStorage.setItem('wc.session.refresh', 'refresh-1')
    renderApp('/search?mode=ai&q=farm')
    expect(await screen.findByText(/too many jobs to rank at once/)).toBeInTheDocument()
  })
})
