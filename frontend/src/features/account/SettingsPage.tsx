import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { LogOut } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { Alert, Card } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { LanguageSelect, ThemeChooser } from '../../components/layout/Preferences'
import { TrainingConsentSettings } from '../privacy/TrainingConsent'
import { EmailStatus } from './EmailVerificationBanner'
import { apiErrorMessage } from '../../lib/apiErrorMessage'

/** Preferences (language, theme) and sessions. */
export function SettingsPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { user, logout, logoutAll } = useSession()
  const [confirmAll, setConfirmAll] = useState(false)
  const [busy, setBusy] = useState<'one' | 'all' | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function signOut() {
    setBusy('one')
    const { serverConfirmed } = await logout()
    navigate('/login', { replace: true, state: serverConfirmed ? undefined : { notice: 'signedOutLocally' } })
  }

  async function signOutEverywhere() {
    setBusy('all')
    setError(null)
    try {
      await logoutAll()
      navigate('/login', { replace: true })
    } catch (e) {
      setError(apiErrorMessage(e, t))
      setBusy(null)
      setConfirmAll(false)
    }
  }

  return (
    <div className="max-w-2xl space-y-5">
      <h1 className="text-2xl font-bold">{t('nav.settings')}</h1>
      <Card className="space-y-1">
        <h2 className="text-lg font-bold">{t('profile.account')}</h2>
        <p className="font-semibold" data-testid="settings-name">{user?.full_name}</p>
        <p className="text-ink-muted">{user?.email}</p>
        <EmailStatus />
        {user?.phone && <p className="text-ink-muted">{user.phone}</p>}
      </Card>
      <Card className="space-y-4">
        <h2 className="text-lg font-bold">{t('profile.preferences')}</h2>
        <div className="space-y-1">
          <LanguageSelect />
          <p className="text-sm text-ink-muted">{t('profile.languageHelp')}</p>
        </div>
        <ThemeChooser />
      </Card>
      <TrainingConsentSettings />
      <Card className="space-y-3">
        <h2 className="text-lg font-bold">{t('profile.sessions')}</h2>
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => void signOut()} loading={busy === 'one'} disabled={busy !== null}>
            <LogOut aria-hidden className="size-4" />
            {t('profile.signOutHere')}
          </Button>
          <Button variant="danger" onClick={() => setConfirmAll(true)} disabled={busy !== null}>
            {t('profile.signOutAll')}
          </Button>
        </div>
        <p className="text-sm text-ink-muted">{t('profile.signOutAllHelp')}</p>
      </Card>
      <ConfirmDialog
        open={confirmAll}
        title={t('profile.signOutAllConfirm')}
        confirmLabel={t('profile.confirm')}
        cancelLabel={t('common.cancel')}
        busy={busy === 'all'}
        onConfirm={() => void signOutEverywhere()}
        onCancel={() => setConfirmAll(false)}
      >
        {t('profile.signOutAllHelp')}
      </ConfirmDialog>
    </div>
  )
}
