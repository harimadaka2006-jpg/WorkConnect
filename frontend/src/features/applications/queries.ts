import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { applicationsApi, type ApplicationStatus } from '../../services/api/endpoints'
import { useSession } from '../auth/SessionProvider'

export const applicationKeys = {
  mine: (status: ApplicationStatus | '', page: number) => ['applications', 'mine', status, page] as const,
  forJob: (jobId: number) => ['applications', 'for-job', jobId] as const,
}

export const WITHDRAWABLE: ReadonlySet<ApplicationStatus> = new Set(['pending', 'shortlisted'])

export function useMyApplications(status: ApplicationStatus | '', page: number) {
  const { status: session } = useSession()
  return useQuery({
    queryKey: applicationKeys.mine(status, page),
    queryFn: ({ signal }) => applicationsApi.mine({ status: status || undefined, page, page_size: 20 }, signal),
    enabled: session === 'authenticated',
  })
}

/**
 * There is no "my application for job X" endpoint, so the job page looks the
 * job up in the newest 100 of the user's applications (backend page limit).
 * A duplicate apply is still refused by the backend (409).
 */
export function useMyApplicationForJob(jobId: number, enabled: boolean) {
  const { status: session } = useSession()
  return useQuery({
    queryKey: applicationKeys.forJob(jobId),
    queryFn: async ({ signal }) => {
      const list = await applicationsApi.mine({ page: 1, page_size: 100 }, signal)
      return list.items.find(a => a.job_id === jobId && a.status !== 'withdrawn') ?? list.items.find(a => a.job_id === jobId) ?? null
    },
    enabled: enabled && session === 'authenticated' && jobId > 0,
  })
}

function useInvalidateApplications() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['applications'] })
    void queryClient.invalidateQueries({ queryKey: ['ai', 'recommendations'] })
  }
}

export function useApply(jobId: number, listId?: number) {
  const invalidate = useInvalidateApplications()
  return useMutation({
    mutationFn: (message: string | null) => applicationsApi.apply(jobId, message, listId),
    onSuccess: invalidate,
  })
}

export function useWithdraw() {
  const invalidate = useInvalidateApplications()
  return useMutation({
    mutationFn: (applicationId: number) => applicationsApi.withdraw(applicationId),
    onSuccess: invalidate,
  })
}
