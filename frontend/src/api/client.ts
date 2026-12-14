import axios from 'axios'
import type { AuthResponse, TokenResponse } from '../types/contracts'

export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1', timeout: 60000 })
// Memory-only session: reload requires sign-in. No tokens in browser storage.
let tokens: TokenResponse | null = null
let generation = 0
let pending: Promise<TokenResponse> | null = null
export function setSession(value: AuthResponse | null) { generation++; tokens = value; pending = null }
export function refreshToken() { return tokens?.refresh_token }
export function authenticated() { return tokens !== null }
api.interceptors.request.use(config => {
  if (tokens && !config.url?.startsWith('/auth/')) config.headers.set('Authorization', `Bearer ${tokens.access_token}`)
  return config
})
api.interceptors.response.use(r => r, async error => {
  const config = error.config
  if (error.response?.status !== 401 || !config || config._retried || config.url?.startsWith('/auth/') || !tokens) throw error
  config._retried = true
  const version = generation
  const old = tokens.refresh_token
  if (!pending) {
    const task = api.post<TokenResponse>('/auth/refresh', {refresh_token: old}).then(r => {
      if (generation !== version) throw new Error('Session changed')
      tokens = r.data
      return r.data
    }).catch(e => { if (generation === version) { setSession(null); window.dispatchEvent(new Event('session-expired')) } throw e })
    pending = task
    void task.finally(() => { if (pending === task) pending = null }).catch(() => {})
  }
  const fresh = await pending
  if (generation !== version) throw new Error('Session changed')
  config.headers.set('Authorization', `Bearer ${fresh.access_token}`)
  return api.request(config)
})
export function errorText(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) return d.map(x => String(x.msg || 'Invalid input')).join('; ')
    if (!e.response) return 'Cannot reach the backend. Check the server, port and CORS settings.'
    return `Request failed (${e.response.status})`
  }
  return e instanceof Error ? e.message : 'Unexpected error'
}
