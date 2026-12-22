import { Outlet, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { SessionGate } from '../routes/guards'
import { Alert } from '../components/ui/Feedback'

export function Root() {
  return (
    <SessionGate>
      <Outlet />
    </SessionGate>
  )
}

export function LoginNotice() {
  const { t } = useTranslation()
  const notice = (useLocation().state as { notice?: string } | null)?.notice
  return notice === 'signedOutLocally' ? (
    <div className="mx-auto mb-4 max-w-md">
      <Alert tone="warning">{t('auth.signedOutLocally')}</Alert>
    </div>
  ) : null
}

export function RouteFallback() {
  return <div className="h-40" aria-busy />
}
