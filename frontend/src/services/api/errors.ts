import axios from 'axios'

/**
 * Normalized API failure. `kind` drives user-facing messages (translated in the
 * UI); `detail` keeps the backend's own text for validation feedback.
 */
export type ApiErrorKind =
  | 'network'
  | 'invalid'
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'too_large'
  | 'validation'
  | 'rate_limited'
  | 'unavailable'
  | 'server'
  | 'unknown'

export interface FieldIssue {
  field: string
  message: string
}

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status: number | null
  readonly detail: string | null
  readonly fieldIssues: FieldIssue[]
  readonly retryAfterSeconds: number | null
  readonly requestId: string | null

  constructor(init: {
    kind: ApiErrorKind
    status: number | null
    detail?: string | null
    fieldIssues?: FieldIssue[]
    retryAfterSeconds?: number | null
    requestId?: string | null
  }) {
    super(init.detail ?? init.kind)
    this.name = 'ApiError'
    this.kind = init.kind
    this.status = init.status
    this.detail = init.detail ?? null
    this.fieldIssues = init.fieldIssues ?? []
    this.retryAfterSeconds = init.retryAfterSeconds ?? null
    this.requestId = init.requestId ?? null
  }
}

const KIND_BY_STATUS: Record<number, ApiErrorKind> = {
  400: 'invalid',
  401: 'unauthorized',
  403: 'forbidden',
  404: 'not_found',
  408: 'unavailable',
  409: 'conflict',
  413: 'too_large',
  422: 'validation',
  429: 'rate_limited',
  503: 'unavailable',
}

function header(headers: unknown, name: string): string | null {
  if (!headers || typeof headers !== 'object') return null
  const h = headers as { get?: (n: string) => unknown } & Record<string, unknown>
  const value = typeof h.get === 'function' ? h.get(name) : h[name] ?? h[name.toLowerCase()]
  return value == null ? null : String(value)
}

/** Convert anything thrown by axios (or our own code) into an ApiError. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (axios.isAxiosError(error)) {
    if (axios.isCancel(error)) return new ApiError({ kind: 'unknown', status: null, detail: 'cancelled' })
    const response = error.response
    if (!response) return new ApiError({ kind: 'network', status: null })
    const status = response.status
    const data = response.data as { detail?: unknown } | undefined
    const raw = data?.detail
    let detail: string | null = null
    const fieldIssues: FieldIssue[] = []
    if (typeof raw === 'string') {
      detail = raw
    } else if (Array.isArray(raw)) {
      for (const item of raw) {
        if (item && typeof item === 'object') {
          const loc = Array.isArray((item as { loc?: unknown }).loc) ? (item as { loc: unknown[] }).loc : []
          const field = loc.filter(p => p !== 'body' && p !== 'query').join('.')
          const message = String((item as { msg?: unknown }).msg ?? 'Invalid value').replace(/^Value error, /, '')
          fieldIssues.push({ field, message })
        }
      }
      detail = fieldIssues.map(i => (i.field ? `${i.field}: ${i.message}` : i.message)).join('; ') || null
    }
    const retry = Number(header(response.headers, 'retry-after'))
    return new ApiError({
      kind: KIND_BY_STATUS[status] ?? (status >= 500 ? 'server' : 'unknown'),
      status,
      detail,
      fieldIssues,
      retryAfterSeconds: Number.isFinite(retry) && retry > 0 ? retry : null,
      requestId: header(response.headers, 'x-request-id'),
    })
  }
  return new ApiError({ kind: 'unknown', status: null, detail: error instanceof Error ? error.message : null })
}
