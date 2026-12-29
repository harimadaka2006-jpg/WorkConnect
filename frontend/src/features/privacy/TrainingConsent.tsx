import { useTranslation } from 'react-i18next'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { privacyApi } from '../../services/api/endpoints'
import { toApiError } from '../../services/api/errors'
import type { TrainingConsentResponse } from '../../types/contracts'
import { useSession } from '../auth/SessionProvider'
import { Alert, Card } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { PrivacyLink } from './PrivacyLink'
import { NOTICE_VERSION } from './notice'

function useTrainingConsent() {
  const { status, user } = useSession()
  const queryClient = useQueryClient()
  const { t, i18n } = useTranslation()
  const queryKey = ['privacy', 'training-consent', user?.id]
  const consent = useQuery({
    queryKey,
    queryFn: ({ signal }) => privacyApi.trainingConsent(signal),
    enabled: status === 'authenticated',
  })
  const answer = useMutation({
    mutationFn: (allowed: boolean) =>
      privacyApi.setTrainingConsent({
        allowed,
        notice_version: NOTICE_VERSION,
        language: (i18n.resolvedLanguage ?? 'en') as 'en' | 'te' | 'hi',
      }),
    onSuccess: saved => {
      queryClient.setQueryData<TrainingConsentResponse>(queryKey, saved)
      // Remembered results belong to the old choice; the next search asks again.
      queryClient.removeQueries({ queryKey: ['ai', 'search'], type: 'inactive' })
      queryClient.removeQueries({ queryKey: ['jobs', 'list'], type: 'inactive' })
    },
  })
  const error = answer.error
    ? toApiError(answer.error).status === 409
      ? t('privacy.ask.outdated')
      : apiErrorMessage(answer.error, t)
    : null
  return { consent: consent.data, answer, error }
}

function Question({ answer, error }: Pick<ReturnType<typeof useTrainingConsent>, 'answer' | 'error'>) {
  const { t } = useTranslation()
  return (
    <>
      <p>{t('privacy.ask.body')}</p>
      <p className="text-sm text-ink-muted">
        {t('privacy.ask.age')} <PrivacyLink />
      </p>
      {error && <Alert tone="danger">{error}</Alert>}
      {/* The same look for both, so neither answer is pushed. */}
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate(true)}>
          {t('privacy.ask.yes')}
        </Button>
        <Button variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate(false)}>
          {t('privacy.ask.no')}
        </Button>
      </div>
    </>
  )
}

/** Asked once on Home. Nothing is kept until the person says yes. */
export function TrainingConsentCard() {
  const { t } = useTranslation()
  const { consent, answer, error } = useTrainingConsent()
  if (!consent || consent.answered) return null
  return (
    <Card className="space-y-3" data-testid="training-consent">
      <h2 className="text-lg font-bold">{t('privacy.ask.title')}</h2>
      <Question answer={answer} error={error} />
    </Card>
  )
}

/** The same choice in Settings, where it can be changed at any time. */
export function TrainingConsentSettings() {
  const { t } = useTranslation()
  const { consent, answer, error } = useTrainingConsent()
  if (!consent) return null
  return (
    <Card className="space-y-3" data-testid="training-consent">
      <h2 className="text-lg font-bold">{t('privacy.ask.title')}</h2>
      {consent.answered && <p className="font-semibold">{t(consent.allowed ? 'privacy.ask.on' : 'privacy.ask.off')}</p>}
      {consent.allowed ? (
        <>
          {error && <Alert tone="danger">{error}</Alert>}
          <Button variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate(false)}>
            {t('privacy.ask.turnOff')}
          </Button>
          <p className="text-sm text-ink-muted">
            <PrivacyLink />
          </p>
        </>
      ) : (
        <Question answer={answer} error={error} />
      )}
    </Card>
  )
}
