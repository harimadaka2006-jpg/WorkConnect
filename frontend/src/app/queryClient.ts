import { QueryClient } from '@tanstack/react-query'
import { toApiError } from '../services/api/errors'

/**
 * Retry only transient read failures, once. Never retry 4xx (including 429,
 * which would amplify rate limiting). Mutations are never retried.
 */
export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (failureCount, error) => {
          const kind = toApiError(error).kind
          return failureCount < 1 && (kind === 'network' || kind === 'server')
        },
        retryDelay: 1500,
        staleTime: 30_000,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  })
}
