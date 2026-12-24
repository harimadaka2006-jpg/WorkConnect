import { z } from 'zod'
import { isIndianMobile } from '../../lib/phone'

/**
 * Client-side checks mirror backend/app/schemas/auth.py and core/security.py
 * (name 2–100, email <=255, optional 10-digit Indian mobile, password 8–128 and not blank). The
 * backend stays authoritative. Messages are i18n keys resolved at render time.
 */
export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 128

export const loginSchema = z.object({
  email: z.string().trim().min(1, 'validation.required').max(255, 'validation.email').email('validation.email'),
  password: z.string().min(1, 'validation.required').max(PASSWORD_MAX, 'validation.passwordMax'),
})
export type LoginValues = z.infer<typeof loginSchema>

export const registerSchema = z.object({
  full_name: z.string().trim().min(2, 'validation.nameLength').max(100, 'validation.nameLength'),
  email: z.string().trim().min(1, 'validation.required').max(255, 'validation.email').email('validation.email'),
  phone: z.string().trim().refine(v => v === '' || isIndianMobile(v), 'validation.phone'),
  password: z
    .string()
    .min(PASSWORD_MIN, 'validation.passwordMin')
    .max(PASSWORD_MAX, 'validation.passwordMax')
    .refine(value => value.trim().length > 0, 'validation.passwordBlank'),
})
export type RegisterValues = z.infer<typeof registerSchema>
