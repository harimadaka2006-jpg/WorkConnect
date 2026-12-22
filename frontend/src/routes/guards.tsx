import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useSession } from '../features/auth/SessionProvider'
import { Alert, Spinner } from '../components/ui/Feedback'
import { Button } from '../components/ui/Button'
import { apiErrorMessage } from '../lib/apiErrorMessage'

/** Shown while a stored session is being restored after a reload. */
export function SessionGate({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const { status, restoreError, retryRestore, logout } = useSession()
  if (status !== 'restoring') return <>{children}</>
  if (restoreError) {
    return (
      <div className="mx-auto max-w-md p-6">
        <Alert
          tone="warning"
          action={
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={retryRestore}>
                {t('auth.retry')}
              </Button>
              <Button size="sm" variant="secondary" onClick={() => void logout()}>
                {t('auth.continueSignedOut')}
              </Button>
            </div>
          }
        >
          <p className="font-semibold">{t('auth.restoreFailed')}</p>
          <p>{apiErrorMessage(restoreError, t)}</p>
        </Alert>
      </div>
    )
  }
  return (
    <div className="mx-auto max-w-md p-6">
      <Spinner label={t('auth.restoring')} />
    </div>
  )
}

/**
 * Frontend route guards are for usability only. The backend enforces every
 * permission; these just avoid showing screens that would fail.
 */
export function RequireAuth() {
  const { status } = useSession()
  const location = useLocation()
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  return <Outlet />
}

export function RequireAdmin() {
  const { status, user } = useSession()
  const location = useLocation()
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (!user?.is_admin) return <Navigate to="/" replace state={{ notice: 'forbidden' }} />
  return <Outlet />
}

export function RedirectIfAuthenticated() {
  const { status } = useSession()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from
  const target = from && from.startsWith('/') && !from.startsWith('//') ? from : '/'
  if (status === 'authenticated') {
    // A brand-new account goes through the short setup first.
    if (location.pathname === '/register') return <Navigate to="/welcome" replace state={{ from: target }} />
    return <Navigate to={target} replace />
  }
  return <Outlet />
}
