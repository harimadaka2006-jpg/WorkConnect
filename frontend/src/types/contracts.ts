export interface AIClassifyRequest {
  title: string
  description?: string
}

export interface AIFilters {
  top_k?: number
  wage_type?: "hourly" | "daily" | "monthly" | null
  min_wage?: number | null
  category?: string | null
  city?: string | null
  state?: string | null
  latitude?: number | null
  longitude?: number | null
  radius_km?: number | null
}

export interface AIResults {
  items: Array<RankedJob>
  count: number
  indexed_candidates: number
  unindexed_candidates: number
  normalized_query?: string | null
  shown_list_id?: number | null
}

export interface AISearchRequest {
  top_k?: number
  wage_type?: "hourly" | "daily" | "monthly" | null
  min_wage?: number | null
  category?: string | null
  city?: string | null
  state?: string | null
  latitude?: number | null
  longitude?: number | null
  radius_km?: number | null
  query: string
}

export interface ApplicationCreateRequest {
  cover_message?: string | null
  shown_list_id?: number | null
}

export interface ApplicationListResponse {
  items: Array<ApplicationResponse>
  total: number
  page: number
  page_size: number
}

export interface ApplicationResponse {
  id: number
  job_id: number
  applicant_id: number
  cover_message: string | null
  status: "pending" | "shortlisted" | "accepted" | "rejected" | "withdrawn"
  employer_note: string | null
  reviewed_at: string | null
  created_at: string
  updated_at: string
  employer_phone: string | null
  job: JobPublicResponse | null
  job_state: "open" | "filled" | "closed" | "cancelled" | "expired" | "unavailable"
}

export interface ChangeEmailRequest {
  email: string
  password: string
}

export interface ConfirmEmailRequest {
  code: string
}

export interface EmailVerificationStatus {
  email: string
  verified: boolean
  required: boolean
  available: boolean
}

export interface EmployerApplicationListResponse {
  items: Array<EmployerApplicationResponse>
  total: number
  page: number
  page_size: number
}

export interface EmployerApplicationResponse {
  id: number
  job_id: number
  applicant_id: number
  cover_message: string | null
  status: "pending" | "shortlisted" | "accepted" | "rejected" | "withdrawn"
  employer_note: string | null
  reviewed_at: string | null
  created_at: string
  updated_at: string
  applicant_name: string
  applicant_phone: string | null
}

export interface ApplicationReviewRequest {
  status: "shortlisted" | "accepted" | "rejected"
  employer_note?: string | null
}

export interface AuthResponse {
  access_token: string
  refresh_token: string
  token_type?: "bearer"
  expires_in: number
  user: UserResponse
}

export interface ClassificationResponse {
  category: string
  similarity?: number | null
  method: "occupation_rules" | "conflicting_rules" | "semantic_fallback"
  needs_confirmation: boolean
  evidence: Record<string, Array<string>>
  suggested_marketplace_category?: string | null
  advisory_only?: boolean
}

export interface EmployerJobListResponse {
  items: Array<JobResponse>
  total: number
  page: number
  page_size: number
}

export interface Flag {
  code: "upfront_payment" | "credential_request" | "income_claim" | "pressure_tactic" | "repeated_post"
  weight: number
  evidence: string
}

export interface ForgotPasswordRequest {
  email: string
}

export interface ForgotPasswordResponse {
  delivery: "email" | "admin"
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>
}

export interface Health {
  status: "ok"
  model_name: "intfloat/multilingual-e5-small"
  model_version: "marketplace-e5-v1-title-description-256"
  dimension: 384
  device: string
  reranker_device: string
  whisper_loaded: boolean
  cuda_allocated_mib?: number | null
  cuda_reserved_mib?: number | null
  cuda_peak_allocated_mib?: number | null
  cuda_peak_reserved_mib?: number | null
}

export interface InteractionCreateRequest {
  interaction_type: "view" | "click" | "search" | "voice_search" | "dismiss"
  job_id?: number | null
  search_query?: string | null
  source?: "feed" | "search" | "voice_search" | "recommendation" | "saved_jobs" | "job_details" | null
  duration_seconds?: number | null
  shown_list_id?: number | null
}

