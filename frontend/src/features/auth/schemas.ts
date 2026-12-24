import { z } from 'zod'
import { isIndianMobile } from '../../lib/phone'

/**
 * Client-side checks mirror backend/app/schemas/auth.py and core/security.py
 * (name 2–100, email <=255, optional 10-digit Indian mobile, password 8–128 and not blank). The
 * backend stays authoritative. Messages are i18n keys resolved at render time.
 */
export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 128

const newPassword = z
  .string()
  .min(PASSWORD_MIN, 'validation.passwordMin')
  .max(PASSWORD_MAX, 'validation.passwordMax')
  .refine(value => value.trim().length > 0, 'validation.passwordBlank')

/** One-time codes are 8 digits, often written in two groups. */
export const codeField = z
  .string()
  .transform(value => value.replace(/[\s-]/g, ''))
  .refine(value => /^[0-9]{8}$/.test(value), 'validation.code')

export const loginSchema = z.object({
  email: z.string().trim().min(1, 'validation.required').max(255, 'validation.email').email('validation.email'),
  password: z.string().min(1, 'validation.required').max(PASSWORD_MAX, 'validation.passwordMax'),
})
export type LoginValues = z.infer<typeof loginSchema>

export const registerSchema = z.object({
  full_name: z.string().trim().min(2, 'validation.nameLength').max(100, 'validation.nameLength'),
  email: z.string().trim().min(1, 'validation.required').max(255, 'validation.email').email('validation.email'),
  phone: z.string().trim().refine(v => v === '' || isIndianMobile(v), 'validation.phone'),
  password: newPassword,
})
export type RegisterValues = z.infer<typeof registerSchema>

export const resetPasswordSchema = z.object({
  email: loginSchema.shape.email,
  code: codeField,
  password: newPassword,
})
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>
