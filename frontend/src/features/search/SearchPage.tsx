import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { List, LocateFixed, Mic, RotateCcw, Search, SlidersHorizontal, Sparkles } from 'lucide-react'
import { useSession } from '../auth/SessionProvider'
import { useAiSearch, useCategories, useJobList } from '../jobs/queries'
import { JobCard, JobGrid, JobGridSkeleton } from '../jobs/JobCard'
import { categoryLabel } from '../jobs/categoryLabel'
import { isCatalogTooLarge } from '../jobs/aiErrors'
import { Alert, EmptyState } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { SelectField, TextField } from '../../components/ui/Field'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { cn } from '../../lib/cn'
import { currentPosition, type GeoFailure } from '../../lib/geo'
import { StateField } from '../common/StateField'
import { useTrack } from '../engagement/queries'
import {
  BROWSE_PAGE_SIZE,
  RADIUS_OPTIONS,
  hasNearMe,
  readSearchState,
  toAiRequest,
  toBrowseParams,
  writeSearchState,
  type SearchMode,
  type SearchState,
} from './searchParams'

function ModeTabs({ mode, onChange, aiAllowed }: { mode: SearchMode; onChange: (m: SearchMode) => void; aiAllowed: boolean }) {
  const { t } = useTranslation()
  const tabs: Array<{ id: SearchMode; label: string; icon: typeof Sparkles }> = [
    { id: 'ai', label: t('search.aiTab'), icon: Sparkles },
    { id: 'browse', label: t('search.browseTab'), icon: List },
  ]
  return (
    <div role="tablist" aria-label={t('search.title')} className="inline-flex rounded-xl border border-line bg-surface-raised p-1">
      {tabs.map(tab => (
        <button
          key={tab.id}
          role="tab"
          type="button"
          aria-selected={mode === tab.id}
          disabled={tab.id === 'ai' && !aiAllowed}
          onClick={() => onChange(tab.id)}
          className={cn(
            'inline-flex min-h-10 items-center gap-2 rounded-lg px-4 text-sm font-semibold disabled:opacity-50',
            mode === tab.id ? 'bg-brand text-on-brand' : 'text-ink hover:bg-surface-sunken',
          )}
        >
          <tab.icon aria-hidden className="size-4" />
          {tab.label}
        </button>
      ))}
    </div>
  )
}

function Filters({ draft, setDraft, mode }: { draft: SearchState; setDraft: (s: SearchState) => void; mode: SearchMode }) {
  const { t } = useTranslation()
  const categories = useCategories()
  const update = (patch: Partial<SearchState>) => setDraft({ ...draft, ...patch })
  const wageSort = draft.sort === 'wage_high' || draft.sort === 'wage_low'
  return (
    <fieldset className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <legend className="sr-only">{t('search.filters')}</legend>
      <SelectField label={t('search.category')} value={draft.category} onChange={e => update({ category: e.target.value })}>
        <option value="">{t('search.allCategories')}</option>
        {categories.data?.map(name => (
          <option key={name} value={name}>
            {categoryLabel(t, name)}
          </option>
        ))}
      </SelectField>
      <TextField label={t('search.city')} value={draft.city} maxLength={100} onChange={e => update({ city: e.target.value })} autoComplete="address-level2" />
      <StateField anyLabel={t('search.any')} value={draft.state} currentValue={draft.state} onChange={e => update({ state: e.target.value })} />
      <SelectField
        label={t('search.wageType')}
        value={draft.wageType}
        onChange={e => {
          const wageType = e.target.value as SearchState['wageType']
          update({ wageType, minWage: wageType ? draft.minWage : '', sort: !wageType && wageSort ? 'newest' : draft.sort })
        }}
      >
        <option value="">{t('search.any')}</option>
        <option value="hourly">{t('job.perHourly')}</option>
        <option value="daily">{t('job.perDaily')}</option>
        <option value="monthly">{t('job.perMonthly')}</option>
      </SelectField>
      <TextField
        label={t('search.minWage')}
        type="number"
        inputMode="decimal"
        min={0}
        max={9999999999.99}
        step="0.01"
        value={draft.minWage}
        disabled={!draft.wageType}
        hint={!draft.wageType ? t('search.minWageNeedsType') : undefined}
        onChange={e => update({ minWage: e.target.value })}
      />
      {mode === 'ai' && <NearMe draft={draft} update={update} />}
      {mode === 'browse' && (
        <SelectField
          label={t('search.sort')}
          value={draft.sort}
          hint={!draft.wageType ? t('search.sortWageNeedsType') : undefined}
          onChange={e => update({ sort: e.target.value as SearchState['sort'] })}
        >
          <option value="newest">{t('search.sortNewest')}</option>
          <option value="oldest">{t('search.sortOldest')}</option>
          <option value="wage_high" disabled={!draft.wageType}>
            {t('search.sortWageHigh')}
          </option>
          <option value="wage_low" disabled={!draft.wageType}>
            {t('search.sortWageLow')}
          </option>
        </SelectField>
      )}
    </fieldset>
  )
}

