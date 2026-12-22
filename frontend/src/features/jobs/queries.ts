import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { aiApi, jobsApi, skillsApi, type JobListParams } from '../../services/api/endpoints'
import type { AIFilters, AISearchRequest } from '../../types/contracts'
import { useSession } from '../auth/SessionProvider'

export const queryKeys = {
  categories: ['skills', 'categories'] as const,
  jobs: (params: JobListParams) => ['jobs', 'list', params] as const,
  job: (id: number) => ['jobs', 'detail', id] as const,
  aiSearch: (userId: number | undefined, body: AISearchRequest | null) => ['ai', 'search', userId, body] as const,
  recommendations: (userId: number | undefined, body: AIFilters, nonce: number) => ['ai', 'recommendations', userId, body, nonce] as const,
}

/** The 15 official job categories (same list as the skill catalogue). */
export function useCategories() {
  return useQuery({
    queryKey: queryKeys.categories,
    queryFn: ({ signal }) => skillsApi.categories(signal),
    staleTime: 60 * 60 * 1000,
  })
}

export function useJobList(params: JobListParams, enabled = true) {
  return useQuery({
    queryKey: queryKeys.jobs(params),
    queryFn: ({ signal }) => jobsApi.list(params, signal),
    enabled,
    placeholderData: keepPreviousData,
  })
}

export function useJob(id: number) {
  return useQuery({
    queryKey: queryKeys.job(id),
    queryFn: ({ signal }) => jobsApi.get(id, signal),
    enabled: Number.isInteger(id) && id > 0,
  })
}

/**
 * AI search is expensive and rate limited (30/min): it only runs on explicit
 * submit, is never retried automatically and is cached for the session.
 */
export function useAiSearch(body: AISearchRequest | null) {
  const { user, status } = useSession()
  return useQuery({
    queryKey: queryKeys.aiSearch(user?.id, body),
    queryFn: ({ signal }) => aiApi.search(body!, signal),
    enabled: status === 'authenticated' && body !== null,
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  })
}

export function useRecommendations(body: AIFilters, nonce: number) {
  const { user, status } = useSession()
  return useQuery({
    queryKey: queryKeys.recommendations(user?.id, body, nonce),
    queryFn: ({ signal }) => aiApi.recommendations(body, signal),
    enabled: status === 'authenticated',
    retry: false,
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  })
}
