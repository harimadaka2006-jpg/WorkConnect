import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Clock, MapPin, Navigation, Users } from 'lucide-react'
import type { ReactNode } from 'react'
import type { JobPublicResponse } from '../../types/contracts'
import { experienceYears, formatMoney } from '../../lib/format'
import { categoryLabel } from './categoryLabel'
import { jobPlace } from './jobPlace'
import { shownList } from '../../services/api/endpoints'
import { DismissButton, SaveButton } from './JobActions'
import { useTrack, type InteractionSource } from '../engagement/queries'

const PERIOD_KEY = { hourly: 'job.perHourly', daily: 'job.perDaily', monthly: 'job.perMonthly' } as const

export function JobWage({ job }: { job: Pick<JobPublicResponse, 'wage_amount' | 'currency' | 'wage_type'> }) {
  const { t, i18n } = useTranslation()
  return (
    <p className="text-lg font-bold text-brand">
      {formatMoney(job.wage_amount, job.currency, i18n.resolvedLanguage ?? 'en')}{' '}
      <span className="text-sm font-medium text-ink-muted">{t(PERIOD_KEY[job.wage_type])}</span>
    </p>
  )
}


/**
 * Job summary card. Shows backend facts only: no invented distances, trust
 * badges or "% match" numbers. Distance appears only when the AI service
 * computed one from real coordinates.
 */
export function JobCard({
  job,
  distanceKm,
  source = 'search',
  listId,
  onDismiss,
}: {
  job: JobPublicResponse
  distanceKm?: number | null
  /** Where the card is shown; sent with click/dismiss signals. */
  source?: InteractionSource
  /** The saved list this card belongs to, when the user allowed saving. */
  listId?: number | null
  /** When set, a "not interested" control is shown (recommendations, AI results). */
  onDismiss?: () => void
}) {
  const { t } = useTranslation()
  const track = useTrack()
  const years = experienceYears(job.experience_required)
  return (
    <article className="flex h-full flex-col gap-2 rounded-2xl border border-line bg-surface-raised p-4" data-testid="job-card">
      <div className="flex min-h-7 items-start justify-between gap-2">
        {job.category ? (
          <span className="w-fit rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-semibold text-brand-strong">
            {categoryLabel(t, job.category)}
          </span>
        ) : (
          <span />
        )}
        <div className="-mr-1 -mt-1 flex items-center gap-1">
          {onDismiss && <DismissButton jobId={job.id} listId={listId} source={source} onDismissed={onDismiss} />}
          <SaveButton jobId={job.id} listId={listId} employerId={job.employer_id} compact />
        </div>
      </div>
      <h3 className="text-lg font-bold leading-snug">
        <Link
          to={`/jobs/${job.id}`}
          state={{ source, listId }}
          onClick={() => track({ interaction_type: 'click', job_id: job.id, source, ...shownList(listId) }, job.employer_id)}
          className="hover:underline focus-visible:underline"
        >
          {job.title}
        </Link>
      </h3>
      <JobWage job={job} />
      <ul className="mt-auto space-y-1 text-sm text-ink-muted">
        <li className="flex items-center gap-2">
          <MapPin aria-hidden className="size-4 shrink-0" />
          <span className="truncate">{jobPlace(job)}</span>
        </li>
        <li className="flex items-center gap-2">
          <Users aria-hidden className="size-4 shrink-0" />
          {t('job.workersRequired', { count: job.workers_required })}
        </li>
        <li className="flex items-center gap-2">
          <Clock aria-hidden className="size-4 shrink-0" />
          {years ? t('job.experience', { years }) : t('job.noExperience')}
        </li>
        {distanceKm != null && (
          <li className="flex items-center gap-2">
            <Navigation aria-hidden className="size-4 shrink-0" />
            {t('job.distance', { km: distanceKm.toFixed(1) })}
          </li>
        )}
      </ul>
    </article>
  )
}

export function JobGrid({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">{children}</div>
}

export function JobGridSkeleton({ count = 3 }: { count?: number }) {
  return (
    <JobGrid>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="h-48 animate-pulse rounded-2xl border border-line bg-surface-sunken" aria-hidden />
      ))}
    </JobGrid>
  )
}
