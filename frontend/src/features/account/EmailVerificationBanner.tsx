import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSession } from '../auth/SessionProvider'
import { useEmailVerification } from './queries'
import { Alert, Badge } from '../../components/ui/Feedback'

/** Shown on every page while the account cannot apply or post yet. */
export function EmailVerificationBanner() {
  const { t } = useTranslation()
  const { user } = useSession()
  const { pathname } = useLocation()
  const { data } = useEmailVerification()
  if (!user || user.is_email_verified || !data?.required || pathname === '/verify-email') return null
  return (
    <Alert tone="warning" className="mb-4">
      <span>{t('verifyEmail.banner')}</span>{' '}
      <Link to="/verify-email" className="font-semibold underline">
        {t('verifyEmail.open')}
      </Link>
    </Alert>
  )
}

/** Whether the email is confirmed, for the settings page. */
export function EmailStatus() {
  const { t } = useTranslation()
  const { user } = useSession()
  const { data } = useEmailVerification()
  if (!user || user.is_email_verified || !data?.available) return null
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm">
      <Badge tone="warning">{t('verifyEmail.notConfirmed')}</Badge>
      <Link to="/verify-email" className="font-semibold text-brand underline">
        {t('verifyEmail.open')}
      </Link>
    </p>
  )
}
