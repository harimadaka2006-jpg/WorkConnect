import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Mic, RefreshCw, Search, Sparkles } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useJobList, useRecommendations } from '../jobs/queries'
import { JobCard, JobGrid, JobGridSkeleton } from '../jobs/JobCard'
import { CategoryChips } from '../jobs/CategoryChips'
import { isCatalogTooLarge } from '../jobs/aiErrors'
import { Alert, EmptyState } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import type { RankedJob } from '../../types/contracts'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { CompletenessCard } from '../account/CompletenessCard'
import { NewYearBanner } from '../celebration/NewYearBanner'
import { TrainingConsentCard } from '../privacy/TrainingConsent'

function QuickSearch() {
  const { t } = useTranslation()
  const { status } = useSession()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  function submit(event: FormEvent) {
    event.preventDefault()
    const q = query.trim()
    if (!q) return
    const mode = status === 'authenticated' ? 'ai' : 'browse'
    navigate(`/search?mode=${mode}&q=${encodeURIComponent(q)}`)
  }
  return (
    <form role="search" onSubmit={submit} className="flex gap-2">
      <label htmlFor="home-search" className="sr-only">
        {t('search.queryLabel')}
      </label>
      <input
        id="home-search"
        value={query}
        onChange={e => setQuery(e.target.value)}
        maxLength={500}
        placeholder={t('search.queryPlaceholder')}
        className="min-h-12 min-w-0 flex-1 rounded-xl border border-line bg-surface-raised px-4 text-base"
      />
      <Button type="submit" size="lg" aria-label={t('search.submit')}>
        <Search aria-hidden className="size-5" />
        <span className="hidden sm:inline">{t('search.submit')}</span>
      </Button>
      <Button
        size="lg"
        variant="secondary"
        aria-label={t('voice.title')}
        title={status === 'authenticated' ? t('voice.title') : t('voice.signIn')}
        onClick={() => navigate(status === 'authenticated' ? '/voice' : '/login', status === 'authenticated' ? undefined : { state: { from: '/voice' } })}
      >
        <Mic aria-hidden className="size-5" />
      </Button>
    </form>
  )
}

function Recommendations() {
  const { t } = useTranslation()
  const [nonce, setNonce] = useState(0)
  const [dismissed, setDismissed] = useState<Set<number>>(() => new Set())
  const recs = useRecommendations({ top_k: 9 }, nonce)
  const items = recs.data?.items.filter(item => !dismissed.has(item.job.id)) ?? []
  // Only an explicit false is unrelated: new accounts have no marks at all.
  const recommended = items.filter(item => item.related !== false)
  const others = items.filter(item => item.related === false)
  const grid = (list: RankedJob[]) => (
    <JobGrid>
      {list.map(item => (
        <JobCard
          key={item.job.id}
          job={item.job}
          distanceKm={item.distance_km}
          source="recommendation"
          listId={recs.data?.shown_list_id}
          onDismiss={() => setDismissed(prev => new Set(prev).add(item.job.id))}
        />
      ))}
    </JobGrid>
  )
  return (
    <>
      <section aria-labelledby="recs-title" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 id="recs-title" className="flex items-center gap-2 text-xl font-bold">
              <Sparkles aria-hidden className="size-5 text-brand" />
              {t('home.recommendedTitle')}
            </h2>
            <p className="text-sm text-ink-muted">{t('home.recommendedHint')}</p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => setNonce(n => n + 1)} loading={recs.isFetching} disabled={recs.isFetching}>
            <RefreshCw aria-hidden className="size-4" />
            {t('home.refresh')}
          </Button>
        </div>
        {recs.isPending && <JobGridSkeleton />}
        {recs.isError && (
          <Alert tone="warning">
            {isCatalogTooLarge(recs.error) ? t('home.catalogTooLarge') : recs.error && apiErrorMessage(recs.error, t)}{' '}
            {!isCatalogTooLarge(recs.error) && t('home.aiUnavailable')}
          </Alert>
        )}
        {recs.data && (
          <>
            {recs.data.unindexed_candidates > 0 && <Alert tone="info">{t('home.notIndexed')}</Alert>}
            {recommended.length ? grid(recommended) : <EmptyState title={t(others.length ? 'home.noMatches' : 'home.emptyRecommendations')} />}
          </>
        )}
      </section>
      {others.length > 0 && (
        <section aria-labelledby="others-title" className="space-y-3">
          <div>
            <h2 id="others-title" className="text-xl font-bold">
              {t('home.otherTitle')}
            </h2>
            <p className="text-sm text-ink-muted">{t('home.otherHint')}</p>
          </div>
          {grid(others)}
        </section>
      )}
    </>
  )
}

function LatestJobs() {
  const { t } = useTranslation()
  const latest = useJobList({ sort_by: 'newest', page: 1, page_size: 6 })
  return (
    <section aria-labelledby="latest-title" className="space-y-3">
      <div className="flex items-end justify-between gap-2">
        <h2 id="latest-title" className="text-xl font-bold">
          {t('home.latestTitle')}
        </h2>
        <Link to="/search?mode=browse" className="text-sm font-semibold text-brand underline">
          {t('home.seeAll')}
        </Link>
      </div>
      {latest.isPending && <JobGridSkeleton />}
      {latest.isError && (
        <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void latest.refetch()}>{t('auth.retry')}</Button>}>
          {apiErrorMessage(latest.error, t)}
        </Alert>
      )}
      {latest.data &&
        (latest.data.items.length ? (
          <JobGrid>
            {latest.data.items.map(job => (
              <JobCard key={job.id} job={job} source="feed" />
            ))}
          </JobGrid>
        ) : (
          <EmptyState title={t('home.emptyCatalog')} />
        ))}
    </section>
  )
}

export function HomePage() {
  const { t } = useTranslation()
  const { status, user } = useSession()
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice
  return (
    <div className="space-y-8">
      <NewYearBanner />
      <section className="space-y-4 rounded-3xl bg-brand px-5 py-7 text-on-brand sm:px-8">
        <h1 className="text-2xl font-extrabold sm:text-3xl">
          {status === 'authenticated' && user ? t('home.greeting', { name: user.full_name }) : t('home.greetingAnonymous')}
        </h1>
        <p className="opacity-90">{t('app.tagline')}</p>
        <div className="rounded-2xl bg-surface-raised p-2 text-ink">
          <QuickSearch />
        </div>
      </section>
      {notice === 'forbidden' && <Alert tone="warning">{t('errors.forbidden')}</Alert>}
      {status === 'authenticated' && <CompletenessCard compact />}
      <TrainingConsentCard />
      {status === 'authenticated' ? (
        <Recommendations />
      ) : (
        <Alert tone="info" action={<Link to="/login" className="font-semibold text-brand underline">{t('auth.signIn')}</Link>}>
          {t('home.signInForRecommendations')}
        </Alert>
      )}
      <section aria-labelledby="cat-title" className="space-y-3">
        <h2 id="cat-title" className="text-xl font-bold">
          {t('home.categoriesTitle')}
        </h2>
        <CategoryChips />
      </section>
      <LatestJobs />
    </div>
  )
}
