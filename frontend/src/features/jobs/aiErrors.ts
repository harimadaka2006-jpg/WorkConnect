import { toApiError } from '../../services/api/errors'

/** The backend refuses to rank more than 1,000 jobs at once (503 with this detail). */
export function isCatalogTooLarge(error: unknown): boolean {
  const e = toApiError(error)
  return e.status === 503 && !!e.detail && e.detail.toLowerCase().startsWith('catalog exceeds')
}
