import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { employerJobsApi, jobsApi, type ApplicationStatus, type JobStatus } from '../../services/api/endpoints'
import type { ApplicationReviewRequest, JobCreateRequest, JobUpdateRequest } from '../../types/contracts'
import { useSession } from '../auth/SessionProvider'

export const employerKeys = {
  list: (status: JobStatus | '', page: number) => ['employer', 'jobs', status, page] as const,
  job: (jobId: number) => ['employer', 'job', jobId] as const,
  applicants: (jobId: number, status: ApplicationStatus | '', page: number) => ['employer', 'applicants', jobId, status, page] as const,
  recruitment: (jobId: number) => ['employer', 'recruitment', jobId] as const,
}

export function useMyPostings(status: JobStatus | '', page: number) {
  const { status: session } = useSession()
  return useQuery({
    queryKey: employerKeys.list(status, page),
    queryFn: ({ signal }) => employerJobsApi.list({ status: status || undefined, page, page_size: 20 }, signal),
    enabled: session === 'authenticated',
  })
}

export function useMyPosting(jobId: number) {
  const { status: session } = useSession()
  return useQuery({
    queryKey: employerKeys.job(jobId),
    queryFn: ({ signal }) => employerJobsApi.get(jobId, signal),
    enabled: session === 'authenticated' && jobId > 0,
  })
}

export function useApplicants(jobId: number, status: ApplicationStatus | '', page: number) {
  return useQuery({
    queryKey: employerKeys.applicants(jobId, status, page),
    queryFn: ({ signal }) => employerJobsApi.applications(jobId, { status: status || undefined, page, page_size: 20 }, signal),
    enabled: jobId > 0,
  })
}

export function useRecruitment(jobId: number) {
  return useQuery({
    queryKey: employerKeys.recruitment(jobId),
    queryFn: ({ signal }) => employerJobsApi.recruitment(jobId, signal),
    enabled: jobId > 0,
  })
}

function useInvalidateEmployer() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['employer'] })
    void queryClient.invalidateQueries({ queryKey: ['jobs'] })
  }
}

export function useCreateJob() {
  const invalidate = useInvalidateEmployer()
  return useMutation({ mutationFn: (body: JobCreateRequest) => employerJobsApi.create(body), onSuccess: invalidate })
}

export function useUpdateJob(jobId: number) {
  const invalidate = useInvalidateEmployer()
  return useMutation({ mutationFn: (body: JobUpdateRequest) => employerJobsApi.update(jobId, body), onSuccess: invalidate })
}

export function usePostingActions() {
  const invalidate = useInvalidateEmployer()
  const publish = useMutation({
    mutationFn: ({ jobId, expiresAt }: { jobId: number; expiresAt: string | null }) => employerJobsApi.publish(jobId, expiresAt),
    onSuccess: invalidate,
  })
  const setStatus = useMutation({
    mutationFn: ({ jobId, status }: { jobId: number; status: 'closed' | 'cancelled' | 'filled' }) => employerJobsApi.setStatus(jobId, status),
    onSuccess: invalidate,
  })
  return { publish, setStatus }
}

export function useReview(jobId: number) {
  const invalidate = useInvalidateEmployer()
  return useMutation({
    mutationFn: ({ applicationId, body }: { applicationId: number; body: ApplicationReviewRequest }) =>
      employerJobsApi.review(jobId, applicationId, body),
    onSuccess: invalidate,
  })
}

/** Public job lookup used to show titles next to a worker's applications. */
export function publicJobQuery(jobId: number) {
  return {
    queryKey: ['jobs', 'detail', jobId] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => jobsApi.get(jobId, signal),
    retry: false,
    staleTime: 5 * 60_000,
  }
}