export interface InteractionListResponse {
  items: Array<InteractionResponse>
  total: number
  page: number
  page_size: number
}

export interface InteractionResponse {
  id: number
  job_id: number | null
  interaction_type: "view" | "click" | "save" | "unsave" | "apply" | "withdraw" | "search" | "voice_search" | "dismiss"
  search_query: string | null
  source: string | null
  duration_seconds: number | null
  created_at: string
}

export interface JobCreateRequest {
  title: string
  description: string
  category?: string | null
  subcategory?: string | null
  wage_amount: number | string
  wage_type: "hourly" | "daily" | "monthly"
  currency?: "INR"
  workers_required?: number
  experience_required?: number | string
  required_skills?: string | null
  location: string
  city?: string | null
  state?: string | null
  country?: string
  latitude?: number | string | null
  longitude?: number | string | null
  language?: "en" | "te" | "hi"
  expires_at?: string | null
}

export interface JobListResponse {
  items: Array<JobPublicResponse>
  total: number
  page: number
  page_size: number
  shown_list_id?: number | null
}

export interface JobModerationRequest {
  moderation_status: "approved" | "flagged" | "rejected"
  reason?: string | null
  expected_content_hash?: string | null
}

export interface JobPublicResponse {
  id: number
  employer_id: number
  title: string
  description: string
  category: string | null
  subcategory: string | null
  wage_amount: string
  wage_type: "hourly" | "daily" | "monthly"
  currency: string
  workers_required: number
  experience_required: string
  required_skills: string | null
  location: string
  city: string | null
  state: string | null
  country: string
  latitude: string | null
  longitude: string | null
  language: string
  status: "draft" | "open" | "closed" | "cancelled" | "filled"
  published_at: string | null
  expires_at: string | null
  created_at: string
  updated_at: string
}

export interface JobPublishRequest {
  expires_at?: string | null
}

export interface JobResponse {
  id: number
  employer_id: number
  title: string
  description: string
  category: string | null
  subcategory: string | null
  wage_amount: string
  wage_type: "hourly" | "daily" | "monthly"
  currency: string
  workers_required: number
  experience_required: string
  required_skills: string | null
  location: string
  city: string | null
  state: string | null
  country: string
  latitude: string | null
  longitude: string | null
  language: string
  status: "draft" | "open" | "closed" | "cancelled" | "filled"
  published_at: string | null
  expires_at: string | null
  created_at: string
  updated_at: string
  moderation_status: "pending" | "approved" | "flagged" | "rejected"
  risk_score: string | null
  risk_reason: string | null
  moderation_reason?: string | null
  content_hash?: string | null
}

export interface JobStatusUpdateRequest {
  status: "closed" | "cancelled" | "filled"
}

