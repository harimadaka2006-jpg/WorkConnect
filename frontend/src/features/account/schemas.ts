import { z } from 'zod'

/** Mirrors UserUpdateRequest + ProfileUpdateRequest limits from the OpenAPI contract. */
export const profileFormSchema = z.object({
  full_name: z.string().trim().min(2, 'validation.nameLength').max(100, 'validation.nameLength'),
  phone: z.string().trim().max(20, 'validation.phone'),
  bio: z.string().max(2000, 'validation.tooLong'),
  location: z.string().max(255, 'validation.tooLong'),
  city: z.string().max(100, 'validation.tooLong'),
  state: z.string().max(100, 'validation.tooLong'),
  experience_years: z
    .string()
    .refine(v => v.trim() === '' || (Number.isFinite(Number(v)) && Number(v) >= 0 && Number(v) <= 80), 'validation.years'),
  is_available_for_work: z.boolean(),
})

export type ProfileFormValues = z.infer<typeof profileFormSchema>

/** Blank text means "clear it" (the backend stores null). */
export const blankToNull = (value: string): string | null => (value.trim() === '' ? null : value.trim())
