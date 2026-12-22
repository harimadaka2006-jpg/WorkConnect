import { AxiosError, AxiosHeaders, type AxiosAdapter, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { api } from '../services/api/client'

export interface Call {
  method: string
  url: string
  authorization: string | null
  body: unknown
  params: Record<string, unknown>
  contentType: string | null
}

type Reply = { status: number; data?: unknown; headers?: Record<string, string> } | 'network'
type Handler = (call: Call) => Reply | Promise<Reply>

/** Route every request made through `api` to `handler`; returns the call log. */
export function mockApi(handler: Handler): Call[] {
  const calls: Call[] = []
  const adapter: AxiosAdapter = async (config: InternalAxiosRequestConfig) => {
    const headers = AxiosHeaders.from(config.headers)
    const call: Call = {
      method: (config.method ?? 'get').toUpperCase(),
      url: config.url ?? '',
      authorization: (headers.get('Authorization') as string | undefined) ?? null,
      body: typeof config.data === 'string' ? JSON.parse(config.data) : config.data,
      params: (config.params as Record<string, unknown> | undefined) ?? {},
      contentType: (headers.get('Content-Type') as string | undefined) ?? null,
    }
    calls.push(call)
    const reply = await handler(call)
    if (reply === 'network') throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    const response: AxiosResponse = {
      data: reply.data ?? {},
      status: reply.status,
      statusText: String(reply.status),
      headers: new AxiosHeaders(reply.headers ?? {}),
      config,
    }
    if (reply.status >= 400) {
      throw new AxiosError(`HTTP ${reply.status}`, 'ERR_BAD_RESPONSE', config, undefined, response)
    }
    return response
  }
  api.defaults.adapter = adapter
  return calls
}

export const sampleUser = {
  id: 7,
  full_name: 'Test Worker',
  email: 'worker@example.com',
  phone: null as string | null,
  is_active: true,
  is_admin: false,
  is_email_verified: false,
  created_at: '2026-12-01T10:00:00',
  updated_at: '2026-12-01T10:00:00',
}

export function tokens(n: number) {
  return { access_token: `access-${n}`, refresh_token: `refresh-${n}`, token_type: 'bearer' as const, expires_in: 900 }
}
