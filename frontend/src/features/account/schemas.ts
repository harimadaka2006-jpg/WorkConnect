import { z } from 'zod'
import { isIndianMobile } from '../../lib/phone'

/**
 * Mirrors UserUpdateRequest + ProfileUpdateRequest limits from the OpenAPI contract.
 * `savedPhone` stays acceptable while unchanged, so an account with an older,
 * shorter number can still edit the rest of its profile.
 */
export const profileFormSchema = (savedPhone: string) => z.object({
  full_name: z.string().trim().min(2, 'validation.nameLength').max(100, 'validation.nameLength'),
  phone: z.string().trim().refine(v => v === '' || v === savedPhone || isIndianMobile(v), 'validation.phone'),
  bio: z.string().max(2000, 'validation.tooLong'),
  location: z.string().max(255, 'validation.tooLong'),
  city: z.string().max(100, 'validation.tooLong'),
  state: z.string().max(100, 'validation.tooLong'),
  experience_years: z
    .string()
    .refine(v => v.trim() === '' || (Number.isFinite(Number(v)) && Number(v) >= 0 && Number(v) <= 80), 'validation.years'),
  is_available_for_work: z.boolean(),
})

export type ProfileFormValues = z.infer<ReturnType<typeof profileFormSchema>>

/** Blank text means "clear it" (the backend stores null). */
export const blankToNull = (value: string): string | null => (value.trim() === '' ? null : value.trim())
