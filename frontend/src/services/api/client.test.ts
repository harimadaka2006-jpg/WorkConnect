import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, clearTokens, hasStoredSession, onSessionExpired, refreshSession, storeTokens } from './client'
import { authApi } from './endpoints'
import { ApiError } from './errors'
import { mockApi, sampleUser, tokens } from '../../test/mockAdapter'

beforeEach(() => clearTokens())

describe('token storage', () => {
  it('keeps only the refresh token in sessionStorage', () => {
    storeTokens({ ...tokens(1), user: sampleUser })
    const stored = Object.values({ ...window.sessionStorage })
    expect(stored).toContain('refresh-1')
    expect(stored).not.toContain('access-1')
    expect(window.localStorage.length).toBe(0)
  })
})

describe('authorization header', () => {
  it('sends the bearer token to /auth/me and /auth/logout-all (Phase 3.1 bug)', async () => {
    const calls = mockApi(call => (call.url === '/auth/me' ? { status: 200, data: sampleUser } : { status: 200, data: { message: 'ok' } }))
    storeTokens(tokens(1))
    await authApi.me()
    await authApi.logoutAll()
    expect(calls.map(c => [c.url, c.authorization])).toEqual([
      ['/auth/me', 'Bearer access-1'],
      ['/auth/logout-all', 'Bearer access-1'],
    ])
  })

  it('never sends a bearer token to login, register or refresh', async () => {
    const calls = mockApi(() => ({ status: 200, data: { ...tokens(2), user: sampleUser } }))
    storeTokens(tokens(1))
    await authApi.login({ email: 'a@example.com', password: 'password1' })
    await authApi.register({ full_name: 'Ab', email: 'a@example.com', password: 'password1' })
    await refreshSession()
    expect(calls.every(c => c.authorization === null)).toBe(true)
  })
})

describe('refresh on 401', () => {
  it('shares one refresh between concurrent requests and retries each with the new token', async () => {
    let refreshes = 0
    const calls = mockApi(async call => {
      if (call.url === '/auth/refresh') {
        refreshes++
        expect(call.body).toEqual({ refresh_token: 'refresh-1' })
        await new Promise(r => setTimeout(r, 10))
        return { status: 200, data: tokens(2) }
      }
      return call.authorization === 'Bearer access-2' ? { status: 200, data: { ok: call.url } } : { status: 401, data: { detail: 'expired' } }
    })
    storeTokens(tokens(1))
    const results = await Promise.all([api.get('/notifications'), api.get('/saved-jobs'), api.get('/auth/me')])
    expect(refreshes).toBe(1)
    expect(results.map(r => r.data.ok)).toEqual(['/notifications', '/saved-jobs', '/auth/me'])
    expect(window.sessionStorage.getItem('wc.session.refresh')).toBe('refresh-2')
    expect(calls.filter(c => c.url !== '/auth/refresh')).toHaveLength(6)
  })

  it('ends the session when the refresh token is rejected', async () => {
    mockApi(call => (call.url === '/auth/refresh' ? { status: 401, data: { detail: 'Invalid refresh token' } } : { status: 401 }))
    const expired = vi.fn()
    const stop = onSessionExpired(expired)
    storeTokens(tokens(1))
    await expect(api.get('/notifications')).rejects.toBeInstanceOf(ApiError)
    expect(expired).toHaveBeenCalledTimes(1)
    expect(hasStoredSession()).toBe(false)
    stop()
  })

  it('keeps the stored session when the server is unreachable', async () => {
    mockApi(() => 'network')
    storeTokens(tokens(1))
    await expect(refreshSession()).rejects.toMatchObject({ kind: 'network' })
    expect(hasStoredSession()).toBe(true)
  })

  it('does not retry a 401 from login (wrong password)', async () => {
    const calls = mockApi(() => ({ status: 401, data: { detail: 'Invalid email or password' } }))
    storeTokens(tokens(1))
    await expect(authApi.login({ email: 'a@example.com', password: 'nope-nope' })).rejects.toMatchObject({ kind: 'unauthorized' })
    expect(calls).toHaveLength(1)
  })

  it('does not retry a request twice', async () => {
    const calls = mockApi(call => (call.url === '/auth/refresh' ? { status: 200, data: tokens(2) } : { status: 401 }))
    storeTokens(tokens(1))
    await expect(api.get('/notifications')).rejects.toMatchObject({ kind: 'unauthorized' })
    expect(calls.map(c => c.url)).toEqual(['/notifications', '/auth/refresh', '/notifications'])
  })
})
