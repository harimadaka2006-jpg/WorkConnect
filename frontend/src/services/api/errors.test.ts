import { describe, expect, it } from 'vitest'
import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios'
import { toApiError } from './errors'

function httpError(status: number, data: unknown, headers: Record<string, string> = {}) {
  const config = { headers: new AxiosHeaders() } as InternalAxiosRequestConfig
  return new AxiosError('x', 'ERR', config, undefined, {
    status, statusText: '', data, headers: new AxiosHeaders(headers), config,
  })
}

describe('toApiError', () => {
  it('maps FastAPI validation lists to field issues', () => {
    const e = toApiError(httpError(422, { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address' }] }))
    expect(e.kind).toBe('validation')
    expect(e.fieldIssues).toEqual([{ field: 'email', message: 'value is not a valid email address' }])
  })

  it('reads Retry-After and the request id', () => {
    const e = toApiError(httpError(429, { detail: 'Too many requests' }, { 'retry-after': '17', 'x-request-id': 'abc' }))
    expect(e).toMatchObject({ kind: 'rate_limited', retryAfterSeconds: 17, requestId: 'abc', detail: 'Too many requests' })
  })

  it.each([
    [400, 'invalid'], [401, 'unauthorized'], [403, 'forbidden'], [404, 'not_found'], [409, 'conflict'],
    [413, 'too_large'], [503, 'unavailable'], [500, 'server'],
  ])('maps %i to %s', (status, kind) => {
    expect(toApiError(httpError(status, {})).kind).toBe(kind)
  })

  it('treats a missing response as a network failure', () => {
    expect(toApiError(new AxiosError('Network Error', 'ERR_NETWORK')).kind).toBe('network')
  })
})
