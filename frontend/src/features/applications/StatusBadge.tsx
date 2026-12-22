import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/ui/Feedback'
import type { ApplicationStatus } from '../../services/api/endpoints'

const TONE = { pending: 'neutral', shortlisted: 'brand', accepted: 'success', rejected: 'danger', withdrawn: 'neutral' } as const

export function ApplicationStatusBadge({ status }: { status: ApplicationStatus }) {
  const { t } = useTranslation()
  return <Badge tone={TONE[status]}>{t(`applications.status.${status}`)}</Badge>
}