function NearMe({ draft, update }: { draft: SearchState; update: (patch: Partial<SearchState>) => void }) {
  const { t } = useTranslation()
  const [locating, setLocating] = useState(false)
  const [failure, setFailure] = useState<GeoFailure | null>(null)
  const on = hasNearMe(draft)
  async function locate() {
    setFailure(null)
    setLocating(true)
    try {
      const pos = await currentPosition()
      update({ lat: String(pos.latitude), lon: String(pos.longitude) })
    } catch (reason) {
      setFailure(reason as GeoFailure)
    } finally {
      setLocating(false)
    }
  }
  return (
    <div className="flex flex-col gap-1.5 sm:col-span-2 lg:col-span-1">
      <span className="text-sm font-semibold">{t('search.nearMe')}</span>
      {on ? (
        <div className="flex gap-2">
          <select
            aria-label={t('search.radius')}
            value={draft.radius}
            onChange={e => update({ radius: e.target.value })}
            className="min-h-11 flex-1 rounded-xl border border-line bg-surface-raised px-3"
          >
            {RADIUS_OPTIONS.map(r => (
              <option key={r} value={r}>
                {t('search.withinKm', { km: r })}
              </option>
            ))}
          </select>
          <Button variant="ghost" onClick={() => update({ lat: '', lon: '' })}>
            {t('search.nearMeOff')}
          </Button>
        </div>
      ) : (
        <Button variant="secondary" onClick={() => void locate()} loading={locating}>
          <LocateFixed aria-hidden className="size-4" />
          {t('search.useLocation')}
        </Button>
      )}
      <p className="text-sm text-ink-muted">{failure ? t(`geo.${failure}`) : t('search.nearMeHint')}</p>
    </div>
  )
}

function AiResults({ state, onBrowseInstead }: { state: SearchState; onBrowseInstead: () => void }) {
  const { t } = useTranslation()
  const request = toAiRequest(state)
  const results = useAiSearch(request)
  const [dismissed, setDismissed] = useState<Set<number>>(() => new Set())
  if (!request) return <EmptyState icon={<Sparkles className="size-8" aria-hidden />} title={t('search.enterQuery')}>{t('search.aiHint')}</EmptyState>
  if (results.isPending) return <JobGridSkeleton count={6} />
  if (results.isError) {
    return (
      <Alert
        tone="warning"
        action={
          <Button size="sm" variant="secondary" onClick={onBrowseInstead}>
            {t('search.browseTab')}
          </Button>
        }
      >
        <p>{isCatalogTooLarge(results.error) ? t('home.catalogTooLarge') : apiErrorMessage(results.error, t)}</p>
        {!isCatalogTooLarge(results.error) && <p>{t('search.aiFallback')}</p>}
      </Alert>
    )
  }
  const data = results.data
  const items = data.items.filter(item => !dismissed.has(item.job.id))
  return (
    <div className="space-y-3">
      <p className="text-sm text-ink-muted" aria-live="polite">
        {t('search.aiResultsCount', { count: data.count })}
        {data.normalized_query && data.normalized_query !== request.query && <> · {t('search.searchedFor', { query: data.normalized_query })}</>}
      </p>
      {data.unindexed_candidates > 0 && <Alert tone="info">{t('home.notIndexed')}</Alert>}
      {items.length ? (
        <JobGrid>
          {items.map(item => (
            <JobCard
              key={item.job.id}
              job={item.job}
              distanceKm={item.distance_km}
              source="search"
              listId={data.shown_list_id}
              onDismiss={() => setDismissed(prev => new Set(prev).add(item.job.id))}
            />
          ))}
        </JobGrid>
      ) : (
        <EmptyState title={t('search.aiNoResults')} />
      )}
    </div>
  )
}

function BrowseResults({ state, onPage }: { state: SearchState; onPage: (page: number) => void }) {
  const { t } = useTranslation()
  const list = useJobList(toBrowseParams(state))
  if (list.isPending) return <JobGridSkeleton count={6} />
  if (list.isError) {
    return (
      <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={() => void list.refetch()}>{t('auth.retry')}</Button>}>
        {apiErrorMessage(list.error, t)}
      </Alert>
    )
  }
  const { items, total, page } = list.data
  const pages = Math.max(1, Math.ceil(total / BROWSE_PAGE_SIZE))
  return (
    <div className="space-y-4" aria-busy={list.isFetching}>
      <p className="text-sm text-ink-muted" aria-live="polite">
        {t('search.resultsCount', { count: total })}
      </p>
      {items.length ? (
        <JobGrid>
          {items.map(job => (
            <JobCard key={job.id} job={job} listId={list.data.shown_list_id} />
          ))}
        </JobGrid>
      ) : (
        <EmptyState title={t('search.noResults')} />
      )}
      {total > BROWSE_PAGE_SIZE && (
        <nav aria-label={t('search.pageOf', { page, pages })} className="flex items-center justify-center gap-3">
          <Button variant="secondary" disabled={page <= 1 || list.isFetching} onClick={() => onPage(page - 1)}>
            {t('search.previous')}
          </Button>
          <span className="text-sm">{t('search.pageOf', { page, pages })}</span>
          <Button variant="secondary" disabled={page >= pages || list.isFetching} onClick={() => onPage(page + 1)}>
            {t('search.next')}
          </Button>
        </nav>
      )}
    </div>
  )
}

