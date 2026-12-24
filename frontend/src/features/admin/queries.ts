import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { adminApi, aiApi, skillsApi, type ModerationStatus } from '../../services/api/endpoints'
import type { JobModerationRequest, SkillCreateRequest, SkillUpdateRequest } from '../../types/contracts'

export const adminKeys = {
  jobs: (moderation: ModerationStatus | '', page: number) => ['admin', 'jobs', moderation, page] as const,
  job: (jobId: number) => ['admin', 'job', jobId] as const,
  skills: (search: string, category: string, page: number) => ['admin', 'skills', search, category, page] as const,
  resets: ['admin', 'password-resets'] as const,
  health: ['admin', 'ai-health'] as const,
}

export function useAdminJobs(moderation: ModerationStatus | '', page: number) {
  return useQuery({
    queryKey: adminKeys.jobs(moderation, page),
    queryFn: ({ signal }) => adminApi.jobs({ moderation_status: moderation || undefined, page, page_size: 20 }, signal),
  })
}

export function useAdminJob(jobId: number | null) {
  return useQuery({
    queryKey: adminKeys.job(jobId ?? 0),
    queryFn: ({ signal }) => adminApi.job(jobId!, signal),
    enabled: jobId != null,
  })
}

export function useModeration() {
  const queryClient = useQueryClient()
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin'] })
    void queryClient.invalidateQueries({ queryKey: ['jobs'] })
  }
  const moderate = useMutation({
    mutationFn: ({ jobId, body }: { jobId: number; body: JobModerationRequest }) => adminApi.moderate(jobId, body),
    onSuccess: refresh,
  })
  const screen = useMutation({ mutationFn: (jobId: number) => adminApi.screen(jobId), onSuccess: refresh })
  return { moderate, screen }
}

export function useAdminSkills(search: string, category: string, page: number) {
  return useQuery({
    queryKey: adminKeys.skills(search, category, page),
    queryFn: ({ signal }) =>
      skillsApi.list({ search: search.trim() || undefined, category: category || undefined, page, page_size: 25 }, signal),
  })
}

export function useSkillAdmin() {
  const queryClient = useQueryClient()
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin', 'skills'] })
    void queryClient.invalidateQueries({ queryKey: ['skills'] })
  }
  const create = useMutation({ mutationFn: (body: SkillCreateRequest) => adminApi.createSkill(body), onSuccess: refresh })
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: SkillUpdateRequest }) => adminApi.updateSkill(id, body),
    onSuccess: refresh,
  })
  const remove = useMutation({ mutationFn: (id: number) => adminApi.deleteSkill(id), onSuccess: refresh })
  return { create, update, remove }
}

export function usePasswordResets() {
  return useQuery({ queryKey: adminKeys.resets, queryFn: ({ signal }) => adminApi.passwordResets(signal) })
}

export function useIssueResetCode() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (userId: number) => adminApi.issueResetCode(userId),
    // The code is shown once and must not stay in the cache.
    gcTime: 0,
    onSettled: () => queryClient.invalidateQueries({ queryKey: adminKeys.resets }),
  })
}

export function useAiHealth() {
  return useQuery({
    queryKey: adminKeys.health,
    queryFn: ({ signal }) => aiApi.health(signal),
    retry: false,
    refetchOnWindowFocus: false,
  })
}
