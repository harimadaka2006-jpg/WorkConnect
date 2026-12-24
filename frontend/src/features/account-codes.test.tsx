import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, sampleUser, tokens } from '../test/mockAdapter'
import { renderApp } from '../test/renderApp'
import { clearTokens } from '../services/api/client'

const status = { email: 'worker@example.com', verified: false, required: true, available: true }

beforeEach(() => {
  clearTokens()
  window.sessionStorage.clear()
})

function signedIn(verification: object, extra: Parameters<typeof mockApi>[0], user: typeof sampleUser = sampleUser) {
  window.sessionStorage.setItem('wc.session.refresh', 'refresh-0')
  return mockApi(call => {
    if (call.url === '/auth/refresh') return { status: 200, data: tokens(1) }
    if (call.url === '/auth/me') return { status: 200, data: user }
    if (call.url === '/auth/email-verification') return { status: 200, data: verification }
    return extra(call)
  })
}

describe('forgotten password', () => {
  it('asks for a code, sets the new password and returns to sign in', async () => {
    const calls = mockApi(call => {
      if (call.url === '/auth/forgot-password') return { status: 200, data: { delivery: 'email' } }
      if (call.url === '/auth/reset-password')
        return (call.body as { code: string }).code === '12345678'
          ? { status: 200, data: { message: 'ok' } }
          : { status: 400, data: { detail: 'The code is wrong or has expired' } }
      return { status: 404 }
    })
    renderApp('/login')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('link', { name: 'Forgot your password?' }))
    await screen.findByRole('heading', { name: 'Set a new password' })
    await user.type(await screen.findByLabelText('Email'), 'worker@example.com')
    await user.click(screen.getByRole('button', { name: 'Get a code' }))
    expect(await screen.findByText(/a code is on its way/)).toBeInTheDocument()

    await user.type(screen.getByLabelText('8-digit code'), '1111 1111')
    await user.type(screen.getByLabelText('New password'), 'NewPassword1')
    await user.click(screen.getByRole('button', { name: 'Save new password' }))
    expect(await screen.findByText(/The code is wrong or has expired/)).toBeInTheDocument()

    await user.clear(screen.getByLabelText('8-digit code'))
    await user.type(screen.getByLabelText('8-digit code'), '1234 5678')
    await user.click(screen.getByRole('button', { name: 'Save new password' }))
    expect(await screen.findByText(/Your password is changed/)).toBeInTheDocument()
    expect(calls.filter(c => c.url === '/auth/reset-password').at(-1)?.body).toEqual({
      email: 'worker@example.com', code: '12345678', new_password: 'NewPassword1',
    })
  })

  it('says who gives the code when the site cannot send email', async () => {
    mockApi(call => (call.url === '/auth/forgot-password' ? { status: 200, data: { delivery: 'admin' } } : { status: 404 }))
    renderApp('/forgot-password')
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Email'), 'worker@example.com')
    await user.click(screen.getByRole('button', { name: 'Get a code' }))
    expect(await screen.findByText(/the person who runs WorkConnect can give you a code/)).toBeInTheDocument()
  })

  it('shows the admin a code to pass on', async () => {
    const calls = signedIn({ ...status, required: false }, call => {
      if (call.url === '/admin/password-resets')
        return { status: 200, data: { items: [{ user_id: 9, full_name: 'Ravi', email: 'ravi@example.com', phone: '+919800000001', requested_at: '2026-12-24T07:00:00', code_expires_at: null }] } }
      if (call.url === '/admin/password-resets/9/code') return { status: 200, data: { code: '12345678', expires_at: '2026-12-25T07:00:00' } }
      return { status: 404 }
    }, { ...sampleUser, is_admin: true })
    renderApp('/admin')
    const user = userEvent.setup()
    await user.click(await screen.findByText('Forgotten passwords'))
    expect(await screen.findByRole('link', { name: '+919800000001' })).toHaveAttribute('href', 'tel:+919800000001')
    await user.click(screen.getByRole('button', { name: 'Make a code' }))
    expect(await screen.findByTestId('reset-code')).toHaveTextContent('1234 5678')
    expect(calls.filter(c => c.method === 'POST' && c.url.startsWith('/admin/'))).toHaveLength(1)
  })
})

describe('email confirmation', () => {
  it('leads from the banner to the code and then removes the banner', async () => {
    signedIn(status, call =>
      call.url === '/auth/email-verification/confirm' ? { status: 200, data: { ...status, verified: true, required: false } } : { status: 404 })
    renderApp('/settings')
    const user = userEvent.setup()
    expect(await screen.findByText(/Confirm your email to apply/)).toBeInTheDocument()
    await user.click(screen.getAllByRole('link', { name: 'Confirm now' })[0])
    await user.type(await screen.findByLabelText('8-digit code'), '12345678')
    await user.click(screen.getByRole('button', { name: 'Confirm' }))
    expect(await screen.findByText('Your email is confirmed.')).toBeInTheDocument()
  })

  it('corrects a mistyped email', async () => {
    const calls = signedIn(status, call =>
      call.url === '/auth/email-verification/change-email' ? { status: 200, data: { ...status, email: 'right@example.com' } } : { status: 404 })
    renderApp('/verify-email')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /Wrong email/ }))
    await user.type(screen.getByLabelText('Correct email'), 'right@example.com')
    await user.type(screen.getByLabelText('Password'), 'OldPassword1')
    await user.click(screen.getByRole('button', { name: 'Save and send a code' }))
    expect(await screen.findByText(/right@example.com/)).toBeInTheDocument()
    expect(calls.find(c => c.url.endsWith('/change-email'))?.body).toEqual({ email: 'right@example.com', password: 'OldPassword1' })
  })

  it('does not nag older accounts', async () => {
    const calls = signedIn({ ...status, required: false }, () => ({ status: 404 }))
    renderApp('/settings')
    expect(await screen.findByText('Not confirmed')).toBeInTheDocument()
    await waitFor(() => expect(calls.some(c => c.url === '/auth/email-verification')).toBe(true))
    expect(screen.queryByText(/Confirm your email to apply/)).not.toBeInTheDocument()
  })
})
