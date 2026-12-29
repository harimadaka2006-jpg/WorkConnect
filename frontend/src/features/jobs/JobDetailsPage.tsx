import { useEffect } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ArrowLeft, Clock, Languages, MapPin, Users } from 'lucide-react'
import { useJob } from './queries'
import { JobWage } from './JobCard'
import { jobPlace } from './jobPlace'
import { categoryLabel } from './categoryLabel'
import { Alert, Card, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { experienceYears, formatDate } from '../../lib/format'
import { shownList } from '../../services/api/endpoints'
import { toApiError } from '../../services/api/errors'
import { SaveButton } from './JobActions'
import { ApplyPanel } from '../applications/ApplyPanel'
import { useMyApplicationForJob } from '../applications/queries'
import { useSession } from '../auth/SessionProvider'
import { useTrack, type InteractionSource } from '../engagement/queries'

const LANGUAGE_NAMES: Record<string, string> = { en: 'English', te: 'తెలుగు', hi: 'हिन्दी' }

const SOURCES: ReadonlySet<string> = new Set(['feed', 'search', 'voice_search', 'recommendation', 'saved_jobs', 'job_details'])

/** Records one "view" per visit, tagged with where the user came from. */
function useViewSignal(jobId: number, employerId: number | undefined, listId: number | undefined) {
  const track = useTrack()
  const location = useLocation()
  const from = (location.state as { source?: string } | null)?.source
  const source = (from && SOURCES.has(from) ? from : 'job_details') as InteractionSource
  useEffect(() => {
    if (employerId === undefined) return
    const started = Date.now()
    return () => {
      // Sent when leaving the page so the backend gets the real time spent.
      // Sub-second visits (including React's dev double-mount) are not real views.
      const seconds = Math.min(86_400, Math.round((Date.now() - started) / 1000))
      if (seconds < 1) return
      track({ interaction_type: 'view', job_id: jobId, source, duration_seconds: seconds, ...shownList(listId) }, employerId)
    }
  }, [jobId, employerId, listId, source, track])
}

export function JobDetailsPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { jobId } = useParams()
  const id = Number(jobId)
  const job = useJob(id)
  const lang = i18n.resolvedLanguage ?? 'en'
  // A job that left the public listing stays readable for people who applied to it.
  const { status: session } = useSession()
  const notPublic = job.isError && toApiError(job.error).kind === 'not_found'
  const lookUpMine = notPublic && session !== 'anonymous'
  const mine = useMyApplicationForJob(id, notPublic)
  const applied = notPublic ? mine.data : null
  const listId = (useLocation().state as { listId?: number } | null)?.listId
  useViewSignal(id, notPublic ? undefined : job.data?.employer_id, listId)

  const back = (
    <Button variant="ghost" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/search'))}>
      <ArrowLeft aria-hidden className="size-4" />
      {t('job.back')}
    </Button>
  )

  if (!Number.isInteger(id) || id <= 0 || (notPublic && !applied?.job && !(lookUpMine && (mine.isPending || mine.isError)))) {
    return (
      <div className="space-y-4">
        {back}
        <Alert tone="warning">{t('job.unavailable')}</Alert>
      </div>
    )
  }
  if (job.isPending || (lookUpMine && mine.isPending)) {
    return (
      <div className="space-y-4" aria-busy>
        {back}
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }
  const failed = notPublic ? mine : job
  if (failed.isError) {
    return (
      <div className="space-y-4">
        {back}
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void failed.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(failed.error, t)}
        </Alert>
      </div>
    )
  }
  const data = applied?.job ?? job.data
  if (!data) return null
  const years = experienceYears(data.experience_required)
  const posted = formatDate(data.published_at ?? data.created_at, lang)
  const expires = formatDate(data.expires_at, lang)
  return (
    <div className="space-y-4">
      {back}
      <Card as="article" className="space-y-5">
        <header className="space-y-2">
          {data.category && (
            <span className="inline-block rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-semibold text-brand-strong">
              {categoryLabel(t, data.category)}
              {data.subcategory ? ` · ${data.subcategory}` : ''}
            </span>
          )}
          <div className="flex items-start justify-between gap-3">
            <h1 className="text-2xl font-bold">{data.title}</h1>
            {!applied && <SaveButton jobId={data.id} employerId={data.employer_id} exact listId={listId} />}
          </div>
          {applied && applied.job_state !== 'open' && <p className="font-medium">{t(`myWork.jobState.${applied.job_state}`)}</p>}
          <JobWage job={data} />
        </header>
        <ul className="grid gap-2 text-sm sm:grid-cols-2">
          <li className="flex items-center gap-2"><MapPin aria-hidden className="size-4 text-brand" />{jobPlace(data)}{data.country ? `, ${data.country}` : ''}</li>
          <li className="flex items-center gap-2"><Users aria-hidden className="size-4 text-brand" />{t('job.workersRequired', { count: data.workers_required })}</li>
          <li className="flex items-center gap-2"><Clock aria-hidden className="size-4 text-brand" />{years ? t('job.experience', { years }) : t('job.noExperience')}</li>
          {data.language && <li className="flex items-center gap-2"><Languages aria-hidden className="size-4 text-brand" />{t('job.language')}: {LANGUAGE_NAMES[data.language] ?? data.language}</li>}
        </ul>
        <section>
          <h2 className="mb-1 font-bold">{t('job.description')}</h2>
          <p className="whitespace-pre-line" lang={data.language ?? undefined}>{data.description}</p>
        </section>
        {data.required_skills && (
          <section>
            <h2 className="mb-1 font-bold">{t('job.skills')}</h2>
            <p>{data.required_skills}</p>
          </section>
        )}
        <p className="text-sm text-ink-muted">
          {posted && t('job.posted', { date: posted })}
          {posted && expires && !applied && ' · '}
          {expires && !applied && t('job.expires', { date: expires })}
        </p>
        <ApplyPanel job={data} listId={listId} />
      </Card>
    </div>
  )
}
