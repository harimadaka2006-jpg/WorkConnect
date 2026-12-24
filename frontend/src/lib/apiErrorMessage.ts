import type { TFunction } from 'i18next'
import { toApiError } from '../services/api/errors'

/** Backend messages that need their own translated explanation. */
const KNOWN_DETAILS: Record<string, string> = {
  'Email not verified': 'errors.emailNotVerified',
  'The code is wrong or has expired': 'errors.wrongCode',
  'Incorrect password': 'errors.wrongPassword',
}

/** Translate any thrown value into a short, user-facing message. */
export function apiErrorMessage(error: unknown, t: TFunction): string {
  const e = toApiError(error)
  if (e.kind === 'rate_limited') {
    return e.retryAfterSeconds
      ? t('errors.rate_limited', { seconds: e.retryAfterSeconds })
      : t('errors.rate_limited_generic')
  }
  const known = e.detail ? KNOWN_DETAILS[e.detail] : undefined
  if (known) return t(known)
  if (e.kind === 'validation' && e.detail) return `${t('errors.validation')} ${e.detail}`
  if ((e.kind === 'conflict' || e.kind === 'invalid') && e.detail) return e.detail
  return t(`errors.${e.kind}`)
}
