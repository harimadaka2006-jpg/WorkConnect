import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useCompleteness } from './queries'
import { Card } from '../../components/ui/Feedback'

/** Profile completeness from the backend; compact mode hides itself once complete. */
export function CompletenessCard({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation()
  const completeness = useCompleteness()
  if (!completeness.data || (compact && completeness.data.is_complete)) return null
  const { completeness_percentage: pct, missing_fields: missing, is_complete: done } = completeness.data
  return (
    <Card className="space-y-2" data-testid="completeness">
      <div className="flex items-center justify-between gap-3">
        <p className="font-bold">{t('profile.completeness', { pct })}</p>
        {!done && (
          <Link to="/profile/edit" className="text-sm font-semibold text-brand underline">
            {t('profile.finish')}
          </Link>
        )}
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-surface-sunken"
        role="progressbar"
        aria-label={t('profile.completenessLabel')}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
      >
        <div className="h-full rounded-full bg-brand" style={{ width: `${pct}%` }} />
      </div>
      {!done && missing.length > 0 && (
        <p className="text-sm text-ink-muted">
          {t('profile.missing')} {missing.map(field => t(`profile.fields.${field}`, { defaultValue: field })).join(', ')}
        </p>
      )}
    </Card>
  )
}
