import { api } from './client'
import type {
  AIClassifyRequest,
  AIFilters,
  AIResults,
  AISearchRequest,
  ApplicationListResponse,
  ApplicationResponse,
  ApplicationReviewRequest,
  EmployerApplicationListResponse,
  EmployerApplicationResponse,
  AuthResponse,
  ChangeEmailRequest,
  ClassificationResponse,
  EmailVerificationStatus,
  EmployerJobListResponse,
  ForgotPasswordResponse,
  Health,
  InteractionCreateRequest,
  InteractionListResponse,
  InteractionResponse,
  JobCreateRequest,
  JobListResponse,
  JobModerationRequest,
  JobPublicResponse,
  JobResponse,
  JobUpdateRequest,
  LoginRequest,
  MessageResponse,
  NotificationBulkReadResponse,
  NotificationListResponse,
  NotificationResponse,
  PasswordResetCodeResponse,
  PasswordResetListResponse,
  ProfileCompletenessResponse,
  ProfileResponse,
  ProfileUpdateRequest,
  RecruitmentSummaryResponse,
  RegisterRequest,
  ResetPasswordRequest,
  SavedJobListResponse,
  SavedJobStateResponse,
  ScreeningResponse,
  SkillCreateRequest,
  SkillListResponse,
  SkillResponse,
  SkillUpdateRequest,
  TrainingConsentRequest,
  TrainingConsentResponse,
  UnreadCountResponse,
  UserResponse,
  UserSkillResponse,
  UserUpdateRequest,
  VoiceResults,
} from '../../types/contracts'

/** Thin typed wrappers. Every path and field here exists in backend_openapi.json. */

export const authApi = {
  login: (body: LoginRequest) => api.post<AuthResponse>('/auth/login', body).then(r => r.data),
  register: (body: RegisterRequest) => api.post<AuthResponse>('/auth/register', body).then(r => r.data),
  logout: (refreshToken: string) =>
    api.post<MessageResponse>('/auth/logout', { refresh_token: refreshToken }).then(r => r.data),
  logoutAll: () => api.post<MessageResponse>('/auth/logout-all').then(r => r.data),
  forgotPassword: (email: string) =>
    api.post<ForgotPasswordResponse>('/auth/forgot-password', { email }).then(r => r.data),
  resetPassword: (body: ResetPasswordRequest) =>
    api.post<MessageResponse>('/auth/reset-password', body).then(r => r.data),
  emailVerification: (signal?: AbortSignal) =>
    api.get<EmailVerificationStatus>('/auth/email-verification', { signal }).then(r => r.data),
  sendEmailCode: () => api.post<EmailVerificationStatus>('/auth/email-verification/send').then(r => r.data),
  confirmEmail: (code: string) =>
    api.post<EmailVerificationStatus>('/auth/email-verification/confirm', { code }).then(r => r.data),
  changeUnverifiedEmail: (body: ChangeEmailRequest) =>
    api.post<EmailVerificationStatus>('/auth/email-verification/change-email', body).then(r => r.data),
  me: (signal?: AbortSignal) => api.get<UserResponse>('/auth/me', { signal }).then(r => r.data),
}

export type WageType = 'hourly' | 'daily' | 'monthly'
export type JobSort = 'newest' | 'oldest' | 'wage_high' | 'wage_low'
export type Language = 'en' | 'te' | 'hi'
export type JobStatus = JobResponse['status']
export type ModerationStatus = JobResponse['moderation_status']
export type ApplicationStatus = ApplicationResponse['status']

export interface JobListParams {
  search?: string
  category?: string
  city?: string
  state?: string
  wage_type?: WageType
  min_wage?: number
  max_wage?: number
  language?: Language
  sort_by?: JobSort
  page?: number
  page_size?: number
}

export interface PageParams {
  page?: number
  page_size?: number
}

/** Drop empty values so the backend never sees blank filters. */
export function compact<T extends object>(params: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
  ) as Partial<T>
}

/** Links a choice to the saved list the job was picked from, when there is one. */
export function shownList(listId?: number | null): { shown_list_id?: number } {
  return listId ? { shown_list_id: listId } : {}
}

export const jobsApi = {
  list: (params: JobListParams, signal?: AbortSignal) =>
    api.get<JobListResponse>('/jobs', { params: compact(params), signal }).then(r => r.data),
  get: (jobId: number, signal?: AbortSignal) =>
    api.get<JobPublicResponse>(`/jobs/${jobId}`, { signal }).then(r => r.data),
}

