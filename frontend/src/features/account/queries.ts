import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { authApi, profilesApi, skillsApi, usersApi } from '../../services/api/endpoints'
import type { ProfileUpdateRequest, UserUpdateRequest } from '../../types/contracts'
import { useSession } from '../auth/SessionProvider'

export const accountKeys = {
  profile: ['account', 'profile'] as const,
  emailVerification: ['account', 'email-verification'] as const,
  completeness: ['account', 'completeness'] as const,
  // The address changes with every upload, so a loaded photo never goes stale.
  photo: (url: string) => ['profile-photo', url] as const,
  skills: ['account', 'skills'] as const,
  catalogue: (search: string, category: string) => ['skills', 'catalogue', search, category] as const,
}

export function useProfile() {
  const { status } = useSession()
  return useQuery({
    queryKey: accountKeys.profile,
    queryFn: ({ signal }) => profilesApi.get(signal),
    enabled: status === 'authenticated',
    staleTime: 60_000,
  })
}

export function useEmailVerification() {
  const { status, user } = useSession()
  return useQuery({
    queryKey: accountKeys.emailVerification,
    queryFn: ({ signal }) => authApi.emailVerification(signal),
    enabled: status === 'authenticated' && user?.is_email_verified === false,
  })
}

export function useCompleteness() {
  const { status } = useSession()
  return useQuery({
    queryKey: accountKeys.completeness,
    queryFn: ({ signal }) => profilesApi.completeness(signal),
    enabled: status === 'authenticated',
  })
}

export function usePhoto(url: string | null) {
  return useQuery({
    queryKey: accountKeys.photo(url ?? ''),
    queryFn: ({ signal }) => profilesApi.photo(signal),
    enabled: !!url,
    staleTime: Infinity,
  })
}

export function useMySkills() {
  const { status } = useSession()
  return useQuery({
    queryKey: accountKeys.skills,
    queryFn: ({ signal }) => profilesApi.skills(signal),
    enabled: status === 'authenticated',
  })
}

/** Skill catalogue lookup (public). Max page size is 100. */
export function useSkillCatalogue(search: string, category: string) {
  return useQuery({
    queryKey: accountKeys.catalogue(search, category),
    queryFn: ({ signal }) =>
      skillsApi.list({ search: search.trim() || undefined, category: category || undefined, page: 1, page_size: 100 }, signal),
    enabled: search.trim().length > 0 || category.length > 0,
    staleTime: 10 * 60_000,
  })
}

function useInvalidateAccount() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['account'] })
    // Profile and skills feed the AI recommendations.
    void queryClient.invalidateQueries({ queryKey: ['ai', 'recommendations'] })
  }
}

export function useUpdateProfile() {
  const queryClient = useQueryClient()
  const invalidate = useInvalidateAccount()
  return useMutation({
    mutationFn: (body: ProfileUpdateRequest) => profilesApi.update(body),
    onSuccess: profile => {
      queryClient.setQueryData(accountKeys.profile, profile)
      invalidate()
    },
  })
}

/** Save a new photo, or remove the current one with `null`. */
export function useSavePhoto() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (photo: Blob | null) => (photo ? profilesApi.setPhoto(photo) : profilesApi.removePhoto()),
    onSuccess: (profile, photo) => {
      if (photo && profile.profile_image_url) queryClient.setQueryData(accountKeys.photo(profile.profile_image_url), photo)
      queryClient.setQueryData(accountKeys.profile, profile)
      void queryClient.invalidateQueries({ queryKey: accountKeys.completeness })
    },
  })
}

export function useUpdateUser() {
  const { replaceUser } = useSession()
  const invalidate = useInvalidateAccount()
  return useMutation({
    mutationFn: (body: UserUpdateRequest) => usersApi.update(body),
    onSuccess: user => {
      replaceUser(user)
      invalidate()
    },
  })
}

export function useSkillMutations() {
  const invalidate = useInvalidateAccount()
  const add = useMutation({
    mutationFn: ({ skillId, years }: { skillId: number; years: number }) => profilesApi.addSkill(skillId, years),
    onSuccess: invalidate,
  })
  const update = useMutation({
    mutationFn: ({ skillId, years }: { skillId: number; years: number }) => profilesApi.updateSkill(skillId, years),
    onSuccess: invalidate,
  })
  const remove = useMutation({
    mutationFn: (skillId: number) => profilesApi.removeSkill(skillId),
    onSuccess: invalidate,
  })
  return { add, update, remove }
}
