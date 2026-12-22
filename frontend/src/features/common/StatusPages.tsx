import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { EmptyState } from '../../components/ui/Feedback'

export function NotFoundPage() {
  const { t } = useTranslation()
  return (
    <EmptyState title={t('errors.pageNotFound')}>
      <Link to="/" className="font-semibold text-brand underline">
        {t('errors.goHome')}
      </Link>
    </EmptyState>
  )
}