function SearchForm({
  initial,
  signedIn,
  onApply,
}: {
  initial: SearchState
  signedIn: boolean
  onApply: (state: SearchState) => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  // Re-mounted (via key) whenever the URL changes, so the draft starts from it.
  const [draft, setDraft] = useState<SearchState>(initial)
  const activeFilters = [initial.city, initial.state, initial.category, initial.wageType, hasNearMe(initial) ? 'near' : ''].filter(Boolean).length
  function submit(event: FormEvent) {
    event.preventDefault()
    onApply({ ...draft, page: 1 })
  }
  return (
    <form role="search" noValidate onSubmit={submit} className="space-y-4 rounded-2xl border border-line bg-surface-raised p-4">
      <p className="text-sm text-ink-muted">{initial.mode === 'ai' ? t('search.aiHint') : t('search.browseHint')}</p>
      <div className="flex gap-2">
        <TextField
          containerClassName="flex-1"
          label={initial.mode === 'ai' ? t('search.queryLabel') : t('search.keywordLabel')}
          value={draft.q}
          maxLength={initial.mode === 'ai' ? 500 : 255}
          placeholder={t('search.queryPlaceholder')}
          onChange={e => setDraft({ ...draft, q: e.target.value })}
        />
        <Button
          variant="secondary"
          size="lg"
          className="mt-7"
          aria-label={t('voice.title')}
          title={signedIn ? t('voice.title') : t('voice.signIn')}
          onClick={() => navigate(signedIn ? '/voice' : '/login', signedIn ? undefined : { state: { from: '/voice' } })}
        >
          <Mic aria-hidden className="size-5" />
        </Button>
      </div>
      {/* Collapsed by default on every screen so results stay close on mobile. */}
      <details open={activeFilters > 0} className="group rounded-xl border border-line">
        <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-3 font-semibold">
          <SlidersHorizontal aria-hidden className="size-4" />
          {t('search.filters')}
          {activeFilters > 0 && <span className="rounded-full bg-brand px-2 text-xs text-on-brand">{activeFilters}</span>}
        </summary>
        <div className="border-t border-line p-3">
          <Filters draft={draft} setDraft={setDraft} mode={initial.mode} />
        </div>
      </details>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="lg">
          <Search aria-hidden className="size-5" />
          {t('search.submit')}
        </Button>
        <Button variant="ghost" size="lg" onClick={() => onApply({ ...readSearchState(new URLSearchParams(), signedIn), mode: initial.mode })}>
          <RotateCcw aria-hidden className="size-4" />
          {t('search.reset')}
        </Button>
      </div>
    </form>
  )
}

export function SearchPage() {
  const { t } = useTranslation()
  const { status } = useSession()
  const signedIn = status === 'authenticated'
  const [params, setParams] = useSearchParams()
  const applied = readSearchState(params, signedIn)
  const track = useTrack()
  const apply = (next: SearchState) => {
    // Smart search records its own search events on the server; keyword
    // browsing does not, so send the query as a signal here.
    const q = next.q.trim()
    if (next.mode === 'browse' && q && (q !== applied.q.trim() || applied.mode !== 'browse')) {
      track({ interaction_type: 'search', search_query: q.slice(0, 500), source: 'search' })
    }
    setParams(writeSearchState(next))
  }
  const asked = params.get('mode') === 'ai' && !signedIn

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{t('search.title')}</h1>
        <ModeTabs mode={applied.mode} aiAllowed={signedIn} onChange={mode => apply({ ...applied, mode, page: 1 })} />
      </div>
      {!signedIn && (
        <Alert tone="info" action={<Link to="/login" state={{ from: '/search?mode=ai' }} className="font-semibold text-brand underline">{t('auth.signIn')}</Link>}>
          {asked ? t('auth.signInRequired') : t('search.aiRequiresSignIn')}
        </Alert>
      )}
      <SearchForm key={`${params.toString()}|${signedIn}`} initial={applied} signedIn={signedIn} onApply={apply} />
      {applied.mode === 'ai' ? (
        <AiResults key={params.toString()} state={applied} onBrowseInstead={() => apply({ ...applied, mode: 'browse', page: 1 })} />
      ) : (
        <BrowseResults state={applied} onPage={page => apply({ ...applied, page })} />
      )}
    </div>
  )
}
