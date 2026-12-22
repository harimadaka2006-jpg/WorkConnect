import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useProfile } from '../account/queries'
import { SkillsEditor } from '../account/SkillsEditor'
import { ProfileForm } from '../account/ProfileForm'
import { LANGUAGES, setLanguage } from '../../i18n'
import { Alert, Card, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { cn } from '../../lib/cn'

const STEPS = 3

/** Short first-run setup: language, skills, location. Every step can be skipped. */
export function WelcomePage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useSession()
  const profile = useProfile()
  const [step, setStep] = useState(1)
  const from = (location.state as { from?: string } | null)?.from
  const finish = () => navigate(from && from.startsWith('/') && !from.startsWith('//') ? from : '/', { replace: true })
  const next = () => (step < STEPS ? setStep(step + 1) : finish())

  return (
    <div className="mx-auto max-w-xl space-y-5">
      <div className="space-y-1">
        <p className="text-sm font-semibold text-brand">{t('onboarding.step', { step, total: STEPS })}</p>
        <div className="flex gap-1" aria-hidden>
          {Array.from({ length: STEPS }, (_, i) => (
            <span key={i} className={cn('h-1.5 flex-1 rounded-full', i < step ? 'bg-brand' : 'bg-surface-sunken')} />
          ))}
        </div>
      </div>

      {step === 1 && (
        <Card className="space-y-4">
          <h1 className="text-2xl font-bold">{t('onboarding.languageTitle')}</h1>
          <p className="text-ink-muted">మీ భాష · अपनी भाषा</p>
          <div role="group" aria-label={t('nav.language')} className="grid gap-2">
            {LANGUAGES.map(l => {
              const active = (i18n.resolvedLanguage ?? 'en') === l.code
              return (
                <button
                  key={l.code}
                  type="button"
                  aria-pressed={active}
                  lang={l.code}
                  onClick={() => setLanguage(l.code)}
                  className={cn(
                    'flex min-h-14 items-center justify-between rounded-xl border px-4 text-lg font-semibold',
                    active ? 'border-brand bg-brand-soft text-brand-strong' : 'border-line hover:bg-surface-sunken',
                  )}
                >
                  {l.label}
                  {active && <Check aria-hidden className="size-5" />}
                </button>
              )
            })}
          </div>
          <p className="text-sm text-ink-muted">{t('profile.languageHelp')}</p>
        </Card>
      )}

      {step === 2 && (
        <Card className="space-y-4">
          <h1 className="text-2xl font-bold">{t('onboarding.skillsTitle')}</h1>
          <p className="text-sm text-ink-muted">{t('skills.why')}</p>
          <SkillsEditor />
        </Card>
      )}

      {step === 3 && (
        <Card className="space-y-4">
          <h1 className="text-2xl font-bold">{t('onboarding.locationTitle')}</h1>
          <p className="text-sm text-ink-muted">{t('onboarding.locationHint')}</p>
          {profile.isPending && <Skeleton className="h-64 w-full" />}
          {profile.isError && <Alert tone="danger">{apiErrorMessage(profile.error, t)}</Alert>}
          {user && profile.data && <ProfileForm user={user} profile={profile.data} compact submitLabel={t('onboarding.saveAndFinish')} onSaved={finish} />}
        </Card>
      )}

      <div className="flex flex-wrap justify-between gap-2">
        <Button variant="ghost" onClick={() => (step > 1 ? setStep(step - 1) : finish())}>
          {step > 1 ? t('onboarding.back') : t('onboarding.skipAll')}
        </Button>
        <Button variant={step === STEPS ? 'secondary' : 'primary'} onClick={next}>
          {step === STEPS ? t('onboarding.skip') : t('onboarding.continue')}
        </Button>
      </div>
    </div>
  )
}
