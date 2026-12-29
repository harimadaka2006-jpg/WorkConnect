import { useTranslation } from 'react-i18next'
import { Card, PageHeader } from '../../components/ui/Feedback'
import { CONTACT_EMAIL } from './notice'

const SECTIONS = ['saved', 'use', 'see', 'training', 'choices'] as const

/** The privacy notice. Public, so people can read it before joining. */
export function PrivacyPage() {
  const { t } = useTranslation()
  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title={t('privacy.title')} />
      {SECTIONS.map(id => (
        <Card key={id} className="space-y-2">
          <h2 className="text-lg font-bold">{t(`privacy.${id}.title`)}</h2>
          <ul className="list-disc space-y-1.5 pl-5">
            {(t(`privacy.${id}.points`, { returnObjects: true }) as string[]).map(point => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </Card>
      ))}
      {CONTACT_EMAIL && (
        <p>
          {t('privacy.contact')}{' '}
          <a href={`mailto:${CONTACT_EMAIL}`} className="font-semibold text-brand underline">
            {CONTACT_EMAIL}
          </a>
        </p>
      )}
      <p className="text-sm text-ink-muted">{t('privacy.updated')}</p>
    </div>
  )
}
