import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/ui/Feedback'
import type { JobStatus, ModerationStatus } from '../../services/api/endpoints'

const JOB_TONE = { draft: 'neutral', open: 'success', closed: 'neutral', cancelled: 'danger', filled: 'brand' } as const
const MOD_TONE = { pending: 'neutral', approved: 'brand', flagged: 'warning', rejected: 'danger' } as const

export function JobStatusBadge({ status }: { status: JobStatus }) {
  const { t } = useTranslation()
  return <Badge tone={JOB_TONE[status]}>{t(`postings.status.${status}`)}</Badge>
}

export function ModerationBadge({ status }: { status: ModerationStatus }) {
  const { t } = useTranslation()
  return <Badge tone={MOD_TONE[status]}>{t(`postings.moderation.${status}`)}</Badge>
}
