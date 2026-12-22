import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useSession } from '../auth/SessionProvider'
import { useProfile, useUpdateProfile } from './queries'
import { setLanguage, type LanguageCode } from '../../i18n'

const SUPPORTED: ReadonlySet<string> = new Set(['en', 'te', 'hi'])

/**
 * Keeps the app language and the profile's preferred_language in step.
 * - After sign-in the profile wins, except when it still holds the default
 *   "en" and the user already picked Telugu or Hindi on this device: then the
 *   device choice is saved to the profile.
 * - Later language changes while signed in are saved to the profile.
 */
export function LanguageSync() {
  const { i18n } = useTranslation()
  const { status, user } = useSession()
  const profile = useProfile()
  const update = useUpdateProfile()
  const syncedFor = useRef<number | null>(null)
  const mutate = update.mutate
  const current = i18n.resolvedLanguage ?? 'en'
  const saved = profile.data?.preferred_language

  useEffect(() => {
    if (status !== 'authenticated' || !user || !saved || !SUPPORTED.has(current)) return
    if (syncedFor.current !== user.id) {
      syncedFor.current = user.id
      if (saved === current) return
      if (saved === 'en' && current !== 'en') mutate({ preferred_language: current as LanguageCode })
      else if (SUPPORTED.has(saved)) setLanguage(saved as LanguageCode)
      return
    }
    if (saved !== current) mutate({ preferred_language: current as LanguageCode })
  }, [status, user, saved, current, mutate])

  useEffect(() => {
    if (status !== 'authenticated') syncedFor.current = null
  }, [status])

  return null
}
