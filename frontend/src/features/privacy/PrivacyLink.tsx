import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

export function PrivacyLink() {
  const { t } = useTranslation()
  return (
    <Link to="/privacy" className="font-semibold text-brand underline">
      {t('privacy.link')}
    </Link>
  )
}
