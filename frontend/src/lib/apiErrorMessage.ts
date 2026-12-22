import type { TFunction } from 'i18next'
import { toApiError } from '../services/api/errors'

/** Translate any thrown value into a short, user-facing message. */
export function apiErrorMessage(error: unknown, t: TFunction): string {
  const e = toApiError(error)
  if (e.kind === 'rate_limited') {
    return e.retryAfterSeconds
      ? t('errors.rate_limited', { seconds: e.retryAfterSeconds })
      : t('errors.rate_limited_generic')
  }
  if (e.kind === 'validation' && e.detail) return `${t('errors.validation')} ${e.detail}`
  if ((e.kind === 'conflict' || e.kind === 'invalid') && e.detail) return e.detail
  return t(`errors.${e.kind}`)
}
