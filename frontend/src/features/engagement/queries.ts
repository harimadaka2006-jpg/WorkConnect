import { useCallback } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { interactionsApi, savedJobsApi, shownList } from '../../services/api/endpoints'
import type { InteractionCreateRequest, InteractionResponse, SavedJobStateResponse } from '../../types/contracts'

export type InteractionType = InteractionResponse['interaction_type']
import { useSession } from '../auth/SessionProvider'

export type InteractionSource = NonNullable<InteractionCreateRequest['source']>

export const engagementKeys = {
  savedState: (jobId: number) => ['engagement', 'saved', 'state', jobId] as const,
  savedList: (page: number) => ['engagement', 'saved', 'list', page] as const,
  savedIds: ['engagement', 'saved', 'ids'] as const,
  interactions: (type: string, page: number) => ['engagement', 'interactions', type, page] as const,
  searchHistory: (page: number) => ['engagement', 'search-history', page] as const,
}

export function useSavedState(jobId: number, enabled = true) {
  const { status } = useSession()
  return useQuery({
    queryKey: engagementKeys.savedState(jobId),
    queryFn: ({ signal }) => savedJobsApi.state(jobId, signal),
    enabled: enabled && status === 'authenticated' && jobId > 0,
    staleTime: 60_000,
  })
}

/**
 * Saved-job ids for list cards, from one request (newest 100 saved, the
 * backend page limit) instead of one request per card.
 */
export function useSavedIds() {
  const { status } = useSession()
  return useQuery({
    queryKey: engagementKeys.savedIds,
    queryFn: async ({ signal }) => {
      const list = await savedJobsApi.list({ page: 1, page_size: 100 }, signal)
      return list.items.map(item => item.job_id)
    },
    enabled: status === 'authenticated',
    staleTime: 60_000,
  })
}

function withId(ids: number[] | undefined, jobId: number, saved: boolean): number[] {
  const rest = (ids ?? []).filter(id => id !== jobId)
  return saved ? [jobId, ...rest] : rest
}

export function useToggleSaved(jobId: number, listId?: number | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (save: boolean) => (save ? savedJobsApi.save(jobId, listId) : savedJobsApi.unsave(jobId)),
    onMutate: async save => {
      const key = engagementKeys.savedState(jobId)
      await queryClient.cancelQueries({ queryKey: key })
      const previous = queryClient.getQueryData<SavedJobStateResponse>(key)
      const previousIds = queryClient.getQueryData<number[]>(engagementKeys.savedIds)
      queryClient.setQueryData<SavedJobStateResponse>(key, { job_id: jobId, saved: save, changed: true })
      queryClient.setQueryData<number[]>(engagementKeys.savedIds, ids => withId(ids, jobId, save))
      return { previous, previousIds }
    },
    onError: (_error, _save, context) => {
      queryClient.setQueryData(engagementKeys.savedState(jobId), context?.previous)
      queryClient.setQueryData(engagementKeys.savedIds, context?.previousIds)
    },
    onSuccess: state => {
      queryClient.setQueryData(engagementKeys.savedState(jobId), state)
      queryClient.setQueryData<number[]>(engagementKeys.savedIds, ids => withId(ids, jobId, state.saved))
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['engagement', 'saved', 'list'] })
      void queryClient.invalidateQueries({ queryKey: ['ai', 'recommendations'] })
    },
  })
}

export function useSavedJobs(page: number) {
  const { status } = useSession()
  return useQuery({
    queryKey: engagementKeys.savedList(page),
    queryFn: ({ signal }) => savedJobsApi.list({ page, page_size: 20 }, signal),
    enabled: status === 'authenticated',
  })
}

/**
 * Fire-and-forget behaviour signals for recommendations. Only the client event
 * types the backend accepts are sent; save/apply/withdraw are recorded by the
 * server itself, and AI searches record their own search events. Failures never
 * interrupt the user.
 */
export function useTrack() {
  const { status, user } = useSession()
  return useCallback(
    (event: InteractionCreateRequest, employerId?: number) => {
      if (status !== 'authenticated') return
      // The backend refuses worker signals on your own job.
      if (employerId != null && employerId === user?.id) return
      interactionsApi.record(event).catch(() => undefined)
    },
    [status, user?.id],
  )
}

export function useDismiss() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ jobId, source, listId }: { jobId: number; source: InteractionSource; listId?: number | null }) =>
      interactionsApi.record({ interaction_type: 'dismiss', job_id: jobId, source, ...shownList(listId) }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['engagement', 'interactions'] }),
  })
}

export function useInteractions(type: InteractionType | '', page: number) {
  const { status } = useSession()
  return useQuery({
    queryKey: engagementKeys.interactions(type, page),
    queryFn: ({ signal }) =>
      interactionsApi.mine({ interaction_type: type || undefined, page, page_size: 20 }, signal),
    enabled: status === 'authenticated',
  })
}

export function useSearchHistory(page: number) {
  const { status } = useSession()
  return useQuery({
    queryKey: engagementKeys.searchHistory(page),
    queryFn: ({ signal }) => interactionsApi.searchHistory({ page, page_size: 20 }, signal),
    enabled: status === 'authenticated',
  })
}