/** The signed-in user's own postings (employer side). */
export const employerJobsApi = {
  create: (body: JobCreateRequest) => api.post<JobResponse>('/jobs', body).then(r => r.data),
  list: (params: PageParams & { status?: JobStatus; moderation_status?: ModerationStatus }, signal?: AbortSignal) =>
    api.get<EmployerJobListResponse>('/jobs/me', { params: compact(params), signal }).then(r => r.data),
  get: (jobId: number, signal?: AbortSignal) => api.get<JobResponse>(`/jobs/me/${jobId}`, { signal }).then(r => r.data),
  update: (jobId: number, body: JobUpdateRequest) => api.patch<JobResponse>(`/jobs/me/${jobId}`, body).then(r => r.data),
  publish: (jobId: number, expiresAt: string | null) =>
    api.post<JobResponse>(`/jobs/me/${jobId}/publish`, { expires_at: expiresAt }).then(r => r.data),
  setStatus: (jobId: number, status: 'closed' | 'cancelled' | 'filled') =>
    api.patch<JobResponse>(`/jobs/me/${jobId}/status`, { status }).then(r => r.data),
  applications: (jobId: number, params: PageParams & { status?: ApplicationStatus }, signal?: AbortSignal) =>
    api
      .get<EmployerApplicationListResponse>(`/jobs/me/${jobId}/applications`, { params: compact(params), signal })
      .then(r => r.data),
  review: (jobId: number, applicationId: number, body: ApplicationReviewRequest) =>
    api
      .patch<EmployerApplicationResponse>(`/jobs/me/${jobId}/applications/${applicationId}/review`, body)
      .then(r => r.data),
  recruitment: (jobId: number, signal?: AbortSignal) =>
    api.get<RecruitmentSummaryResponse>(`/jobs/me/${jobId}/recruitment`, { signal }).then(r => r.data),
}

export const applicationsApi = {
  apply: (jobId: number, coverMessage: string | null, listId?: number | null) =>
    api.post<ApplicationResponse>(`/jobs/${jobId}/applications`, { cover_message: coverMessage, ...shownList(listId) }).then(r => r.data),
  mine: (params: PageParams & { status?: ApplicationStatus }, signal?: AbortSignal) =>
    api.get<ApplicationListResponse>('/applications/me', { params: compact(params), signal }).then(r => r.data),
  withdraw: (applicationId: number) =>
    api.post<ApplicationResponse>(`/applications/me/${applicationId}/withdraw`).then(r => r.data),
}

export const privacyApi = {
  trainingConsent: (signal?: AbortSignal) =>
    api.get<TrainingConsentResponse>('/privacy/training-consent', { signal }).then(r => r.data),
  setTrainingConsent: (body: TrainingConsentRequest) =>
    api.put<TrainingConsentResponse>('/privacy/training-consent', body).then(r => r.data),
}

export const usersApi = {
  update: (body: UserUpdateRequest) => api.patch<UserResponse>('/users/me', body).then(r => r.data),
}

export const profilesApi = {
  get: (signal?: AbortSignal) => api.get<ProfileResponse>('/profiles/me', { signal }).then(r => r.data),
  update: (body: ProfileUpdateRequest) => api.patch<ProfileResponse>('/profiles/me', body).then(r => r.data),
  photo: (signal?: AbortSignal) => api.get<Blob>('/profiles/me/photo', { responseType: 'blob', signal }).then(r => r.data),
  /** Raw JPEG bytes in the body (not multipart). */
  setPhoto: (photo: Blob) =>
    api.put<ProfileResponse>('/profiles/me/photo', photo, { headers: { 'Content-Type': 'image/jpeg' } }).then(r => r.data),
  removePhoto: () => api.delete<ProfileResponse>('/profiles/me/photo').then(r => r.data),
  completeness: (signal?: AbortSignal) =>
    api.get<ProfileCompletenessResponse>('/profiles/me/completeness', { signal }).then(r => r.data),
  skills: (signal?: AbortSignal) => api.get<UserSkillResponse[]>('/profiles/me/skills', { signal }).then(r => r.data),
  addSkill: (skillId: number, experienceYears: number) =>
    api
      .post<UserSkillResponse>('/profiles/me/skills', { skill_id: skillId, experience_years: experienceYears })
      .then(r => r.data),
  updateSkill: (skillId: number, experienceYears: number) =>
    api
      .patch<UserSkillResponse>(`/profiles/me/skills/${skillId}`, { experience_years: experienceYears })
      .then(r => r.data),
  removeSkill: (skillId: number) => api.delete(`/profiles/me/skills/${skillId}`).then(() => undefined),
}

export const skillsApi = {
  categories: (signal?: AbortSignal) => api.get<string[]>('/skills/categories', { signal }).then(r => r.data),
  list: (params: PageParams & { search?: string; category?: string }, signal?: AbortSignal) =>
    api.get<SkillListResponse>('/skills', { params: compact(params), signal }).then(r => r.data),
}

