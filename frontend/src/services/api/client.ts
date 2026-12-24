import axios, { type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'
import type { AuthResponse, TokenResponse } from '../../types/contracts'
import { toApiError } from './errors'

/**
 * Typed HTTP client for the marketplace backend (never the internal AI service).
 *
 * Token strategy (Phase 3.3 decision):
 * - The access token lives only in memory.
 * - The refresh token is kept in sessionStorage so a page reload in the same tab
 *   stays signed in. It is cleared when the tab closes. sessionStorage is still
 *   readable by injected scripts, so this is not XSS-proof; an HttpOnly cookie
 *   would need a backend change.
 * - Refresh is single-flight: concurrent 401s share one /auth/refresh call, so
 *   rotation never trips the backend's refresh-token reuse detection.
 */

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'
const REFRESH_KEY = 'wc.session.refresh'

export const api = axios.create({ baseURL: API_BASE_URL, timeout: 60_000 })

/** Endpoints that must never carry a bearer token or trigger a refresh retry. */
const ANONYMOUS_AUTH = new Set(['/auth/login', '/auth/register', '/auth/refresh', '/auth/forgot-password', '/auth/reset-password'])

let accessToken: string | null = null
let generation = 0
let pendingRefresh: Promise<TokenResponse> | null = null

type Listener = () => void
const expiredListeners = new Set<Listener>()

export function onSessionExpired(listener: Listener): () => void {
  expiredListeners.add(listener)
  return () => expiredListeners.delete(listener)
}

function readRefresh(): string | null {
  try {
    return window.sessionStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

function writeRefresh(value: string | null) {
  try {
    if (value) window.sessionStorage.setItem(REFRESH_KEY, value)
    else window.sessionStorage.removeItem(REFRESH_KEY)
  } catch {
    // Storage disabled: the session simply stays memory-only.
  }
}

export function storeTokens(tokens: TokenResponse | AuthResponse) {
  generation++
  pendingRefresh = null
  accessToken = tokens.access_token
  writeRefresh(tokens.refresh_token)
}

export function clearTokens() {
  generation++
  pendingRefresh = null
  accessToken = null
  writeRefresh(null)
}

export function hasStoredSession(): boolean {
  return readRefresh() !== null
}

export function currentRefreshToken(): string | null {
  return readRefresh()
}

export function hasAccessToken(): boolean {
  return accessToken !== null
}

function path(config: AxiosRequestConfig): string {
  const url = config.url ?? ''
  return url.startsWith(API_BASE_URL) ? url.slice(API_BASE_URL.length) : url.split('?')[0]
}

/**
 * Exchange the stored refresh token for a new pair. Shared by bootstrap and the
 * 401 interceptor. A definite rejection (401/400/422) ends the session; network
 * failures keep the stored token so the user can retry.
 */
export function refreshSession(): Promise<TokenResponse> {
  if (pendingRefresh) return pendingRefresh
  const token = readRefresh()
  if (!token) return Promise.reject(toApiError(new Error('No session')))
  const version = generation
  const task = api
    .post<TokenResponse>('/auth/refresh', { refresh_token: token })
    .then(response => {
      if (version !== generation) throw toApiError(new Error('Session changed'))
      accessToken = response.data.access_token
      writeRefresh(response.data.refresh_token)
      return response.data
    })
    .catch((error: unknown) => {
      const apiError = toApiError(error)
      if (version === generation && apiError.status !== null && [400, 401, 403, 422].includes(apiError.status)) {
        clearTokens()
        expiredListeners.forEach(listener => listener())
      }
      throw apiError
    })
  pendingRefresh = task
  void task.then(
    () => { if (pendingRefresh === task) pendingRefresh = null },
    () => { if (pendingRefresh === task) pendingRefresh = null },
  )
  return task
}

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken && !ANONYMOUS_AUTH.has(path(config))) {
    config.headers.set('Authorization', `Bearer ${accessToken}`)
  }
  return config
})

type RetriableConfig = InternalAxiosRequestConfig & { _wcRetried?: boolean }

api.interceptors.response.use(
  response => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error) || !error.config) throw toApiError(error)
    const config = error.config as RetriableConfig
    const requestPath = path(config)
    const canRefresh =
      error.response?.status === 401 &&
      !config._wcRetried &&
      !ANONYMOUS_AUTH.has(requestPath) &&
      requestPath !== '/auth/logout' &&
      readRefresh() !== null
    if (!canRefresh) throw toApiError(error)
    config._wcRetried = true
    const version = generation
    const fresh = await refreshSession()
    if (version !== generation && accessToken !== fresh.access_token) throw toApiError(error)
    config.headers.set('Authorization', `Bearer ${fresh.access_token}`)
    try {
      return await api.request(config)
    } catch (retryError) {
      throw toApiError(retryError)
    }
  },
)

// Development-only hook used by the Playwright integration suite to simulate an
// expired access token without waiting 15 minutes. Never present in builds.
if (import.meta.env.DEV && typeof window !== 'undefined') {
  ;(window as unknown as { __wcTest?: object }).__wcTest = {
    expireAccessToken() {
      if (accessToken) accessToken = 'expired.invalid.token'
    },
    /** Two simultaneous authenticated calls; resolves to their HTTP statuses. */
    async concurrentMe() {
      const results = await Promise.allSettled([api.get('/auth/me'), api.get('/auth/me')])
      return results.map(r => (r.status === 'fulfilled' ? r.value.status : (r.reason as { status?: number }).status ?? 0))
    },
  }
}