export interface JobUpdateRequest {
  title?: string | null
  description?: string | null
  category?: string | null
  subcategory?: string | null
  wage_amount?: number | string | null
  wage_type?: "hourly" | "daily" | "monthly" | null
  currency?: "INR" | null
  workers_required?: number | null
  experience_required?: number | string | null
  required_skills?: string | null
  location?: string | null
  city?: string | null
  state?: string | null
  country?: string | null
  latitude?: number | string | null
  longitude?: number | string | null
  language?: "en" | "te" | "hi" | null
  expires_at?: string | null
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LogoutRequest {
  refresh_token: string
}

export interface MessageResponse {
  message: string
}

export interface NotificationBulkReadResponse {
  updated_count: number
}

export interface NotificationListResponse {
  items: Array<NotificationResponse>
  total: number
  page: number
  page_size: number
}

export interface NotificationReadRequest {
  is_read: boolean
}

export interface NotificationResponse {
  id: number
  notification_type: "application_received" | "application_shortlisted" | "application_accepted" | "application_rejected" | "application_withdrawn" | "job_recommended" | "job_status" | "system"
  title: string
  message: string
  payload: Record<string, unknown> | null
  is_read: boolean
  read_at: string | null
  created_at: string
}

export interface PasswordResetCodeResponse {
  code: string
  expires_at: string
}

export interface PasswordResetItem {
  user_id: number
  full_name: string
  email: string
  phone: string | null
  requested_at: string
  code_expires_at: string | null
}

export interface PasswordResetListResponse {
  items: Array<PasswordResetItem>
}

export interface ProfileCompletenessResponse {
  completeness_percentage: number
  completed_fields: Array<string>
  missing_fields: Array<string>
  is_complete: boolean
}

export interface ProfileResponse {
  id: number
  user_id: number
  bio: string | null
  location: string | null
  city: string | null
  state: string | null
  country: string
  latitude: string | null
  longitude: string | null
  preferred_language: string
  experience_years: string
  is_available_for_work: boolean
  profile_image_url: string | null
  created_at: string
  updated_at: string
}

export interface ProfileUpdateRequest {
  bio?: string | null
  location?: string | null
  city?: string | null
  state?: string | null
  country?: string | null
  latitude?: number | string | null
  longitude?: number | string | null
  preferred_language?: "en" | "te" | "hi" | null
  experience_years?: number | string | null
  is_available_for_work?: boolean | null
  profile_image_url?: string | null
}

export interface RankedJob {
  job: JobPublicResponse
  ranking_score: number
  semantic_similarity?: number | null
  bm25_score?: number | null
  reranker_score?: number | null
  distance_km?: number | null
  content_score?: number | null
  collaborative_score?: number | null
  related?: boolean | null
}

export interface RecruitmentSummaryResponse {
  job_id: number
  job_title: string
  job_status: string
  workers_required: number
  total_applications: number
  pending: number
  shortlisted: number
  accepted: number
  rejected: number
  withdrawn: number
  remaining_positions: number
  hiring_complete: boolean
}

export interface RefreshTokenRequest {
  refresh_token: string
}

export interface RegisterRequest {
  full_name: string
  email: string
  phone?: string | null
  password: string
}

export interface ResetPasswordRequest {
  email: string
  code: string
  new_password: string
}

export interface SavedJobListResponse {
  items: Array<SavedJobResponse>
  total: number
  page: number
  page_size: number
}

export interface SavedJobResponse {
  job_id: number
  saved_at: string
  available: boolean
  job: JobPublicResponse | null
}

export interface SavedJobStateResponse {
  job_id: number
  saved: boolean
  changed: boolean
}

export interface Screening {
  review_priority: "no_flag" | "review" | "high_review"
  rule_score: number
  flags: Array<Flag>
}

export interface ScreeningResponse {
  job: JobResponse
  screening: Screening
  score_explanation?: string
}

export interface SkillCreateRequest {
  name: string
  category: string
}

export interface SkillListResponse {
  items: Array<SkillResponse>
  total: number
  page: number
  page_size: number
}

export interface SkillResponse {
  id: number
  name: string
  category: string
  created_at: string
  updated_at: string
}

export interface SkillUpdateRequest {
  name?: string | null
  category?: string | null
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type?: "bearer"
  expires_in: number
}

export interface TrainingConsentRequest {
  allowed: boolean
  notice_version: string
  language: "en" | "te" | "hi"
}

export interface TrainingConsentResponse {
  allowed: boolean
  answered: boolean
  notice_version: string
  decided_at: string | null
}

export interface UnreadCountResponse {
  unread_count: number
}

export interface UserResponse {
  id: number
  full_name: string
  email: string
  phone?: string | null
  is_active: boolean
  is_admin: boolean
  is_email_verified: boolean
  created_at: string
  updated_at: string
}

export interface UserSkillCreateRequest {
  skill_id: number
  experience_years?: number | string
}

export interface UserSkillResponse {
  user_id: number
  skill_id: number
  experience_years: string
  skill: SkillResponse
  created_at: string
  updated_at: string
}

export interface UserSkillUpdateRequest {
  experience_years: number | string
}

export interface UserUpdateRequest {
  full_name?: string | null
  phone?: string | null
}

export interface ValidationError {
  loc: Array<string | number>
  msg: string
  type: string
  input?: unknown
  ctx?: Record<string, unknown>
}

export interface VoiceResults {
  items: Array<RankedJob>
  count: number
  indexed_candidates: number
  unindexed_candidates: number
  normalized_query?: string | null
  transcript: string
  language: string
  speech_model: string
  shown_list_id?: number | null
}