export const savedJobsApi = {
  list: (params: PageParams & { available_only?: boolean }, signal?: AbortSignal) =>
    api.get<SavedJobListResponse>('/saved-jobs', { params: compact(params), signal }).then(r => r.data),
  state: (jobId: number, signal?: AbortSignal) =>
    api.get<SavedJobStateResponse>(`/saved-jobs/${jobId}`, { signal }).then(r => r.data),
  save: (jobId: number, listId?: number | null) => api.put<SavedJobStateResponse>(`/saved-jobs/${jobId}`, undefined, { params: shownList(listId) }).then(r => r.data),
  unsave: (jobId: number) => api.delete<SavedJobStateResponse>(`/saved-jobs/${jobId}`).then(r => r.data),
}

export const interactionsApi = {
  record: (body: InteractionCreateRequest) =>
    api.post<InteractionResponse>('/interactions', compact(body)).then(r => r.data),
  mine: (params: PageParams & { interaction_type?: InteractionResponse['interaction_type'] }, signal?: AbortSignal) =>
    api.get<InteractionListResponse>('/interactions/me', { params: compact(params), signal }).then(r => r.data),
  searchHistory: (params: PageParams, signal?: AbortSignal) =>
    api.get<InteractionListResponse>('/interactions/me/search-history', { params: compact(params), signal }).then(r => r.data),
}

export const notificationsApi = {
  list: (params: PageParams & { unread_only?: boolean }, signal?: AbortSignal) =>
    api.get<NotificationListResponse>('/notifications', { params: compact(params), signal }).then(r => r.data),
  unreadCount: (signal?: AbortSignal) =>
    api.get<UnreadCountResponse>('/notifications/unread-count', { signal }).then(r => r.data),
  markRead: (id: number, isRead = true) =>
    api.patch<NotificationResponse>(`/notifications/${id}/read`, { is_read: isRead }).then(r => r.data),
  markAllRead: () => api.post<NotificationBulkReadResponse>('/notifications/read-all').then(r => r.data),
}

export type VoiceLanguage = Language | 'auto'

export const aiApi = {
  search: (body: AISearchRequest, signal?: AbortSignal) =>
    api.post<AIResults>('/ai/search', compact(body), { signal }).then(r => r.data),
  recommendations: (body: AIFilters, signal?: AbortSignal) =>
    api.post<AIResults>('/ai/recommendations', compact(body), { signal }).then(r => r.data),
  classify: (body: AIClassifyRequest, signal?: AbortSignal) =>
    api.post<ClassificationResponse>('/ai/classify', body, { signal }).then(r => r.data),
  health: (signal?: AbortSignal) => api.get<Health>('/ai/health', { signal }).then(r => r.data),
  /** Raw audio bytes in the body (not multipart); language and filters go in the query string. */
  voiceSearch: (audio: Blob, language: VoiceLanguage, filters: AIFilters = {}, signal?: AbortSignal) =>
    api
      .post<VoiceResults>('/ai/voice-search', audio, {
        params: compact({ ...filters, language }),
        headers: { 'Content-Type': audio.type || 'application/octet-stream' },
        signal,
        timeout: 120_000,
      })
      .then(r => r.data),
}

export const adminApi = {
  jobs: (params: PageParams & { status?: JobStatus; moderation_status?: ModerationStatus }, signal?: AbortSignal) =>
    api.get<EmployerJobListResponse>('/admin/jobs', { params: compact(params), signal }).then(r => r.data),
  job: (jobId: number, signal?: AbortSignal) => api.get<JobResponse>(`/admin/jobs/${jobId}`, { signal }).then(r => r.data),
  moderate: (jobId: number, body: JobModerationRequest) =>
    api.patch<JobResponse>(`/admin/jobs/${jobId}/moderation`, body).then(r => r.data),
  screen: (jobId: number) => api.post<ScreeningResponse>(`/admin/jobs/${jobId}/screen`).then(r => r.data),
  passwordResets: (signal?: AbortSignal) =>
    api.get<PasswordResetListResponse>('/admin/password-resets', { signal }).then(r => r.data),
  issueResetCode: (userId: number) =>
    api.post<PasswordResetCodeResponse>(`/admin/password-resets/${userId}/code`).then(r => r.data),
  createSkill: (body: SkillCreateRequest) => api.post<SkillResponse>('/admin/skills', body).then(r => r.data),
  updateSkill: (skillId: number, body: SkillUpdateRequest) =>
    api.patch<SkillResponse>(`/admin/skills/${skillId}`, body).then(r => r.data),
  deleteSkill: (skillId: number) => api.delete(`/admin/skills/${skillId}`).then(() => undefined),
}
