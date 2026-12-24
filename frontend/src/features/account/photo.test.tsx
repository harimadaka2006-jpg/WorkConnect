import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderApp } from '../../test/renderApp'
import { mockApi, sampleUser, tokens } from '../../test/mockAdapter'
import { clearTokens, storeTokens } from '../../services/api/client'
import { squarePhoto } from '../../lib/photo'

// jsdom cannot decode pictures; the real conversion is checked in a browser.
vi.mock('../../lib/photo', () => ({ squarePhoto: vi.fn() }))

const small = new Blob(['small'], { type: 'image/jpeg' })
const file = new File(['big'], 'me.png', { type: 'image/png' })

function backend(initialUrl: string | null, putStatus = 200) {
  let url = initialUrl
  const profile = () => ({ id: 1, user_id: 7, bio: null, location: null, city: null, state: null, country: 'India', latitude: null, longitude: null, preferred_language: 'en', experience_years: '0.00', is_available_for_work: true, profile_image_url: url, created_at: '2026-12-01T10:00:00', updated_at: '2026-12-01T10:00:00' })
  return mockApi(call => {
    if (call.url === '/auth/refresh') return { status: 200, data: tokens(2) }
    if (call.url === '/auth/me') return { status: 200, data: sampleUser }
    if (call.url === '/profiles/me/photo') {
      if (call.method === 'GET') return { status: 200, data: small }
      if (call.method === 'PUT' && putStatus !== 200) return { status: putStatus, data: { detail: 'x' } }
      url = call.method === 'PUT' ? '/api/v1/profiles/me/photo?v=new' : null
      return { status: 200, data: profile() }
    }
    if (call.url === '/profiles/me') return { status: 200, data: profile() }
    if (call.url === '/profiles/me/completeness') return { status: 200, data: { completeness_percentage: url ? 100 : 95, completed_fields: [], missing_fields: url ? [] : ['profile_image_url'], is_complete: !!url } }
    return { status: 404, data: { detail: 'Not found' } }
  })
}

beforeEach(() => {
  clearTokens()
  storeTokens(tokens(1))
  vi.mocked(squarePhoto).mockReset().mockResolvedValue(small)
  URL.createObjectURL = vi.fn(() => 'blob:photo')
  URL.revokeObjectURL = vi.fn()
})

describe('profile photo', () => {
  it('adds a photo and stops asking for one', async () => {
    const calls = backend(null)
    renderApp('/profile/edit')
    await screen.findByText('Still missing: photo')
    await userEvent.upload(screen.getByLabelText('Photo'), file)
    expect(await screen.findByTestId('profile-photo')).toHaveAttribute('src', 'blob:photo')
    expect(squarePhoto).toHaveBeenCalledWith(file)
    expect(calls.find(c => c.method === 'PUT')).toMatchObject({ body: small, contentType: 'image/jpeg' })
    await waitFor(() => expect(screen.queryByText('Still missing: photo')).toBeNull())
    expect(screen.getByRole('button', { name: 'Change photo' })).toBeEnabled()
  })

  it('shows the saved photo on the profile page', async () => {
    backend('/api/v1/profiles/me/photo?v=old')
    renderApp('/profile')
    expect(await screen.findByTestId('profile-photo')).toBeInTheDocument()
  })

  it('removes the photo', async () => {
    const calls = backend('/api/v1/profiles/me/photo?v=old')
    renderApp('/profile/edit')
    await screen.findByTestId('profile-photo')
    await userEvent.click(screen.getByRole('button', { name: 'Remove photo' }))
    expect(await screen.findByRole('button', { name: 'Add photo' })).toBeEnabled()
    expect(screen.queryByTestId('profile-photo')).toBeNull()
    expect(calls.some(c => c.method === 'DELETE' && c.url === '/profiles/me/photo')).toBe(true)
  })

  it('explains a picture that cannot be opened, without sending it', async () => {
    vi.mocked(squarePhoto).mockRejectedValue(new Error('decode'))
    const calls = backend(null)
    renderApp('/profile/edit')
    await userEvent.upload(await screen.findByLabelText('Photo'), file)
    expect(await screen.findByText(/could not open this picture/)).toBeInTheDocument()
    expect(calls.some(c => c.method === 'PUT')).toBe(false)
  })

  it('shows an error when the upload fails', async () => {
    backend(null, 503)
    renderApp('/profile/edit')
    await userEvent.upload(await screen.findByLabelText('Photo'), file)
    expect(await screen.findByText(/busy or unavailable/)).toBeInTheDocument()
    expect(screen.queryByTestId('profile-photo')).toBeNull()
  })
})
