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
  if (notice !== 'signedOutLocally' && notice !== 'passwordChanged') return null
  return (
    <div className="mx-auto mb-4 max-w-md">
      <Alert tone={notice === 'passwordChanged' ? 'info' : 'warning'}>{t(`auth.${notice}`)}</Alert>
    </div>
  )
}

export function RouteFallback() {
  return <div className="h-40" aria-busy />
}
